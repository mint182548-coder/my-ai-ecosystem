#!/usr/bin/env python3
"""
MiniCheese 9:16 Vertical Animation Studio Renderer v2
Features:
- Voice: Gemini Live API ("Fola") when GEMINI_API_KEY is valid, with automatic fallback to th-TH-PremwadeeNeural (Thai female)
- Waist-Up Layered Rig: Articulated arms (wave / point / explain), natural blinking, real audio-envelope 24fps lip-sync
- Frame-accurate Sound Effects via Leonxlnx/earshot synced to every scene transition & framework card pop-in
- Audio quality check via earshot measure / describe
"""

import asyncio
import base64
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

FPS = 24
WIDTH = 1080
HEIGHT = 1920
PAUSE_BETWEEN_SCENES = 0.24
OUTRO_HOLD = 0.55

STUDIO_DIR = Path(__file__).resolve().parent
RIG_DIR = STUDIO_DIR / "rig"
SFX_DIR = STUDIO_DIR / "sfx"
OUTPUT_DIR = STUDIO_DIR / "output"


def run_cmd(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def get_duration(media_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


def parse_vtt_time(ts: str) -> float:
    ts = ts.replace(",", ".").strip()
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    m, s = parts
    return int(m) * 60 + float(s)


def parse_vtt(vtt_path: Path, offset_sec: float):
    if not vtt_path.exists():
        return []
    text = vtt_path.read_text(encoding="utf-8")
    blocks = re.split(r"\r?\n\r?\n", text.strip())
    cues = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        time_line = next((ln for ln in lines if "-->" in ln), None)
        if not time_line:
            continue
        start_s, end_s = [x.strip().split(" ")[0] for x in time_line.split("-->")]
        idx = lines.index(time_line)
        caption = " ".join(lines[idx + 1 :]).strip()
        if caption:
            cues.append(
                {
                    "start": round(offset_sec + parse_vtt_time(start_s), 3),
                    "end": round(offset_sec + parse_vtt_time(end_s), 3),
                    "text": caption,
                }
            )
    return cues


async def _fola_live_tts(text: str, out_wav: Path, voice_name: str = "Fola"):
    from google import genai
    from google.genai import types

    client = genai.Client(http_options={"api_version": "v1beta"})
    pcm_chunks = []
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
            )
        ),
        system_instruction="You are a Thai female voiceover narrator. Speak ONLY the exact Thai text provided by the user verbatim, naturally and energetically. Do not add any commentary or extra words.",
    )
    async with client.aio.live.connect(model="gemini-live-1", config=config) as session:
        await session.send(input=text, end_of_turn=True)
        async for response in session.receive():
            data = getattr(response, "data", None)
            if data:
                pcm_chunks.append(data)
            server_content = getattr(response, "server_content", None)
            if server_content and getattr(server_content, "turn_complete", False):
                break

    if not pcm_chunks:
        raise RuntimeError("No audio received from Gemini Live Fola")

    raw_pcm = b"".join(pcm_chunks)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(raw_pcm)


def check_gemini_key_valid() -> bool:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False
    try:
        res = subprocess.run(
            [
                "curl",
                "-sS",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "https://generativelanguage.googleapis.com/v1beta/models",
                "-H",
                f"x-goog-api-key: {key}",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.stdout.strip() == "200"
    except Exception:
        return False


def compute_audio_envelope(wav_path: Path, total_duration: float, fps: int) -> list[float]:
    """Compute normalized RMS amplitude (0..1) per video frame for accurate lip-sync."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_ch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if n_ch > 1:
        samples = samples.reshape(-1, n_ch).mean(axis=1)
    samples = np.abs(samples) / 32768.0

    total_frames = int(round(total_duration * fps))
    spf = sr / fps
    amps = []
    for i in range(total_frames):
        s0 = int(i * spf)
        s1 = min(len(samples), int((i + 1) * spf))
        if s1 <= s0:
            amps.append(0.0)
        else:
            rms = float(np.sqrt(np.mean(samples[s0:s1] ** 2)))
            amps.append(rms)

    peak = max(amps) if amps else 1.0
    if peak < 1e-5:
        peak = 1.0
    norm = [min(1.0, (a / peak) * 1.45) for a in amps]
    # Gentle temporal smoothing while keeping crisp syllable transitions
    smoothed = []
    for i, val in enumerate(norm):
        prev = norm[i - 1] if i > 0 else val
        smoothed.append(round(0.72 * val + 0.28 * prev, 3))
    return smoothed


def generate_blink_schedule(total_frames: int, fps: int) -> list[str]:
    """Natural human blink schedule (~3-4s intervals with occasional double-blink)."""
    schedule = ["open"] * total_frames
    # Deterministic natural intervals in seconds
    intervals = [1.8, 3.3, 2.9, 0.35, 3.6, 2.8, 3.4, 0.38, 3.1, 3.5, 2.9]
    t = 1.4
    idx = 0
    while t < (total_frames / fps) - 0.3:
        f = int(round(t * fps))
        if f + 4 < total_frames:
            schedule[f] = "half"
            schedule[f + 1] = "closed"
            schedule[f + 2] = "closed"
            schedule[f + 3] = "half"
        t += intervals[idx % len(intervals)]
        idx += 1
    return schedule


def load_rig_b64() -> dict[str, str]:
    names = [
        "torso_base.png",
        "left_arm.png",
        "right_arm.png",
        "eye_left_half.png",
        "eye_left_closed.png",
        "eye_right_half.png",
        "eye_right_closed.png",
        "mouth_closed.png",
        "mouth_small.png",
        "mouth_mid.png",
        "mouth_wide.png",
        "mouth_round.png",
    ]
    return {
        n.replace(".png", ""): base64.b64encode((RIG_DIR / n).read_bytes()).decode("ascii")
        for n in names
    }


def build_sfx_events(timeline: list, episode: dict) -> list[dict]:
    """Frame-accurate SFX cue list synced directly to scene transitions & framework pop-ins."""
    events = []
    for i, seg in enumerate(timeline):
        scene = episode["scenes"][i]
        s0 = seg["start"]
        vtype = scene.get("visualType", "")

        if i == 0:
            events.append({"time": round(s0 + 0.04, 3), "file": "swoosh_in.wav", "vol": 0.28, "label": "Hook swoosh"})
        else:
            events.append({"time": round(s0, 3), "file": "whoosh_soft.wav", "vol": 0.32, "label": f"Scene {i+1} transition"})

        if vtype == "alert-card":
            events.append({"time": round(s0 + 0.12, 3), "file": "pop_soft.wav", "vol": 0.34, "label": "Alert Box 1"})
            events.append({"time": round(s0 + 0.42, 3), "file": "pop_bloop.wav", "vol": 0.34, "label": "Alert Box 2"})
        elif vtype == "chart-drop":
            events.append({"time": round(s0 + 0.16, 3), "file": "swoosh_in.wav", "vol": 0.26, "label": "Chart reveal"})
        elif vtype == "pillar-cards":
            events.append({"time": round(s0 + 0.10, 3), "file": "pop_soft.wav", "vol": 0.35, "label": "Pillar 1"})
            events.append({"time": round(s0 + 0.42, 3), "file": "pop_bloop.wav", "vol": 0.35, "label": "Pillar 2"})
        elif vtype == "workflow-steps":
            events.append({"time": round(s0 + 0.10, 3), "file": "pop_soft.wav", "vol": 0.33, "label": "Step 1"})
            events.append({"time": round(s0 + 0.42, 3), "file": "pop_soft.wav", "vol": 0.33, "label": "Step 2"})
            events.append({"time": round(s0 + 0.72, 3), "file": "pop_bloop.wav", "vol": 0.36, "label": "Step 3"})
        elif vtype == "cta-card":
            events.append({"time": round(s0 + 0.18, 3), "file": "chime_cta.wav", "vol": 0.26, "label": "CTA Chime"})

    return events


def build_stage_html(
    episode: dict,
    timeline: list,
    captions: list,
    total_dur: float,
    rig: dict,
    envelope: list[float],
    blinks: list[str],
    voice_label: str,
) -> str:
    payload = json.dumps(
        {
            "episode": episode,
            "timeline": timeline,
            "captions": captions,
            "totalDuration": total_dur,
            "envelope": envelope,
            "blinks": blinks,
            "fps": FPS,
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="UTF-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {WIDTH}px;
    height: {HEIGHT}px;
    overflow: hidden;
    font-family: "Loma", "Noto Sans Thai", "Leelawadee UI", "Tahoma", "DejaVu Sans", sans-serif;
    background: #F6F1E7;
    color: #16181D;
  }}
  .stage {{
    position: relative;
    width: {WIDTH}px;
    height: {HEIGHT}px;
    background:
      radial-gradient(circle at 82% 16%, rgba(225, 77, 67, 0.14) 0%, transparent 42%),
      radial-gradient(circle at 18% 76%, rgba(26, 109, 138, 0.16) 0%, transparent 48%),
      linear-gradient(170deg, #FAF6EE 0%, #EFE8DA 100%);
    padding: 64px 56px 76px;
    display: flex;
    flex-direction: column;
  }}
  .bg-dots {{
    position: absolute;
    inset: 0;
    background-image: radial-gradient(rgba(22, 24, 29, 0.055) 2px, transparent 2px);
    background-size: 32px 32px;
    pointer-events: none;
  }}
  .progress-row {{
    position: relative;
    z-index: 10;
    display: flex;
    gap: 12px;
    margin-bottom: 30px;
  }}
  .prog-track {{
    flex: 1;
    height: 8px;
    border-radius: 999px;
    background: rgba(22, 24, 29, 0.12);
    overflow: hidden;
  }}
  .prog-fill {{
    height: 100%;
    width: 0%;
    background: #16181D;
    border-radius: 999px;
  }}
  .header-row {{
    position: relative;
    z-index: 10;
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 32px;
  }}
  .brand-pill {{
    display: inline-flex;
    align-items: center;
    gap: 14px;
    background: #16181D;
    color: #FAF6EE;
    padding: 12px 24px;
    border-radius: 999px;
    font-size: 26px;
    font-weight: 700;
    box-shadow: 0 8px 20px rgba(22, 24, 29, 0.15);
  }}
  .brand-dot {{
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: #E14D43;
  }}
  .stat-pill {{
    padding: 12px 24px;
    border-radius: 999px;
    border: 3px solid #16181D;
    background: #FFFFFF;
    font-size: 25px;
    font-weight: 700;
    color: #16181D;
    box-shadow: 4px 4px 0 #16181D;
  }}
  .headline-zone {{
    position: relative;
    z-index: 10;
    margin-bottom: 26px;
  }}
  .kicker {{
    font-size: 24px;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: #E14D43;
    margin-bottom: 10px;
    text-transform: uppercase;
  }}
  .headline {{
    font-size: 62px;
    font-weight: 700;
    line-height: 1.18;
    color: #16181D;
    white-space: pre-line;
    margin-bottom: 12px;
  }}
  .subline {{
    font-size: 30px;
    color: #454D59;
    line-height: 1.35;
  }}
  .visual-card {{
    position: relative;
    z-index: 10;
    background: #FFFFFF;
    border: 4px solid #16181D;
    border-radius: 32px;
    padding: 28px 34px;
    box-shadow: 10px 10px 0 #16181D;
    min-height: 295px;
    display: flex;
    flex-direction: column;
    justify-content: center;
  }}
  .card-grid-2 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 20px;
  }}
  .mini-box {{
    border: 3px solid #16181D;
    border-radius: 22px;
    padding: 22px;
    background: #FAF6EE;
  }}
  .mini-box.accent {{
    background: #FFF1EF;
    border-color: #E14D43;
  }}
  .mini-box.teal {{
    background: #ECF7FA;
    border-color: #1A6D8A;
  }}
  .big-num {{
    font-size: 56px;
    font-weight: 700;
    line-height: 1.1;
    margin-bottom: 8px;
  }}
  .box-title {{
    font-size: 28px;
    font-weight: 700;
    margin-bottom: 5px;
  }}
  .box-sub {{
    font-size: 22px;
    color: #4D5562;
  }}
  .step-row {{
    display: flex;
    align-items: center;
    gap: 18px;
    padding: 14px 20px;
    border: 3px solid #16181D;
    border-radius: 20px;
    background: #FAF6EE;
    margin-bottom: 12px;
  }}
  .step-row:last-child {{ margin-bottom: 0; }}
  .step-num {{
    width: 48px;
    height: 48px;
    border-radius: 14px;
    background: #16181D;
    color: #FFFFFF;
    font-size: 26px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex: none;
  }}

  /* Waist-Up Layered MiniCheese Rig (original rig coordinate space: 820x1290) */
  .mascot-stage {{
    position: absolute;
    bottom: 118px;
    width: 820px;
    height: 1290px;
    z-index: 16;
    pointer-events: none;
    transform-origin: bottom center;
    filter: drop-shadow(0 18px 24px rgba(22, 24, 29, 0.22));
  }}
  .rig-layer {{
    position: absolute;
    display: block;
    pointer-events: none;
  }}
  #armLeft {{
    left: 85px;
    top: 926px;
    width: 137px;
    height: 352px;
    transform-origin: 96px 24px;
  }}
  #armRight {{
    left: 598px;
    top: 926px;
    width: 137px;
    height: 352px;
    transform-origin: 41px 24px;
  }}
  #torsoBase {{
    left: 0;
    top: 0;
    width: 820px;
    height: 1290px;
  }}
  #eyeLeft {{
    left: 202px;
    top: 404px;
    width: 148px;
    height: 136px;
  }}
  #eyeRight {{
    left: 472px;
    top: 404px;
    width: 148px;
    height: 136px;
  }}
  #mouthLayer {{
    left: 368px;
    top: 576px;
    width: 84px;
    height: 52px;
  }}

  /* Subtitle Safe Zone */
  .caption-zone {{
    position: absolute;
    left: 56px;
    right: 56px;
    bottom: 150px;
    z-index: 25;
    display: flex;
    justify-content: center;
  }}
  .caption-pill {{
    background: rgba(22, 24, 29, 0.94);
    color: #FFFFFF;
    border: 3px solid #FAF6EE;
    border-radius: 26px;
    padding: 18px 30px;
    font-size: 38px;
    font-weight: 700;
    line-height: 1.35;
    text-align: center;
    box-shadow: 0 14px 32px rgba(0, 0, 0, 0.28);
    max-width: 968px;
  }}
  .footer-safe {{
    position: absolute;
    left: 56px;
    right: 56px;
    bottom: 54px;
    z-index: 10;
    display: flex;
    justify-content: space-between;
    font-size: 23px;
    font-weight: 700;
    color: rgba(22, 24, 29, 0.55);
  }}
</style>
</head>
<body>
  <div class="stage">
    <div class="bg-dots"></div>
    <div id="progressRow" class="progress-row"></div>
    <div class="header-row">
      <div class="brand-pill">
        <span class="brand-dot"></span>
        <span>@MiniCheese · Business × Tech</span>
      </div>
      <div id="statBadge" class="stat-pill">Hook</div>
    </div>

    <div id="headlineZone" class="headline-zone">
      <div id="kicker" class="kicker"></div>
      <div id="headline" class="headline"></div>
      <div id="subline" class="subline"></div>
    </div>

    <div id="visualCard" class="visual-card"></div>

    <!-- Waist-Up Layered MiniCheese Rig -->
    <div id="mascotStage" class="mascot-stage">
      <img id="armLeft" class="rig-layer" src="data:image/png;base64,{rig['left_arm']}" alt="">
      <img id="armRight" class="rig-layer" src="data:image/png;base64,{rig['right_arm']}" alt="">
      <img id="torsoBase" class="rig-layer" src="data:image/png;base64,{rig['torso_base']}" alt="MiniCheese">
      <img id="eyeLeft" class="rig-layer" style="display:none;" alt="">
      <img id="eyeRight" class="rig-layer" style="display:none;" alt="">
      <img id="mouthLayer" class="rig-layer" src="data:image/png;base64,{rig['mouth_closed']}" alt="">
    </div>

    <div class="caption-zone">
      <div id="captionPill" class="caption-pill"></div>
    </div>

    <div class="footer-safe">
      <span>KKUIC IE × {voice_label}</span>
      <span id="timeCounter">00:00</span>
    </div>
  </div>

<script>
const DATA = {payload};
const RIG_B64 = {{
  eye_left_half: "data:image/png;base64,{rig['eye_left_half']}",
  eye_left_closed: "data:image/png;base64,{rig['eye_left_closed']}",
  eye_right_half: "data:image/png;base64,{rig['eye_right_half']}",
  eye_right_closed: "data:image/png;base64,{rig['eye_right_closed']}",
  mouth_closed: "data:image/png;base64,{rig['mouth_closed']}",
  mouth_small: "data:image/png;base64,{rig['mouth_small']}",
  mouth_mid: "data:image/png;base64,{rig['mouth_mid']}",
  mouth_wide: "data:image/png;base64,{rig['mouth_wide']}",
  mouth_round: "data:image/png;base64,{rig['mouth_round']}"
}};

const progRow = document.getElementById('progressRow');
progRow.innerHTML = DATA.timeline.map((_, i) => `<div class="prog-track"><div class="prog-fill" id="pf-${{i}}"></div></div>`).join('');

function easeOutBack(x) {{
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
}}
function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}

function renderVisual(scene, localT) {{
  const p = clamp(localT / 0.50, 0, 1);
  const s1 = clamp((localT - 0.10) / 0.35, 0, 1);
  const s2 = clamp((localT - 0.40) / 0.35, 0, 1);

  if (scene.visualType === 'alert-card') {{
    return `
      <div class="card-grid-2">
        <div class="mini-box" style="transform: translateY(${{(1-s1)*26}}px) scale(${{0.94 + 0.06*s1}}); opacity:${{s1}};">
          <div class="big-num" style="color:#16181D;">10x</div>
          <div class="box-title">ปริมาณคลิป AI</div>
          <div class="box-sub">ใครๆ ก็กดสร้างได้เหมือนกัน</div>
        </div>
        <div class="mini-box accent" style="transform: translateY(${{(1-s2)*26}}px) scale(${{0.94 + 0.06*s2}}); opacity:${{s2}};">
          <div class="big-num" style="color:#E14D43;">0฿</div>
          <div class="box-title">ยอดขาย &amp; ภาพจำ</div>
          <div class="box-sub">คนดูปัดผ่านเพราะขาดตัวตน</div>
        </div>
      </div>
    `;
  }}

  if (scene.visualType === 'chart-drop') {{
    const draw = clamp((localT - 0.15) / 1.35, 0, 1);
    const dashLen = 620;
    return `
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <span style="font-size:26px; font-weight:700;">AI Supply vs Human Attention</span>
        <span style="font-size:22px; font-weight:700; color:#E14D43;">Attention ลดลง</span>
      </div>
      <svg viewBox="0 0 860 190" width="100%" height="190">
        <line x1="30" y1="168" x2="830" y2="168" stroke="#16181D" stroke-width="4"/>
        <line x1="30" y1="16" x2="30" y2="168" stroke="#16181D" stroke-width="4"/>
        <path d="M 40 150 Q 340 138 810 28" fill="none" stroke="#1A6D8A" stroke-width="9" stroke-linecap="round"
              stroke-dasharray="${{dashLen}}" stroke-dashoffset="${{dashLen * (1 - draw)}}"/>
        <path d="M 40 36 Q 340 50 810 154" fill="none" stroke="#E14D43" stroke-width="9" stroke-linecap="round"
              stroke-dasharray="${{dashLen}}" stroke-dashoffset="${{dashLen * (1 - draw)}}"/>
        <text x="610" y="28" font-size="23" font-weight="700" fill="#1A6D8A">ปริมาณคลิป AI ↑</text>
        <text x="580" y="142" font-size="23" font-weight="700" fill="#E14D43">ความสนใจคนดู ↓</text>
      </svg>
    `;
  }}

  if (scene.visualType === 'pillar-cards') {{
    return `
      <div class="card-grid-2">
        <div class="mini-box teal" style="transform: scale(${{0.90 + 0.10*s1}}); opacity:${{s1}};">
          <div class="big-num" style="color:#1A6D8A; font-size:40px;">01 · TASTE</div>
          <div class="box-title">รสนิยม &amp; มุมมอง</div>
          <div class="box-sub">ย่อยเรื่องยากให้คนจำหน้าเราได้</div>
        </div>
        <div class="mini-box accent" style="transform: scale(${{0.90 + 0.10*s2}}); opacity:${{s2}};">
          <div class="big-num" style="color:#E14D43; font-size:40px;">02 · TRUST</div>
          <div class="box-title">ความน่าเชื่อถือ</div>
          <div class="box-sub">เหตุผลที่สปอนเซอร์กล้าลงทุน</div>
        </div>
      </div>
    `;
  }}

  if (scene.visualType === 'workflow-steps') {{
    const s3 = clamp((localT - 0.70) / 0.35, 0, 1);
    return `
      <div class="step-row" style="opacity:${{s1}}; transform:translateX(${{(1-s1)*-22}}px);">
        <div class="step-num">1</div>
        <div><div class="box-title">AI จัดการงานซ้ำ 80%</div><div class="box-sub">สรุปข้อมูล · จัดสไลด์ · เรนเดอร์ซับไตเติล</div></div>
      </div>
      <div class="step-row" style="opacity:${{s2}}; transform:translateX(${{(1-s2)*-22}}px); background:#ECF7FA; border-color:#1A6D8A;">
        <div class="step-num" style="background:#1A6D8A;">2</div>
        <div><div class="box-title">Human คุมจุดขาย 20%</div><div class="box-sub">คิด Hook · เช็กความจริง · ใส่มุมมองตัวเอง</div></div>
      </div>
      <div class="step-row" style="opacity:${{s3}}; transform:translateX(${{(1-s3)*-22}}px); background:#FFF1EF; border-color:#E14D43;">
        <div class="step-num" style="background:#E14D43;">3</div>
        <div><div class="box-title">Brand Moat ที่ก๊อปไม่ได้</div><div class="box-sub">ผู้ติดตามโต + สปอนเซอร์ติดต่อตรง</div></div>
      </div>
    `;
  }}

  return `
    <div style="text-align:center; padding:8px 0; transform:scale(${{0.93 + 0.07*p}}); opacity:${{p}};">
      <div style="font-size:32px; font-weight:700; color:#1A6D8A; margin-bottom:10px;">พร้อมติดตาม EP ถัดไปหรือยังคะ?</div>
      <div style="font-size:40px; font-weight:700; color:#16181D; margin-bottom:18px;">AI = เครื่องทุ่นแรง · ตัวตน = รายได้</div>
      <div style="display:inline-block; padding:14px 34px; border-radius:999px; background:#E14D43; color:#FFFFFF; font-size:28px; font-weight:700; border:3px solid #16181D; box-shadow:5px 5px 0 #16181D;">กดติดตาม @MiniCheese ไว้เลย!</div>
    </div>
  `;
}}

let lastSceneIdx = -1;
let lastMouth = 'mouth_closed';
let lastBlink = 'open';

window.setTime = function(t, frameIdx) {{
  let idx = DATA.timeline.findIndex(s => t >= s.start && t < s.end);
  if (idx === -1) idx = DATA.timeline.length - 1;
  const seg = DATA.timeline[idx];
  const scene = DATA.episode.scenes[idx];
  const localT = Math.max(0, t - seg.start);

  DATA.timeline.forEach((s, i) => {{
    const el = document.getElementById('pf-' + i);
    if (t >= s.end) el.style.width = '100%';
    else if (t <= s.start) el.style.width = '0%';
    else el.style.width = (((t - s.start) / (s.end - s.start)) * 100).toFixed(2) + '%';
  }});

  if (idx !== lastSceneIdx) {{
    lastSceneIdx = idx;
    document.getElementById('kicker').textContent = scene.kicker;
    document.getElementById('headline').textContent = scene.headline;
    document.getElementById('subline').textContent = scene.subline;
    document.getElementById('statBadge').textContent = scene.statBadge;
  }}

  const hProg = clamp(localT / 0.32, 0, 1);
  const hz = document.getElementById('headlineZone');
  hz.style.opacity = hProg;
  hz.style.transform = `translateY(${{(1 - easeOutBack(hProg)) * 16}}px)`;

  document.getElementById('visualCard').innerHTML = renderVisual(scene, localT);

  // Audio-envelope lip-sync
  const amp = DATA.envelope[Math.min(frameIdx, DATA.envelope.length - 1)] || 0;
  let mouthKey = 'mouth_closed';
  if (amp >= 0.56) mouthKey = (frameIdx % 5 === 0) ? 'mouth_round' : 'mouth_wide';
  else if (amp >= 0.28) mouthKey = 'mouth_mid';
  else if (amp >= 0.11) mouthKey = 'mouth_small';
  if (mouthKey !== lastMouth) {{
    lastMouth = mouthKey;
    document.getElementById('mouthLayer').src = RIG_B64[mouthKey];
  }}

  // Natural eye blink
  const blinkState = DATA.blinks[Math.min(frameIdx, DATA.blinks.length - 1)] || 'open';
  if (blinkState !== lastBlink) {{
    lastBlink = blinkState;
    const el = document.getElementById('eyeLeft');
    const er = document.getElementById('eyeRight');
    if (blinkState === 'open') {{
      el.style.display = 'none';
      er.style.display = 'none';
    }} else {{
      el.src = RIG_B64['eye_left_' + blinkState];
      er.src = RIG_B64['eye_right_' + blinkState];
      el.style.display = 'block';
      er.style.display = 'block';
    }}
  }}

  // Waist-up Mascot framing + context-aware arm gestures
  const ms = document.getElementById('mascotStage');
  const side = scene.mascotSide || 'right';
  let leftPx = 130;
  if (side === 'left') leftPx = -45;
  else if (side === 'right') leftPx = 305;
  else leftPx = 130;

  const isSpeaking = t < seg.speechEnd;
  const breathY = Math.sin(t * 2.4) * 4;
  const talkBobY = isSpeaking ? -amp * 14 : 0;
  const bodyTilt = isSpeaking ? Math.sin(t * 3.8) * 1.4 : 0;
  ms.style.left = leftPx + 'px';
  // Scale 0.72 keeps waist-up crisp and large (~590px wide) without clipping head/card
  ms.style.transform = `translateY(${{(breathY + talkBobY).toFixed(1)}}px) rotate(${{bodyTilt.toFixed(2)}}deg) scale(0.72)`;

  // Arm rotation angles (positive rotates CW, negative rotates CCW)
  const gesture = scene.gesture || 'explain';
  const armL = document.getElementById('armLeft');
  const armR = document.getElementById('armRight');
  let degL = 8 + Math.sin(t * 4.5) * 6;
  let degR = -8 - Math.sin(t * 4.5) * 6;

  if (gesture === 'wave') {{
    // Viewer's left arm waves cheerfully upward (CW ~ +105deg..+145deg), right arm gestures gently
    const waveWave = Math.sin(t * 9.5) * 18;
    degL = 112 + waveWave;
    degR = -16 - amp * 26;
  }} else if (gesture === 'point') {{
    // Point upward toward the Framework card depending on which side MiniCheese stands
    if (side === 'left') {{
      degR = -105 - Math.sin(t * 5.0) * 10;
      degL = 14 + amp * 20;
    }} else {{
      degL = 105 + Math.sin(t * 5.0) * 10;
      degR = -14 - amp * 20;
    }}
  }} else {{
    // Explain: both arms bounce/open outward rhythmically with speech energy
    const swing = Math.sin(t * 6.0) * 14;
    degL = 26 + amp * 34 + swing;
    degR = -26 - amp * 34 + swing * 0.7;
  }}
  armL.style.transform = `rotate(${{degL.toFixed(1)}}deg)`;
  armR.style.transform = `rotate(${{degR.toFixed(1)}}deg)`;

  // Active caption
  const cap = DATA.captions.find(c => t >= c.start && t <= c.end + 0.15);
  const cp = document.getElementById('captionPill');
  if (cap) {{
    cp.textContent = cap.text;
    cp.style.opacity = '1';
  }} else {{
    cp.textContent = scene.subline;
    cp.style.opacity = '0.88';
  }}

  const secs = Math.floor(t);
  document.getElementById('timeCounter').textContent = `00:${{String(secs).padStart(2, '0')}}`;
}};

window.setTime(0, 0);
</script>
</body>
</html>
"""


def detect_silence_midpoints(wav_path: Path) -> list[float]:
    """Detect natural pause midpoints in a full-episode Fola audio file using FFmpeg silencedetect."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(wav_path),
            "-af",
            "silencedetect=noise=-34dB:d=0.25",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", proc.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", proc.stderr)]
    mids = []
    for s, e in zip(starts, ends):
        if s > 0.4:
            mids.append((s + e) / 2.0)
    return mids


def split_single_audio_to_scenes(src_audio: Path, scenes: list, tmp: Path) -> list[Path]:
    """Convert and split a single Fola audio file into per-scene WAV clips."""
    full_wav = tmp / "input_full.wav"
    run_cmd(["ffmpeg", "-y", "-i", str(src_audio), "-ar", "48000", "-ac", "1", str(full_wav)])
    total_dur = get_duration(full_wav)
    n = len(scenes)

    if n <= 1:
        return [full_wav]

    # Compute target split points by speech character length
    weights = [max(1, len(sc["speech"])) for sc in scenes]
    total_w = sum(weights)
    target_cuts = []
    acc = 0
    for w in weights[:-1]:
        acc += w
        target_cuts.append((acc / total_w) * total_dur)

    # Snap each target cut to the nearest natural silence pause if within 2.5s
    silences = detect_silence_midpoints(full_wav)
    cuts = []
    prev_cut = 0.0
    for tc in target_cuts:
        candidates = [m for m in silences if m > prev_cut + 0.5 and abs(m - tc) <= 2.8]
        chosen = min(candidates, key=lambda m: abs(m - tc)) if candidates else tc
        chosen = max(prev_cut + 0.5, min(total_dur - 0.5, chosen))
        cuts.append(chosen)
        prev_cut = chosen

    boundaries = [0.0] + cuts + [total_dur]
    out_clips = []
    for i in range(n):
        s_t, e_t = boundaries[i], boundaries[i + 1]
        clip_p = tmp / f"scene_{i}.wav"
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(full_wav),
                "-ss",
                f"{s_t:.3f}",
                "-to",
                f"{e_t:.3f}",
                "-ar",
                "48000",
                "-ac",
                "1",
                str(clip_p),
            ]
        )
        out_clips.append(clip_p)
    return out_clips


def launch_browser(p):
    """Cross-platform browser launcher for Linux, Windows, and macOS."""
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for path_str in candidates:
        if path_str and Path(path_str).exists():
            return p.chromium.launch(executable_path=path_str, headless=True)
    return p.chromium.launch(headless=True)


def render_episode(episode_path: Path, audio_files: list[Path] | None = None):
    episode = json.loads(episode_path.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = OUTPUT_DIR / f"{episode['id']}_minicheese_9x16.mp4"

    rig = load_rig_b64()
    requested_voice = episode.get("voice", "Fola")
    fallback_voice = episode.get("fallbackVoice", "th-TH-PremwadeeNeural")
    rate = episode.get("rate", "+6%")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        timeline = []
        captions = []
        t_cursor = 0.0
        audio_inputs = []

        if audio_files:
            active_voice_label = "Fola AI Voice"
            print(f"Using provided audio file(s) ({len(audio_files)}) for {len(episode['scenes'])} scenes...")
            if len(audio_files) == 1:
                scene_wavs = split_single_audio_to_scenes(audio_files[0], episode["scenes"], tmp)
                scene_pause = 0.08
            elif len(audio_files) == len(episode["scenes"]):
                scene_wavs = []
                for idx, af in enumerate(audio_files):
                    w = tmp / f"scene_{idx}.wav"
                    run_cmd(["ffmpeg", "-y", "-i", str(af), "-ar", "48000", "-ac", "1", str(w)])
                    scene_wavs.append(w)
                scene_pause = PAUSE_BETWEEN_SCENES
            else:
                raise ValueError(f"Expected 1 full audio file or {len(episode['scenes'])} scene files, got {len(audio_files)}")

            for i, (scene, wav_scene) in enumerate(zip(episode["scenes"], scene_wavs)):
                dur = get_duration(wav_scene)
                start = t_cursor
                speech_end = start + dur
                end = speech_end + (OUTRO_HOLD if i == len(episode["scenes"]) - 1 else scene_pause)
                timeline.append({"id": scene["id"], "start": round(start, 3), "speechEnd": round(speech_end, 3), "end": round(end, 3)})
                captions.append({"start": round(start, 3), "end": round(speech_end, 3), "text": scene["speech"]})
                audio_inputs.append((wav_scene, start))
                t_cursor = end
        else:
            use_fola = requested_voice.lower() == "fola" and check_gemini_key_valid()
            active_voice_label = "Fola AI Voice" if use_fola else "Female Thai Voice (Fallback)"
            if requested_voice.lower() == "fola" and not use_fola:
                print("Notice: GEMINI_API_KEY invalid or missing for Fola; using fallback female Thai voice:", fallback_voice)

            print(f"Synthesizing narration ({active_voice_label}) for {len(episode['scenes'])} scenes...")
            for i, scene in enumerate(episode["scenes"]):
                wav_scene = tmp / f"scene_{i}.wav"
                vtt_path = tmp / f"scene_{i}.vtt"
                used_edge = False

                if use_fola:
                    try:
                        asyncio.run(_fola_live_tts(scene["speech"], wav_scene, "Fola"))
                    except Exception as exc:
                        print(f"Fola TTS error on scene {i} ({exc}); falling back to {fallback_voice}")
                        use_fola = False

                if not use_fola:
                    mp3_path = tmp / f"scene_{i}.mp3"
                    try:
                        run_cmd(
                            [
                                "edge-tts",
                                "--voice",
                                fallback_voice,
                                "--rate",
                                rate,
                                "--text",
                                scene["speech"],
                                "--write-media",
                                str(mp3_path),
                                "--write-subtitles",
                                str(vtt_path),
                            ]
                        )
                        run_cmd(["ffmpeg", "-y", "-i", str(mp3_path), "-ar", "48000", "-ac", "1", str(wav_scene)])
                        used_edge = True
                    except Exception:
                        print(f"edge-tts unavailable on scene {i}; using gTTS female Thai fallback...")
                        from gtts import gTTS
                        gTTS(scene["speech"], lang="th").save(str(mp3_path))
                        run_cmd(["ffmpeg", "-y", "-i", str(mp3_path), "-filter:a", "atempo=1.16", "-ar", "48000", "-ac", "1", str(wav_scene)])
                        used_edge = False

                dur = get_duration(wav_scene)
                start = t_cursor
                speech_end = start + dur
                end = speech_end + (OUTRO_HOLD if i == len(episode["scenes"]) - 1 else PAUSE_BETWEEN_SCENES)

                timeline.append({"id": scene["id"], "start": round(start, 3), "speechEnd": round(speech_end, 3), "end": round(end, 3)})
                if used_edge:
                    captions.extend(parse_vtt(vtt_path, start))
                else:
                    captions.append({"start": round(start, 3), "end": round(speech_end, 3), "text": scene["speech"]})
                audio_inputs.append((wav_scene, start))
                t_cursor = end

        total_duration = round(t_cursor, 3)
        total_frames = int(round(total_duration * FPS))
        print(f"Timeline: {total_duration:.2f}s ({total_frames} frames @ {FPS}fps)")

        # 1. Build clean voiceover track first (for accurate RMS lip-sync envelope)
        voice_wav = tmp / "voiceover.wav"
        vo_cmd = ["ffmpeg", "-y"]
        vo_filters = []
        for idx, (wav_p, start_s) in enumerate(audio_inputs):
            vo_cmd.extend(["-i", str(wav_p)])
            delay_ms = int(round(start_s * 1000))
            vo_filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},aresample=48000[a{idx}]")
        mix_vo = "".join(f"[a{i}]" for i in range(len(audio_inputs)))
        vo_filters.append(f"{mix_vo}amix=inputs={len(audio_inputs)}:normalize=0,apad=whole_dur={total_duration},volume=1.15[vo]")
        vo_cmd.extend(["-filter_complex", ";".join(vo_filters), "-map", "[vo]", "-t", str(total_duration), str(voice_wav)])
        run_cmd(vo_cmd)

        envelope = compute_audio_envelope(voice_wav, total_duration, FPS)
        blinks = generate_blink_schedule(total_frames, FPS)

        # 2. Mix Voiceover + Earshot Framework SFX + subtle ambient pad
        sfx_events = build_sfx_events(timeline, episode)
        soundtrack_wav = tmp / "soundtrack.wav"
        mix_cmd = ["ffmpeg", "-y", "-i", str(voice_wav)]
        mix_filters = ["[0:a]aresample=48000[vo]"]
        stream_labels = ["[vo]"]

        for s_idx, ev in enumerate(sfx_events, start=1):
            sfx_file = SFX_DIR / ev["file"]
            mix_cmd.extend(["-i", str(sfx_file)])
            d_ms = int(round(ev["time"] * 1000))
            lbl = f"[sfx{s_idx}]"
            mix_filters.append(f"[{s_idx}:a]aresample=48000,volume={ev['vol']},adelay={d_ms}|{d_ms}{lbl}")
            stream_labels.append(lbl)

        pad_filter = (
            f"sine=frequency=220:duration={total_duration}:sample_rate=48000[p1];"
            f"sine=frequency=277.18:duration={total_duration}:sample_rate=48000[p2];"
            f"sine=frequency=329.63:duration={total_duration}:sample_rate=48000[p3];"
            "[p1][p2][p3]amix=inputs=3:normalize=0,lowpass=f=580,volume=0.025,"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.1, total_duration - 0.8)}:d=0.8[bgm]"
        )
        stream_labels.append("[bgm]")
        mix_filters.append(pad_filter)
        mix_filters.append(f"{''.join(stream_labels)}amix=inputs={len(stream_labels)}:normalize=0,alimiter=limit=0.95[outa]")

        mix_cmd.extend(["-filter_complex", ";".join(mix_filters), "-map", "[outa]", "-t", str(total_duration), str(soundtrack_wav)])
        run_cmd(mix_cmd)

        # 3. Verify soundtrack quality with earshot measure & describe
        print("Running earshot audio check on mixed soundtrack...")
        for sub in ("measure", "describe"):
            chk = subprocess.run(["earshot", sub, str(soundtrack_wav)], capture_output=True, text=True)
            if chk.stdout.strip():
                print(f"[earshot {sub}] {chk.stdout.strip().splitlines()[0]}")

        # 4. Write stage HTML and render 24fps frames
        stage_html = tmp / "stage.html"
        stage_html.write_text(
            build_stage_html(episode, timeline, captions, total_duration, rig, envelope, blinks, active_voice_label),
            encoding="utf-8",
        )

        enc_cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-framerate",
            str(FPS),
            "-i",
            "-",
            "-i",
            str(soundtrack_wav),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(out_mp4),
        ]

        print("Rendering 1080x1920 frames (Waist-up Layered Rig + Earshot SFX)...")
        ffmpeg_log = tmp / "ffmpeg.log"
        with open(ffmpeg_log, "wb") as log_f:
            proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log_f)
            with sync_playwright() as p:
                browser = launch_browser(p)
                page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
                page.goto(stage_html.as_uri())
                for f_idx in range(total_frames):
                    t = f_idx / FPS
                    page.evaluate(f"window.setTime({t:.4f}, {f_idx})")
                    proc.stdin.write(page.screenshot(type="jpeg", quality=92))
                browser.close()
            proc.stdin.close()
            proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg encode failed:\n{ffmpeg_log.read_text(encoding='utf-8', errors='ignore')}")

    print(f"Rendered video saved to: {out_mp4}")
    return out_mp4


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="MiniCheese 9:16 Studio Renderer")
    parser.add_argument("episode", type=Path, help="Path to episode JSON file")
    parser.add_argument("--audio", nargs="+", type=Path, default=None, help="Optional Fola/recorded audio file(s): 1 full file or 1 per scene")
    args = parser.parse_args()
    render_episode(args.episode, args.audio)

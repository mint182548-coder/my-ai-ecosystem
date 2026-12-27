#!/usr/bin/env python3
"""
MiniCheese 9:16 Vertical Animation Studio Renderer
Generates Thai AI voiceover (edge-tts) + VTT captions + 1080x1920 motion graphics frames (Playwright)
+ FFmpeg H.264 MP4 output with MiniCheese mascot.
"""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

FPS = 24
WIDTH = 1080
HEIGHT = 1920
PAUSE_BETWEEN_SCENES = 0.22
OUTRO_HOLD = 0.45

STUDIO_DIR = Path(__file__).resolve().parent
ASSET_MASCOT = STUDIO_DIR / "assets" / "minicheese.png"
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


def build_stage_html(episode: dict, timeline: list, captions: list, total_dur: float, mascot_b64: str) -> str:
    payload = json.dumps(
        {
            "episode": episode,
            "timeline": timeline,
            "captions": captions,
            "totalDuration": total_dur,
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
    font-family: "Loma", "Noto Sans Thai", "DejaVu Sans", sans-serif;
    background: #F6F1E7;
    color: #16181D;
  }}
  .stage {{
    position: relative;
    width: {WIDTH}px;
    height: {HEIGHT}px;
    background:
      radial-gradient(circle at 82% 18%, rgba(225, 77, 67, 0.14) 0%, transparent 42%),
      radial-gradient(circle at 18% 76%, rgba(26, 109, 138, 0.16) 0%, transparent 48%),
      linear-gradient(170deg, #FAF6EE 0%, #EFE8DA 100%);
    padding: 68px 58px 80px;
    display: flex;
    flex-direction: column;
  }}
  /* Subtle comic editorial dot frame */
  .bg-dots {{
    position: absolute;
    inset: 0;
    background-image: radial-gradient(rgba(22, 24, 29, 0.06) 2px, transparent 2px);
    background-size: 32px 32px;
    pointer-events: none;
  }}
  /* Top progress bars */
  .progress-row {{
    position: relative;
    z-index: 10;
    display: flex;
    gap: 12px;
    margin-bottom: 34px;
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
  /* Channel Header */
  .header-row {{
    position: relative;
    z-index: 10;
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 42px;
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
  /* Headline Zone */
  .headline-zone {{
    position: relative;
    z-index: 10;
    margin-bottom: 34px;
  }}
  .kicker {{
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: #E14D43;
    margin-bottom: 14px;
    text-transform: uppercase;
  }}
  .headline {{
    font-size: 68px;
    font-weight: 700;
    line-height: 1.2;
    color: #16181D;
    white-space: pre-line;
    margin-bottom: 16px;
  }}
  .subline {{
    font-size: 33px;
    color: #454D59;
    line-height: 1.38;
  }}
  /* Visual Card Stage */
  .visual-card {{
    position: relative;
    z-index: 10;
    background: #FFFFFF;
    border: 4px solid #16181D;
    border-radius: 34px;
    padding: 36px 40px;
    box-shadow: 10px 10px 0 #16181D;
    min-height: 360px;
    display: flex;
    flex-direction: column;
    justify-content: center;
  }}
  .card-grid-2 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
  }}
  .mini-box {{
    border: 3px solid #16181D;
    border-radius: 24px;
    padding: 26px;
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
    font-size: 62px;
    font-weight: 700;
    line-height: 1.1;
    margin-bottom: 10px;
  }}
  .box-title {{
    font-size: 30px;
    font-weight: 700;
    margin-bottom: 6px;
  }}
  .box-sub {{
    font-size: 24px;
    color: #4D5562;
  }}
  .step-row {{
    display: flex;
    align-items: center;
    gap: 20px;
    padding: 18px 24px;
    border: 3px solid #16181D;
    border-radius: 22px;
    background: #FAF6EE;
    margin-bottom: 16px;
  }}
  .step-row:last-child {{ margin-bottom: 0; }}
  .step-num {{
    width: 54px;
    height: 54px;
    border-radius: 16px;
    background: #16181D;
    color: #FFFFFF;
    font-size: 28px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex: none;
  }}
  /* Mascot Layer */
  .mascot-wrap {{
    position: absolute;
    bottom: 240px;
    width: 470px;
    z-index: 15;
    pointer-events: none;
    transform-origin: bottom center;
  }}
  .mascot-img {{
    width: 100%;
    height: auto;
    display: block;
    filter: drop-shadow(0 18px 22px rgba(22, 24, 29, 0.22));
  }}
  /* Subtitle Safe Zone */
  .caption-zone {{
    position: absolute;
    left: 58px;
    right: 58px;
    bottom: 160px;
    z-index: 25;
    display: flex;
    justify-content: center;
  }}
  .caption-pill {{
    background: rgba(22, 24, 29, 0.93);
    color: #FFFFFF;
    border: 3px solid #FAF6EE;
    border-radius: 26px;
    padding: 20px 32px;
    font-size: 40px;
    font-weight: 700;
    line-height: 1.35;
    text-align: center;
    box-shadow: 0 14px 32px rgba(0, 0, 0, 0.28);
    max-width: 960px;
  }}
  .footer-safe {{
    position: absolute;
    left: 58px;
    right: 58px;
    bottom: 58px;
    z-index: 10;
    display: flex;
    justify-content: space-between;
    font-size: 24px;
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

    <div id="mascotWrap" class="mascot-wrap">
      <img class="mascot-img" src="data:image/png;base64,{mascot_b64}" alt="MiniCheese">
    </div>

    <div class="caption-zone">
      <div id="captionPill" class="caption-pill"></div>
    </div>

    <div class="footer-safe">
      <span>KKUIC IE × AI Ecosystem</span>
      <span id="timeCounter">00:00</span>
    </div>
  </div>

<script>
const DATA = {payload};
const progRow = document.getElementById('progressRow');
progRow.innerHTML = DATA.timeline.map((_, i) => `<div class="prog-track"><div class="prog-fill" id="pf-${{i}}"></div></div>`).join('');

function easeOutBack(x) {{
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
}}

function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}

function renderVisual(scene, localT, dur) {{
  const p = clamp(localT / 0.55, 0, 1);
  const s1 = clamp(localT / 0.4, 0, 1);
  const s2 = clamp((localT - 0.35) / 0.4, 0, 1);

  if (scene.visualType === 'alert-card') {{
    return `
      <div class="card-grid-2">
        <div class="mini-box" style="transform: translateY(${{(1-s1)*28}}px); opacity:${{s1}};">
          <div class="big-num" style="color:#16181D;">10x</div>
          <div class="box-title">ปริมาณคลิป AI</div>
          <div class="box-sub">ใครๆ ก็กดสร้างได้เหมือนกัน</div>
        </div>
        <div class="mini-box accent" style="transform: translateY(${{(1-s2)*28}}px); opacity:${{s2}};">
          <div class="big-num" style="color:#E14D43;">0฿</div>
          <div class="box-title">ยอดขาย &amp; ภาพจำ</div>
          <div class="box-sub">คนดูปัดผ่านเพราะขาดตัวตน</div>
        </div>
      </div>
    `;
  }}

  if (scene.visualType === 'chart-drop') {{
    const draw = clamp(localT / 1.4, 0, 1);
    const dashLen = 620;
    return `
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <span style="font-size:28px; font-weight:700;">AI Supply vs Human Attention</span>
        <span style="font-size:24px; font-weight:700; color:#E14D43;">Attention ลดลง</span>
      </div>
      <svg viewBox="0 0 860 220" width="100%" height="220">
        <line x1="30" y1="190" x2="830" y2="190" stroke="#16181D" stroke-width="4"/>
        <line x1="30" y1="20" x2="30" y2="190" stroke="#16181D" stroke-width="4"/>
        <path d="M 40 170 Q 340 155 810 35" fill="none" stroke="#1A6D8A" stroke-width="9" stroke-linecap="round"
              stroke-dasharray="${{dashLen}}" stroke-dashoffset="${{dashLen * (1 - draw)}}"/>
        <path d="M 40 45 Q 340 60 810 175" fill="none" stroke="#E14D43" stroke-width="9" stroke-linecap="round"
              stroke-dasharray="${{dashLen}}" stroke-dashoffset="${{dashLen * (1 - draw)}}"/>
        <text x="610" y="34" font-size="24" font-weight="700" fill="#1A6D8A">ปริมาณคลิป AI ↑</text>
        <text x="580" y="162" font-size="24" font-weight="700" fill="#E14D43">ความสนใจคนดู ↓</text>
      </svg>
    `;
  }}

  if (scene.visualType === 'pillar-cards') {{
    return `
      <div class="card-grid-2">
        <div class="mini-box teal" style="transform: scale(${{0.92 + 0.08*s1}}); opacity:${{s1}};">
          <div class="big-num" style="color:#1A6D8A; font-size:44px;">01 · TASTE</div>
          <div class="box-title">รสนิยม &amp; มุมมอง</div>
          <div class="box-sub">ย่อยเรื่องยากให้คนจำหน้าเราได้</div>
        </div>
        <div class="mini-box accent" style="transform: scale(${{0.92 + 0.08*s2}}); opacity:${{s2}};">
          <div class="big-num" style="color:#E14D43; font-size:44px;">02 · TRUST</div>
          <div class="box-title">ความน่าเชื่อถือ</div>
          <div class="box-sub">เหตุผลที่สปอนเซอร์กล้าลงทุน</div>
        </div>
      </div>
    `;
  }}

  if (scene.visualType === 'workflow-steps') {{
    const s3 = clamp((localT - 0.65) / 0.4, 0, 1);
    return `
      <div class="step-row" style="opacity:${{s1}}; transform:translateX(${{(1-s1)*-24}}px);">
        <div class="step-num">1</div>
        <div><div class="box-title">AI จัดการงานซ้ำ 80%</div><div class="box-sub">สรุปข้อมูล · จัดสไลด์ · เรนเดอร์ซับไตเติล</div></div>
      </div>
      <div class="step-row" style="opacity:${{s2}}; transform:translateX(${{(1-s2)*-24}}px); background:#ECF7FA; border-color:#1A6D8A;">
        <div class="step-num" style="background:#1A6D8A;">2</div>
        <div><div class="box-title">Human คุมจุดขาย 20%</div><div class="box-sub">คิด Hook · เช็กความจริง · ใส่มุมมองตัวเอง</div></div>
      </div>
      <div class="step-row" style="opacity:${{s3}}; transform:translateX(${{(1-s3)*-24}}px); background:#FFF1EF; border-color:#E14D43;">
        <div class="step-num" style="background:#E14D43;">3</div>
        <div><div class="box-title">Brand Moat ที่ก๊อปไม่ได้</div><div class="box-sub">ผู้ติดตามโต + สปอนเซอร์ติดต่อตรง</div></div>
      </div>
    `;
  }}

  return `
    <div style="text-align:center; padding:10px 0; transform:scale(${{0.94 + 0.06*p}}); opacity:${{p}};">
      <div style="font-size:34px; font-weight:700; color:#1A6D8A; margin-bottom:12px;">พร้อมติดตาม EP ถัดไปหรือยัง?</div>
      <div style="font-size:44px; font-weight:700; color:#16181D; margin-bottom:20px;">AI = เครื่องทุ่นแรง · คุณ = เจ้าของแบรนด์</div>
      <div style="display:inline-block; padding:16px 36px; border-radius:999px; background:#E14D43; color:#FFFFFF; font-size:30px; font-weight:700; border:3px solid #16181D; box-shadow:5px 5px 0 #16181D;">กดติดตาม @MiniCheese ไว้เลย!</div>
    </div>
  `;
}}

let lastSceneIdx = -1;

window.setTime = function(t) {{
  // Find active scene
  let idx = DATA.timeline.findIndex(s => t >= s.start && t < s.end);
  if (idx === -1) idx = DATA.timeline.length - 1;
  const seg = DATA.timeline[idx];
  const scene = DATA.episode.scenes[idx];
  const localT = Math.max(0, t - seg.start);
  const segDur = seg.end - seg.start;

  // Update progress bars
  DATA.timeline.forEach((s, i) => {{
    const el = document.getElementById('pf-' + i);
    if (t >= s.end) el.style.width = '100%';
    else if (t <= s.start) el.style.width = '0%';
    else el.style.width = (((t - s.start) / (s.end - s.start)) * 100).toFixed(2) + '%';
  }});

  // Update text when scene changes
  if (idx !== lastSceneIdx) {{
    lastSceneIdx = idx;
    document.getElementById('kicker').textContent = scene.kicker;
    document.getElementById('headline').textContent = scene.headline;
    document.getElementById('subline').textContent = scene.subline;
    document.getElementById('statBadge').textContent = scene.statBadge;
  }}

  // Animate headline entrance
  const hProg = clamp(localT / 0.35, 0, 1);
  const hz = document.getElementById('headlineZone');
  hz.style.opacity = hProg;
  hz.style.transform = `translateY(${{(1 - easeOutBack(hProg)) * 18}}px)`;

  // Render scene visual card
  document.getElementById('visualCard').innerHTML = renderVisual(scene, localT, segDur);

  // Mascot position & lively talking bounce
  const mw = document.getElementById('mascotWrap');
  const side = scene.mascotSide || 'right';
  if (side === 'left') {{
    mw.style.left = '48px';
    mw.style.right = 'auto';
  }} else if (side === 'center') {{
    mw.style.left = '305px';
    mw.style.right = 'auto';
  }} else {{
    mw.style.left = 'auto';
    mw.style.right = '48px';
  }}
  const isSpeaking = t < seg.speechEnd;
  const bobY = isSpeaking ? Math.abs(Math.sin(t * 10.5)) * -10 : Math.sin(t * 2.5) * -3;
  const tilt = isSpeaking ? Math.sin(t * 6.2) * 1.8 : 0;
  const scale = scene.mascotScale || 1.0;
  mw.style.transform = `translateY(${{bobY.toFixed(1)}}px) rotate(${{tilt.toFixed(2)}}deg) scale(${{scale}})`;

  // Active caption from VTT
  const cap = DATA.captions.find(c => t >= c.start && t <= c.end + 0.15);
  const cp = document.getElementById('captionPill');
  if (cap) {{
    cp.textContent = cap.text;
    cp.style.opacity = '1';
  }} else {{
    cp.textContent = scene.subline;
    cp.style.opacity = '0.85';
  }}

  const secs = Math.floor(t);
  document.getElementById('timeCounter').textContent = `00:${{String(secs).padStart(2, '0')}}`;
}};

window.setTime(0);
</script>
</body>
</html>
"""


def render_episode(episode_path: Path):
    episode = json.loads(episode_path.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = OUTPUT_DIR / f"{episode['id']}_minicheese_9x16.mp4"

    mascot_b64 = base64.b64encode(ASSET_MASCOT.read_bytes()).decode("ascii")
    voice = episode.get("voice", "th-TH-NiwatNeural")
    rate = episode.get("rate", "+6%")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        timeline = []
        captions = []
        t_cursor = 0.0
        audio_inputs = []

        print(f"Generating Thai TTS for {len(episode['scenes'])} scenes ({voice})...")
        for i, scene in enumerate(episode["scenes"]):
            mp3_path = tmp / f"scene_{i}.mp3"
            vtt_path = tmp / f"scene_{i}.vtt"
            run_cmd(
                [
                    "edge-tts",
                    "--voice",
                    voice,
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
            dur = get_duration(mp3_path)
            start = t_cursor
            speech_end = start + dur
            end = speech_end + (OUTRO_HOLD if i == len(episode["scenes"]) - 1 else PAUSE_BETWEEN_SCENES)

            timeline.append(
                {
                    "id": scene["id"],
                    "start": round(start, 3),
                    "speechEnd": round(speech_end, 3),
                    "end": round(end, 3),
                }
            )
            captions.extend(parse_vtt(vtt_path, start))
            audio_inputs.append((mp3_path, start))
            t_cursor = end

        total_duration = round(t_cursor, 3)
        print(f"Total video duration: {total_duration:.2f}s ({int(total_duration * FPS)} frames @ {FPS}fps)")

        # Build aligned voiceover + subtle lo-fi warm pad
        voice_wav = tmp / "voiceover.wav"
        ffmpeg_cmd = ["ffmpeg", "-y"]
        filter_parts = []
        for idx, (mp3_p, start_s) in enumerate(audio_inputs):
            ffmpeg_cmd.extend(["-i", str(mp3_p)])
            delay_ms = int(round(start_s * 1000))
            filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},aresample=48000[a{idx}]")

        mix_inputs = "".join(f"[a{i}]" for i in range(len(audio_inputs)))
        filter_parts.append(f"{mix_inputs}amix=inputs={len(audio_inputs)}:normalize=0,apad=whole_dur={total_duration}[vo]")

        # Subtle warm background chord pad via anoisesrc/sine
        pad_expr = (
            f"sine=frequency=220:duration={total_duration}:sample_rate=48000[s1];"
            f"sine=frequency=277.18:duration={total_duration}:sample_rate=48000[s2];"
            f"sine=frequency=329.63:duration={total_duration}:sample_rate=48000[s3];"
            "[s1][s2][s3]amix=inputs=3:normalize=0,lowpass=f=650,volume=0.035,"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.1, total_duration - 0.8)}:d=0.8[bgm];"
            "[vo][bgm]amix=inputs=2:normalize=0[outa]"
        )
        full_filter = ";".join(filter_parts) + ";" + pad_expr
        ffmpeg_cmd.extend(["-filter_complex", full_filter, "-map", "[outa]", "-t", str(total_duration), str(voice_wav)])
        run_cmd(ffmpeg_cmd)

        # Write stage HTML
        stage_html = tmp / "stage.html"
        stage_html.write_text(
            build_stage_html(episode, timeline, captions, total_duration, mascot_b64),
            encoding="utf-8",
        )

        # Render frames via Playwright and pipe JPEG directly to FFmpeg
        total_frames = int(round(total_duration * FPS))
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
            str(voice_wav),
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

        print("Rendering 1080x1920 frames and encoding MP4...")
        ffmpeg_log = tmp / "ffmpeg.log"
        with open(ffmpeg_log, "wb") as log_f:
            proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log_f)
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
                page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
                page.goto(stage_html.as_uri())
                for f_idx in range(total_frames):
                    t = f_idx / FPS
                    page.evaluate(f"window.setTime({t:.4f})")
                    frame_bytes = page.screenshot(type="jpeg", quality=92)
                    proc.stdin.write(frame_bytes)
                browser.close()

            proc.stdin.close()
            proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg encode failed:\n{ffmpeg_log.read_text(encoding='utf-8', errors='ignore')}")

    print(f"Rendered video saved to: {out_mp4}")
    return out_mp4


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 studio/render_episode.py <episode.json>")
        sys.exit(1)
    render_episode(Path(sys.argv[1]))

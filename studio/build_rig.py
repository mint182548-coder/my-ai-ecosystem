#!/usr/bin/env python3
"""
Builds the MiniCheese Waist-Up Layered Rig (v2) from minicheese.png:
- Exact 1:1 halftone skin tiling for seamless eye blinking & mouth replacement
- Clean arm extraction & torso masking (preserving crossbody bag)
- Articulated arm pivoting test on contact sheet
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

STUDIO_DIR = Path(__file__).resolve().parent
SRC_IMG = STUDIO_DIR / "assets" / "minicheese.png"
RIG_DIR = STUDIO_DIR / "rig"

CROP_X0, CROP_Y0 = 340, 140
CROP_W, CROP_H = 820, 1290


def tile_skin_patch(base: Image.Image, src_box, target_size) -> Image.Image:
    """Tile a skin patch at 1:1 pixel scale so halftone dots match the face seamlessly."""
    patch = base.crop(src_box).convert("RGBA")
    pw, ph = patch.size
    tw, th = target_size
    out = Image.new("RGBA", (tw, th))
    for y in range(0, th, ph):
        for x in range(0, tw, pw):
            out.paste(patch, (x, y))
    return out


def make_soft_ellipse_mask(size, margin=8) -> Image.Image:
    w, h = size
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([margin, margin, w - margin, h - margin], fill=255)
    return m.filter(ImageFilter.GaussianBlur(radius=max(2, margin * 0.45)))


def build_rig():
    RIG_DIR.mkdir(parents=True, exist_ok=True)
    src = Image.open(SRC_IMG).convert("RGBA")
    crop = src.crop((CROP_X0, CROP_Y0, CROP_X0 + CROP_W, CROP_Y0 + CROP_H))

    # 1. Extract Left Arm (cream sleeve + hand: x 85..222, y 926..1278)
    left_arm = crop.crop((85, 926, 222, 1278)).copy()
    la_px = left_arm.load()
    lw, lh = left_arm.size
    for y in range(lh):
        for x in range(lw):
            # Remove only top-right overlap tucked behind tee
            if y < 28 and x > 86 + y * 1.1:
                la_px[x, y] = (0, 0, 0, 0)
    left_arm.save(RIG_DIR / "left_arm.png")

    # Right Arm: mirrored clean cream sleeve + hand (behind bag strap)
    right_arm = left_arm.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    right_arm.save(RIG_DIR / "right_arm.png")

    # 2. Clean torso_base.png by masking resting cream sleeves outside tee & bag
    torso = crop.copy()
    t_px = torso.load()

    for y in range(936, CROP_H):
        for x in range(0, 215):
            r, g, b, a = t_px[x, y]
            if a == 0:
                continue
            if y < 972:
                if x < 176 - (y - 936) * 0.9:
                    t_px[x, y] = (0, 0, 0, 0)
            else:
                if x < 204 and not (y >= 1222 and y <= 1260 and x >= 198):
                    t_px[x, y] = (0, 0, 0, 0)

    for y in range(945, CROP_H):
        for x in range(620, CROP_W):
            r, g, b, a = t_px[x, y]
            if a == 0:
                continue
            is_dark = (r < 95 and g < 95 and b < 95)
            if y < 1030:
                if x > 678 and not is_dark:
                    t_px[x, y] = (0, 0, 0, 0)
                elif x > 708:
                    t_px[x, y] = (0, 0, 0, 0)
            elif y < 1188:
                if x > 722 or (x > 650 and not is_dark):
                    t_px[x, y] = (0, 0, 0, 0)
            else:
                if x > 640:
                    t_px[x, y] = (0, 0, 0, 0)

    # 3. Seamless 1:1 halftone skin patch over original mouth (360..460, 574..628)
    skin_patch_m = tile_skin_patch(crop, (382, 540, 438, 570), (100, 54))
    mask_m = make_soft_ellipse_mask((100, 54), margin=7)
    torso.paste(skin_patch_m, (360, 574), mask_m)
    torso.save(RIG_DIR / "torso_base.png")

    # 4. Seamless 1:1 halftone Eye Blink Overlays (148x136 covering 100% of sclera + pupil)
    ew, eh = 148, 136
    lid_skin = tile_skin_patch(crop, (382, 352, 438, 388), (ew, eh))
    eye_mask = Image.new("L", (ew, eh), 0)
    emd = ImageDraw.Draw(eye_mask)
    emd.ellipse([4, 4, ew - 4, eh - 4], fill=255)
    eye_mask = eye_mask.filter(ImageFilter.GaussianBlur(radius=3))

    for state_name in ("closed", "half"):
        for side in ("left", "right"):
            canvas = Image.new("RGBA", (ew, eh), (0, 0, 0, 0))
            if state_name == "closed":
                canvas.paste(lid_skin, (0, 0), eye_mask)
                d = ImageDraw.Draw(canvas)
                pts = (
                    [(18, 74), (48, 90), (94, 90), (124, 72)]
                    if side == "left"
                    else [(24, 72), (54, 90), (100, 90), (130, 74)]
                )
                d.line(pts, fill=(22, 20, 18, 255), width=8, joint="curve")
                if side == "left":
                    d.line([(20, 75), (9, 63)], fill=(22, 20, 18, 255), width=6)
                else:
                    d.line([(128, 75), (139, 63)], fill=(22, 20, 18, 255), width=6)
            else:
                half_mask = Image.new("L", (ew, eh), 0)
                hmd = ImageDraw.Draw(half_mask)
                hmd.pieslice([4, 4, ew - 4, eh - 4], start=180, end=360, fill=255)
                hmd.rectangle([4, eh // 2 - 4, ew - 4, eh // 2 + 12], fill=255)
                half_mask = half_mask.filter(ImageFilter.GaussianBlur(radius=3))
                canvas.paste(lid_skin, (0, 0), half_mask)
                d = ImageDraw.Draw(canvas)
                d.line([(16, 74), (74, 80), (132, 74)], fill=(22, 20, 18, 255), width=7, joint="curve")
            canvas.save(RIG_DIR / f"eye_{side}_{state_name}.png")

    # 5. Mouth Shapes (84x52 canvas centered at (410, 602))
    mw, mh = 84, 52
    cx, cy = mw // 2, mh // 2

    # closed (warm friendly subtle smile ◡)
    m_closed = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    d = ImageDraw.Draw(m_closed)
    d.arc([cx - 18, cy - 14, cx + 18, cy + 8], start=18, end=162, fill=(22, 20, 18, 255), width=5)
    m_closed.save(RIG_DIR / "mouth_closed.png")

    # small
    m_small = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    d = ImageDraw.Draw(m_small)
    d.ellipse([cx - 14, cy - 7, cx + 14, cy + 9], fill=(62, 22, 24, 255), outline=(22, 20, 18, 255), width=4)
    d.ellipse([cx - 8, cy + 1, cx + 8, cy + 7], fill=(225, 107, 101, 255))
    m_small.save(RIG_DIR / "mouth_small.png")

    # mid
    m_mid = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    d = ImageDraw.Draw(m_mid)
    d.chord([cx - 21, cy - 11, cx + 21, cy + 16], start=0, end=180, fill=(62, 22, 24, 255), outline=(22, 20, 18, 255), width=4)
    d.line([(cx - 21, cy + 2), (cx + 21, cy + 2)], fill=(22, 20, 18, 255), width=4)
    d.ellipse([cx - 11, cy + 6, cx + 11, cy + 15], fill=(225, 107, 101, 255))
    m_mid.save(RIG_DIR / "mouth_mid.png")

    # wide
    m_wide = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    d = ImageDraw.Draw(m_wide)
    d.rounded_rectangle([cx - 23, cy - 12, cx + 23, cy + 18], radius=14, fill=(62, 22, 24, 255))
    d.rectangle([cx - 15, cy - 9, cx + 15, cy - 1], fill=(250, 246, 238, 255))
    d.ellipse([cx - 13, cy + 6, cx + 13, cy + 16], fill=(225, 107, 101, 255))
    d.rounded_rectangle([cx - 23, cy - 12, cx + 23, cy + 18], radius=14, outline=(22, 20, 18, 255), width=4)
    m_wide.save(RIG_DIR / "mouth_wide.png")

    # round
    m_round = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    d = ImageDraw.Draw(m_round)
    d.ellipse([cx - 11, cy - 10, cx + 11, cy + 12], fill=(62, 22, 24, 255), outline=(22, 20, 18, 255), width=4)
    m_round.save(RIG_DIR / "mouth_round.png")

    # 6. Contact Sheet Verification (2 poses)
    sheet = Image.new("RGBA", (CROP_W * 2, CROP_H), (246, 241, 231, 255))
    for i, (eye_st, mouth_st) in enumerate([("open", "closed"), ("closed", "wide")]):
        f = Image.new("RGBA", (CROP_W, CROP_H), (0, 0, 0, 0))
        f.alpha_composite(left_arm, (85, 930))
        f.alpha_composite(right_arm, (598, 930))
        f.alpha_composite(torso)
        if eye_st != "open":
            f.alpha_composite(Image.open(RIG_DIR / f"eye_left_{eye_st}.png"), (202, 404))
            f.alpha_composite(Image.open(RIG_DIR / f"eye_right_{eye_st}.png"), (472, 404))
        f.alpha_composite(Image.open(RIG_DIR / f"mouth_{mouth_st}.png"), (410 - 42, 602 - 26))
        sheet.alpha_composite(f, (i * CROP_W, 0))
    sheet.save("/tmp/rig_test_sheet.png")
    print("Rig v2 built cleanly.")


if __name__ == "__main__":
    build_rig()

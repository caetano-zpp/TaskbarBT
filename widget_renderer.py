import os
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from models import DeviceBattery

WIDGET_HEIGHT = 34
SCALE = 2  # 2x supersampling for crisp anti-aliased icons and text


def _load_font(size: int, bold: bool = True) -> ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _battery_color(percent: Optional[int], charging: bool, online: bool) -> Tuple[int, int, int, int]:
    if not online or percent is None:
        return (148, 163, 184, 255)  # slate gray
    if charging:
        return (56, 189, 248, 255)   # sky blue
    if percent > 50:
        return (74, 222, 128, 255)   # bright green
    if percent > 20:
        return (250, 204, 21, 255)   # amber yellow
    return (248, 113, 113, 255)      # bright red


def _draw_device_icon(
    draw: ImageDraw.ImageDraw, kind: str, cx: int, cy: int, color: Tuple[int, int, int, int]
) -> None:
    """Draws a crisp 2x-supersampled peripheral icon centered at (cx, cy)."""
    if kind == "keyboard":
        # Wide rounded keyboard body + keys + spacebar
        draw.rounded_rectangle([(cx - 18, cy - 11), (cx + 18, cy + 11)], radius=5, outline=color, width=3)
        for dx in (-11, -4, 3, 10):
            draw.rectangle([(cx + dx - 2, cy - 5), (cx + dx + 2, cy - 1)], fill=color)
        draw.rectangle([(cx - 10, cy + 3), (cx + 10, cy + 6)], fill=color)

    elif kind == "audio":
        # Headphones arch + earcups
        draw.arc([(cx - 14, cy - 15), (cx + 14, cy + 13)], start=180, end=360, fill=color, width=4)
        draw.rounded_rectangle([(cx - 17, cy - 2), (cx - 9, cy + 12)], radius=4, fill=color)
        draw.rounded_rectangle([(cx + 9, cy - 2), (cx + 17, cy + 12)], radius=4, fill=color)

    elif kind == "mouse":
        # Classic mouse silhouette + scroll wheel
        draw.rounded_rectangle([(cx - 10, cy - 14), (cx + 10, cy + 14)], radius=9, outline=color, width=3)
        draw.line([(cx, cy - 9), (cx, cy - 2)], fill=color, width=3)

    elif kind == "gamepad":
        # Gamepad pill with D-pad + buttons
        draw.rounded_rectangle([(cx - 17, cy - 10), (cx + 17, cy + 10)], radius=8, outline=color, width=3)
        draw.line([(cx - 10, cy), (cx - 4, cy)], fill=color, width=3)
        draw.line([(cx - 7, cy - 3), (cx - 7, cy + 3)], fill=color, width=3)
        draw.ellipse([(cx + 5, cy - 4), (cx + 10, cy + 1)], fill=color)

    else:
        # Generic battery/wireless dot
        draw.ellipse([(cx - 8, cy - 8), (cx + 8, cy + 8)], outline=color, width=3)
        draw.ellipse([(cx - 3, cy - 3), (cx + 3, cy + 3)], fill=color)


def _draw_lightning_bolt(
    draw: ImageDraw.ImageDraw, cx: int, cy: int, color: Tuple[int, int, int, int], scale: float = 0.85
) -> None:
    """Draws a crisp 2x-supersampled vector lightning bolt centered at (cx, cy)."""
    pts = [
        (cx + 2 * scale, cy - 11 * scale),
        (cx - 7 * scale, cy + 1 * scale),
        (cx - 1 * scale, cy + 1 * scale),
        (cx - 3 * scale, cy + 11 * scale),
        (cx + 7 * scale, cy - 1 * scale),
        (cx + 1 * scale, cy - 1 * scale),
    ]
    draw.polygon(pts, fill=color)


def render_taskbar_widget(devices: List[DeviceBattery]) -> Image.Image:
    """Renders a sleek Windows-11-style horizontal taskbar pill showing all peripherals."""
    h = WIDGET_HEIGHT * SCALE
    font = _load_font(13 * SCALE, bold=True)

    if not devices:
        # Compact waiting state
        w = 110 * SCALE
        img = Image.new("RGBA", (w, h), (30, 30, 34, 255))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([(1, 1), (w - 2, h - 2)], radius=8 * SCALE, fill=(30, 30, 34, 255), outline=(62, 62, 72, 255), width=2)
        txt = "Aguardando..."
        f_sm = _load_font(11 * SCALE, bold=False)
        bb = draw.textbbox((0, 0), txt, font=f_sm)
        draw.text(((w - (bb[2] - bb[0])) // 2 - bb[0], (h - (bb[3] - bb[1])) // 2 - bb[1]), txt, font=f_sm, fill=(180, 185, 195, 255))
        return img.resize((w // SCALE, WIDGET_HEIGHT), Image.Resampling.LANCZOS)

    # Measure each device segment
    tmp = Image.new("RGBA", (10, 10))
    tdraw = ImageDraw.Draw(tmp)

    pad_x = 12 * SCALE
    icon_slot = 22 * SCALE
    icon_gap = 6 * SCALE
    bolt_slot = 10 * SCALE
    bolt_gap = 4 * SCALE
    seg_gap = 12 * SCALE

    segments = []
    total_w = pad_x
    for idx, dev in enumerate(devices):
        pct_text = "--%" if dev.percent is None else f"{dev.percent}%"
        show_bolt = dev.charging and dev.percent is not None
        bb = tdraw.textbbox((0, 0), pct_text, font=font)
        tw = bb[2] - bb[0]
        extra_bolt = (bolt_slot + bolt_gap) if show_bolt else 0
        seg_w = icon_slot + icon_gap + extra_bolt + tw
        segments.append((dev, pct_text, show_bolt, bb, seg_w))
        total_w += seg_w
        if idx < len(devices) - 1:
            total_w += seg_gap * 2 + 2  # divider + spacing
    total_w += pad_x

    img = Image.new("RGBA", (total_w, h), (28, 28, 32, 255))
    draw = ImageDraw.Draw(img)

    # Background + subtle border
    draw.rounded_rectangle(
        [(1, 1), (total_w - 2, h - 2)],
        radius=8 * SCALE,
        fill=(32, 32, 36, 255),
        outline=(64, 64, 74, 255),
        width=2,
    )

    x = pad_x
    cy = h // 2 - 2  # slightly above center to leave room for the crisp bottom accent bar

    for idx, (dev, pct_text, show_bolt, bb, seg_w) in enumerate(segments):
        accent = _battery_color(dev.percent, dev.charging, dev.online)
        icon_color = (228, 232, 240, 255) if dev.online else (140, 148, 162, 255)
        text_color = (255, 255, 255, 255) if dev.online else (165, 172, 185, 255)

        # Draw peripheral icon
        _draw_device_icon(draw, dev.kind, x + icon_slot // 2, cy, icon_color)

        cur_x = x + icon_slot + icon_gap
        if show_bolt:
            _draw_lightning_bolt(draw, cur_x + bolt_slot // 2, cy, accent, scale=0.85)
            cur_x += bolt_slot + bolt_gap

        # Draw percentage text
        tx = cur_x - bb[0]
        th = bb[3] - bb[1]
        ty = cy - th // 2 - bb[1]
        draw.text((tx, ty), pct_text, font=font, fill=text_color)

        # Crisp thin battery bar underneath this segment
        bar_y0 = h - 7 * SCALE
        bar_y1 = h - 4 * SCALE
        bar_x0 = x + 2
        bar_x1 = x + seg_w - 2
        draw.rounded_rectangle([(bar_x0, bar_y0), (bar_x1, bar_y1)], radius=2 * SCALE, fill=(56, 56, 66, 255))
        if dev.percent is not None and dev.percent > 0:
            fill_w = max(4 * SCALE, int((bar_x1 - bar_x0) * (min(100, dev.percent) / 100.0)))
            draw.rounded_rectangle([(bar_x0, bar_y0), (bar_x0 + fill_w, bar_y1)], radius=2 * SCALE, fill=accent)

        x += seg_w
        if idx < len(segments) - 1:
            div_x = x + seg_gap
            draw.line([(div_x, 8 * SCALE), (div_x, h - 8 * SCALE)], fill=(68, 68, 80, 255), width=2)
            x += seg_gap * 2 + 2

    return img.resize((total_w // SCALE, WIDGET_HEIGHT), Image.Resampling.LANCZOS)

"""Native organic UGC sticker & HUD overlay renderer (Pillow RGBA PNGs for FFmpeg compositing)."""

from __future__ import annotations

from pathlib import Path
import textwrap
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WINDOWS_FONTS_DIR = Path(r"C:\Windows\Fonts")

FONT_CANDIDATES = [
    "PlusJakartaSans-Bold.ttf",
    "Inter_24pt-Bold.ttf",
    "Inter_18pt-Bold.ttf",
    "SFPRODISPLAYBOLD.OTF",
    "CoreSansG-Bold.ttf",
    "segoeuib.ttf",
    "arialbd.ttf",
]

FONT_HEAVY_CANDIDATES = [
    "PlusJakartaSans-ExtraBold.ttf",
    "Inter_24pt-ExtraBold.ttf",
    "SFPRODISPLAYBOLD.OTF",
    "segoeuib.ttf",
    "arialbd.ttf",
]

FONT_SERIF_CANDIDATES = [
    "Lora-Bold.ttf",
    "ROCKEB.TTF",
    "georgiab.ttf",
    "BOOKOSB.TTF",
    "PlusJakartaSans-Bold.ttf",
    "arialbd.ttf",
]

FONT_LUXURY_SERIF_CANDIDATES = [
    "Lora-SemiBold.ttf",
    "Lora-Medium.ttf",
    "CormorantGaramond-SemiBold.ttf",
    "CormorantGaramond-Bold.ttf",
    "CormorantGaramond-Medium.ttf",
    "CormorantGaramond-Regular.ttf",
    "Lora-Regular.ttf",
    "GARABD.TTF",
    "georgiab.ttf",
    "GARA.TTF",
    "georgia.ttf",
]

SWATCH_PALETTE: dict[str, tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "black": (22, 22, 24),
    "red": (235, 36, 48),
    "green": (28, 178, 80),
    "yellow": (244, 223, 149),
    "pink_clay": (200, 126, 132),
    "cacao": (92, 58, 56),
    "hazelnut": (184, 147, 130),
    "oatmeal": (226, 220, 206),
    "creme": (236, 229, 203),
    "cream": (236, 229, 203),
    "sage": (167, 184, 156),
    "olive": (84, 94, 62),
    "terracotta": (186, 98, 68),
    "blush": (228, 178, 182),
    "espresso": (68, 46, 38),
    "navy": (44, 62, 88),
    "sand": (214, 198, 174),
    "butter": (244, 223, 149),
}

PILL_PALETTE: dict[str, tuple[tuple[int, int, int, int], tuple[int, int, int, int]]] = {
    "white": ((255, 255, 255, 252), (18, 18, 18, 255)),
    "black": ((18, 18, 18, 240), (255, 255, 255, 255)),
    "red": ((242, 22, 36, 255), (255, 255, 255, 255)),
    "green": ((22, 185, 76, 255), (255, 255, 255, 255)),
    "yellow": ((250, 204, 21, 255), (18, 18, 18, 255)),
}


def _load_font(size: int, heavy: bool = False, serif: bool = False, luxury_serif: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if luxury_serif:
        candidates = FONT_LUXURY_SERIF_CANDIDATES
    elif serif:
        candidates = FONT_SERIF_CANDIDATES
    else:
        candidates = FONT_HEAVY_CANDIDATES if heavy else FONT_CANDIDATES
    for fname in candidates:
        fpath = WINDOWS_FONTS_DIR / fname
        if fpath.exists():
            try:
                return ImageFont.truetype(str(fpath), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _parse_swatch_rgb(spec: str) -> tuple[int, int, int]:
    """Parse '#RRGGBB' or named aesthetic swatch into an (R, G, B) tuple."""
    s = str(spec or "").strip().lower().replace(" ", "_").replace("-", "_")
    if s.startswith("#") and len(s) in (4, 7):
        hx = s[1:]
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        try:
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
        except ValueError:
            pass
    return SWATCH_PALETTE.get(s, (230, 224, 214))


def _auto_contrast_fg(rgb: tuple[int, int, int]) -> tuple[int, int, int, int]:
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return (24, 24, 26, 255) if lum > 168 else (255, 255, 255, 255)


def _draw_text_soft_shadow(
    canvas: Image.Image,
    pos: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int, int],
    blur: int = 8,
    offset_y: int = 4,
    shadow_alpha: int = 125,
) -> None:
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.text((pos[0], pos[1] + offset_y), text, font=font, fill=(0, 0, 0, shadow_alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=blur))
    canvas.alpha_composite(sh)
    d = ImageDraw.Draw(canvas)
    d.text(pos, text, font=font, fill=fill)


def _measure_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int, int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[0], bbox[1], bbox[2] - bbox[0], bbox[3] - bbox[1]


def measure_text_advance(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    """Measure exact typographic advance width (preserves normal word & space widths across inline runs)."""
    try:
        return int(round(draw.textlength(text, font=font)))
    except Exception:
        _, _, tw, _ = _measure_text(draw, text, font)
        return tw


def get_normal_headline_metrics(
    draw: ImageDraw.ImageDraw,
    font: ImageFont.ImageFont,
    leading: float = 1.28,
) -> dict[str, int]:
    """Universal typographic spacing engine for ALL SpellForge headlines, lines & divider rules.

    Computes true font-level metrics (never per-line ink-bbox jitter) so vertical spacing
    between headline lines, sub-headlines, horizontal/vertical accent lines, and stacked pills
    stays completely normal and balanced regardless of capitals or descenders (g, j, p, q, y):
      - cap_top: offset from draw y to capital top ('H')
      - cap_h: visual capital height ('H')
      - desc_h: descender depth below baseline ('Hpgy' - 'H')
      - line_step: normal baseline-to-baseline distance (~1.26x-1.30x em)
      - pill_inner_h / pill_gap: uniform pill height & clean breathing gap between stacked pills
      - sub_gap: clean breathing gap between headline block and sub-headline
      - rule_gap_top / rule_gap_bot / rule_w / rule_h: balanced divider line size & spacing above/below
      - accent_bar_gap: clean horizontal spacing between a vertical accent line and headline text
    """
    font_sz = int(getattr(font, "size", 48) or 48)
    try:
        h_box = draw.textbbox((0, 0), "H", font=font)
        hp_box = draw.textbbox((0, 0), "Hpgy", font=font)
        cap_top = int(h_box[1])
        baseline = int(h_box[3])
        cap_h = max(1, baseline - cap_top)
        desc_h = max(int(round(font_sz * 0.20)), int(hp_box[3]) - baseline)
    except Exception:
        cap_top = 0
        cap_h = max(1, int(round(font_sz * 0.72)))
        desc_h = max(1, int(round(font_sz * 0.22)))

    em_span = cap_h + desc_h
    line_step = max(int(round(font_sz * leading)), int(round(em_span * 1.22)))
    pill_inner_h = cap_h + int(round(desc_h * 0.35))
    pill_gap = max(6, int(round(font_sz * 0.24)))
    sub_gap = max(int(round(font_sz * 0.36)), int(round(desc_h * 1.35)))
    rule_gap_top = max(int(round(font_sz * 0.32)), int(round(desc_h * 1.15)))
    rule_gap_bot = max(int(round(font_sz * 0.42)), int(round(desc_h * 1.45)))
    rule_w = max(24, int(round(font_sz * 1.28)))
    rule_h = max(3, int(round(font_sz * 0.042)))
    accent_bar_gap = max(12, int(round(font_sz * 0.44)))
    return {
        "font_size": font_sz,
        "cap_top": cap_top,
        "cap_h": cap_h,
        "desc_h": desc_h,
        "line_step": line_step,
        "pill_inner_h": pill_inner_h,
        "pill_gap": pill_gap,
        "sub_gap": sub_gap,
        "rule_gap_top": rule_gap_top,
        "rule_gap_bot": rule_gap_bot,
        "rule_w": rule_w,
        "rule_h": rule_h,
        "accent_bar_gap": accent_bar_gap,
    }


def headline_block_height(num_lines: int, metrics: dict[str, int], include_descender: bool = True) -> int:
    """Exact optical height of an N-line headline laid out on the normal baseline grid."""
    if num_lines <= 0:
        return 0
    tail = metrics["cap_h"] + (metrics["desc_h"] if include_descender else 0)
    return (num_lines - 1) * metrics["line_step"] + tail


def _draw_shadow_box(
    canvas: Image.Image,
    xy: tuple[int, int, int, int],
    radius: int,
    blur: int = 10,
    offset_y: int = 4,
    alpha: int = 65,
) -> None:
    x0, y0, x1, y1 = xy
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        (x0, y0 + offset_y, x1, y1 + offset_y),
        radius=radius,
        fill=(0, 0, 0, alpha),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=blur))
    canvas.alpha_composite(shadow)


def _draw_pill(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    cx: int,
    top_y: int,
    text: str,
    font: ImageFont.ImageFont,
    color_key: str = "white",
    pad_x: int = 28,
    pad_y: int = 14,
    radius: int = 16,
    min_width: int = 0,
    with_shadow: bool = True,
) -> tuple[int, int, int, int]:
    bg, fg = PILL_PALETTE.get(color_key, PILL_PALETTE["white"])
    bx, _, tw, _ = _measure_text(draw, text, font)
    hm = get_normal_headline_metrics(draw, font, leading=1.22)
    box_w = max(min_width, tw + pad_x * 2)
    box_h = hm["pill_inner_h"] + pad_y * 2
    x0 = int(cx - box_w // 2)
    y0 = int(top_y)
    x1 = x0 + box_w
    y1 = y0 + box_h

    if with_shadow:
        _draw_shadow_box(canvas, (x0, y0, x1, y1), radius=radius)

    draw.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=bg)
    tx = x0 + (box_w - tw) // 2 - bx
    ty = y0 + (box_h - hm["cap_h"]) // 2 - hm["cap_top"]
    draw.text((tx, ty), text, font=font, fill=fg)
    return x0, y0, x1, y1


def _draw_check_icon(draw: ImageDraw.ImageDraw, x0: int, y0: int, size: int) -> None:
    r = max(4, int(size * 0.22))
    draw.rounded_rectangle((x0, y0, x0 + size, y0 + size), radius=r, fill=(24, 196, 72, 255))
    # Crisp white checkmark polyline
    p1 = (x0 + size * 0.23, y0 + size * 0.53)
    p2 = (x0 + size * 0.43, y0 + size * 0.73)
    p3 = (x0 + size * 0.78, y0 + size * 0.30)
    lw = max(3, int(size * 0.13))
    draw.line([p1, p2, p3], fill=(255, 255, 255, 255), width=lw, joint="curve")


def _draw_x_icon(draw: ImageDraw.ImageDraw, x0: int, y0: int, size: int) -> None:
    m = size * 0.16
    lw = max(4, int(size * 0.18))
    color = (242, 22, 36, 255)
    draw.line([(x0 + m, y0 + m), (x0 + size - m, y0 + size - m)], fill=color, width=lw)
    draw.line([(x0 + size - m, y0 + m), (x0 + m, y0 + size - m)], fill=color, width=lw)


def _wrap_to_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        _, _, tw, _ = _measure_text(draw, cand, font)
        if tw <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _balance_hook_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    """Wrap hook text cleanly with balanced line widths (avoids ugly 1-word orphan lines)."""
    raw_wrapped = _wrap_to_width(draw, text, font, max_w)
    if len(raw_wrapped) == 2:
        words = text.split()
        if len(words) >= 4:
            # Find split point minimizing width difference while both lines fit max_w
            best_pair = raw_wrapped
            best_diff = 10**9
            for k in range(1, len(words)):
                l1 = " ".join(words[:k])
                l2 = " ".join(words[k:])
                _, _, w1, _ = _measure_text(draw, l1, font)
                _, _, w2, _ = _measure_text(draw, l2, font)
                if w1 <= max_w and w2 <= max_w:
                    diff = abs(w1 - w2)
                    if diff < best_diff:
                        best_diff = diff
                        best_pair = [l1, l2]
            return best_pair
    return raw_wrapped


def _render_hook_banner(ov: dict, width: int, height: int) -> Image.Image:
    """Big, bold, effortlessly readable UGC Hook Text Card in the upper safe zone (0.0-3.2s)."""
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    raw_lines = ov.get("lines") or []
    if isinstance(raw_lines, str):
        raw_lines = [ln.strip() for ln in raw_lines.split("/") if ln.strip()]
    if not raw_lines and ov.get("text"):
        raw_lines = [ln.strip() for ln in str(ov["text"]).split("/") if ln.strip()]
    if not raw_lines:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    card_theme = str(ov.get("theme", "white")).lower()
    if card_theme not in PILL_PALETTE:
        card_theme = "black" if card_theme == "dark" else "white"
    bg, fg = PILL_PALETTE[card_theme]
    accent_fg = (250, 204, 21, 255) if card_theme == "black" else (218, 28, 38, 255)

    # Big, high-legibility mobile hook typography (60px bold default on 1080p; gently steps down only if >3 lines)
    base_fs = float(ov.get("font_size", 60))
    max_text_w = int(W * 0.84)
    font = _load_font(int(base_fs * sc), heavy=True)
    wrapped: list[str] = []
    for candidate_fs in (base_fs, base_fs * 0.88, base_fs * 0.78):
        font = _load_font(int(candidate_fs * sc), heavy=True)
        wrapped = []
        for ln in raw_lines:
            clean_ln = ln.replace("*", "")
            w_lns = _balance_hook_lines(draw, clean_ln, font, max_text_w)
            if "*" in ln:
                import re as _re_hb
                starred = _re_hb.findall(r"\*([^*]+)\*", ln)
                restored = []
                for wl in w_lns:
                    for st in starred:
                        if st in wl:
                            wl = wl.replace(st, f"*{st}*", 1)
                    restored.append(wl)
                wrapped.extend(restored)
            else:
                wrapped.extend(w_lns)
        if len(wrapped) <= 3:
            break

    pad_x = int(30 * sc)
    pad_y = int(16 * sc)
    radius = int(22 * sc)
    y_cursor = int(H * float(ov.get("y_ratio", 0.135)))
    hm = get_normal_headline_metrics(draw, font, leading=1.26)
    uniform_bh = hm["pill_inner_h"] + pad_y * 2
    pill_gap = max(int(10 * sc), hm["pill_gap"] - int(4 * sc))

    # Draw crisp soft drop-shadows first, then uniform-height bold rounded pill cards with normal spacing
    boxes: list[tuple[int, int, int, int, list[tuple[str, bool]], int]] = []
    for ln in wrapped:
        runs = _split_gold_runs(ln, []) if "*" in ln else [(ln, False)]
        tw = sum(measure_text_advance(draw, rt, font) for rt, _ in runs)
        bw = min(int(W * 0.92), tw + pad_x * 2)
        x0 = (W - bw) // 2
        y0 = y_cursor
        boxes.append((x0, y0, x0 + bw, y0 + uniform_bh, runs, tw))
        y_cursor += uniform_bh + pill_gap

    for x0, y0, x1, y1, _, _ in boxes:
        _draw_shadow_box(canvas, (x0, y0, x1, y1), radius=radius, blur=int(12 * sc), offset_y=int(5 * sc), alpha=82)

    draw = ImageDraw.Draw(canvas)
    for x0, y0, x1, y1, runs, tw in boxes:
        draw.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=bg)
        tx = x0 + ((x1 - x0) - tw) // 2
        ty = y0 + ((y1 - y0) - hm["cap_h"]) // 2 - hm["cap_top"]
        for r_txt, is_accent in runs:
            draw.text((tx, ty), r_txt, font=font, fill=(accent_fg if is_accent else fg))
            tx += measure_text_advance(draw, r_txt, font)

    sub_text = (ov.get("sub_text") or "").strip()
    if sub_text:
        sub_color = ov.get("sub_color", "red")
        sub_font = _load_font(int(48 * sc), heavy=True)
        sub_y = int(H * float(ov.get("sub_y_ratio", 0.595)))
        _draw_pill(
            canvas,
            draw,
            W // 2,
            sub_y,
            sub_text,
            sub_font,
            color_key=sub_color,
            pad_x=int(30 * sc),
            pad_y=int(16 * sc),
            radius=int(20 * sc),
            with_shadow=True,
        )

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_pill_stack(ov: dict, width: int, height: int, visible_count: int | None = None) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    items = list(ov.get("items") or [])
    if visible_count is not None:
        items = items[:visible_count]

    y_cursor = int(H * float(ov.get("y_ratio", 0.165)))
    gap = int(20 * sc)

    for idx, item in enumerate(items):
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        color = str(item.get("color", "white")).lower()
        size = str(item.get("size", "md")).lower()

        if size == "lg":
            f_sz = int(94 * sc)
            font = _load_font(f_sz, heavy=True)
            px, py, rad = int(40 * sc), int(24 * sc), int(24 * sc)
            extra_top = int(14 * sc) if idx > 0 else 0
        elif size == "sm":
            f_sz = int(40 * sc)
            font = _load_font(f_sz, heavy=False)
            px, py, rad = int(22 * sc), int(11 * sc), int(14 * sc)
            extra_top = 0
        else:
            f_sz = int((56 if color == "white" and idx == 0 else 48) * sc)
            font = _load_font(f_sz, heavy=(color == "white" and idx == 0))
            px, py, rad = int(28 * sc), int(15 * sc), int(16 * sc)
            extra_top = 0

        # Auto-shrink font slightly if single line exceeds 86% of canvas width
        _, _, tw, _ = _measure_text(draw, text, font)
        max_w = int(W * 0.84)
        if tw > max_w and tw > 0:
            adj = max(int(26 * sc), int(f_sz * (max_w / tw)))
            font = _load_font(adj, heavy=(size == "lg"))

        y_cursor += extra_top
        _, _, _, y1 = _draw_pill(
            canvas,
            draw,
            W // 2,
            y_cursor,
            text,
            font,
            color_key=color,
            pad_x=px,
            pad_y=py,
            radius=rad,
            with_shadow=True,
        )
        y_cursor = y1 + gap

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_checklist(ov: dict, width: int, height: int, visible_count: int | None = None) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    items = list(ov.get("items") or [])
    if visible_count is not None:
        items = items[:visible_count]

    f_sz = int(42 * sc)
    font = _load_font(f_sz, heavy=False)
    icon_sz = int(42 * sc)
    icon_gap = int(16 * sc)
    pad_x = int(24 * sc)
    pad_y = int(14 * sc)
    rad = int(16 * sc)
    gap = int(16 * sc)
    y_cursor = int(H * float(ov.get("y_ratio", 0.145)))

    bg, fg = PILL_PALETTE["white"]
    hm = get_normal_headline_metrics(draw, font, leading=1.22)
    uniform_box_h = max(icon_sz, hm["pill_inner_h"]) + pad_y * 2
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        bx, _, tw, _ = _measure_text(draw, text, font)
        content_w = icon_sz + icon_gap + tw
        box_w = content_w + pad_x * 2
        box_h = uniform_box_h
        x0 = (W - box_w) // 2
        y0 = y_cursor
        x1 = x0 + box_w
        y1 = y0 + box_h

        _draw_shadow_box(canvas, (x0, y0, x1, y1), radius=rad, blur=int(8 * sc), offset_y=int(3 * sc), alpha=50)
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=bg)

        ix0 = x0 + pad_x
        iy0 = y0 + (box_h - icon_sz) // 2
        _draw_check_icon(draw, ix0, iy0, icon_sz)

        tx = ix0 + icon_sz + icon_gap - bx
        ty = y0 + (box_h - hm["cap_h"]) // 2 - hm["cap_top"]
        draw.text((tx, ty), text, font=font, fill=fg)

        y_cursor = y1 + gap

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_scoreboard(ov: dict, width: int, height: int, visible_count: int | None = None) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    all_rows = list(ov.get("rows") or [])
    rows = all_rows[:visible_count] if visible_count is not None else all_rows
    if not rows:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    font = _load_font(int(52 * sc), heavy=True)
    pad_x = int(26 * sc)
    pad_y = int(15 * sc)
    rad = int(16 * sc)
    col_gap = int(18 * sc)
    row_gap = int(18 * sc)
    icon_sz = int(58 * sc)

    # Uniform column widths computed from ALL rows so progressive reveals don't jitter horizontally
    max_lbl_w = 0
    max_val_w = 0
    max_th = 0
    for r in all_rows:
        _, _, lw, lh = _measure_text(draw, str(r.get("label", "")), font)
        _, _, vw, vh = _measure_text(draw, str(r.get("value", "")), font)
        max_lbl_w = max(max_lbl_w, lw)
        max_val_w = max(max_val_w, vw)
        max_th = max(max_th, lh, vh)

    hm_sb = get_normal_headline_metrics(draw, font, leading=1.22)
    lbl_box_w = max_lbl_w + pad_x * 2
    val_box_w = max_val_w + pad_x * 2
    box_h = max(icon_sz, hm_sb["pill_inner_h"] + pad_y * 2)
    total_w = lbl_box_w + col_gap + val_box_w + col_gap + icon_sz
    start_x = (W - total_w) // 2
    y_cursor = int(H * float(ov.get("y_ratio", 0.16)))

    w_bg, w_fg = PILL_PALETTE["white"]
    for r in rows:
        label = str(r.get("label", "")).strip()
        value = str(r.get("value", "")).strip()
        status = str(r.get("status", "none")).lower()
        val_color = str(r.get("value_color", "red")).lower()
        v_bg, v_fg = PILL_PALETTE.get(val_color, PILL_PALETTE["red"])

        lx0 = start_x
        ly0 = y_cursor
        lx1 = lx0 + lbl_box_w
        ly1 = ly0 + box_h

        vx0 = lx1 + col_gap
        vx1 = vx0 + val_box_w

        _draw_shadow_box(canvas, (lx0, ly0, lx1, ly1), radius=rad, blur=int(8 * sc), offset_y=int(3 * sc), alpha=55)
        _draw_shadow_box(canvas, (vx0, ly0, vx1, ly1), radius=rad, blur=int(8 * sc), offset_y=int(3 * sc), alpha=55)
        draw = ImageDraw.Draw(canvas)

        ty_sb = ly0 + (box_h - hm_sb["cap_h"]) // 2 - hm_sb["cap_top"]
        draw.rounded_rectangle((lx0, ly0, lx1, ly1), radius=rad, fill=w_bg)
        bx, _, tw, _ = _measure_text(draw, label, font)
        draw.text((lx0 + (lbl_box_w - tw) // 2 - bx, ty_sb), label, font=font, fill=w_fg)

        draw.rounded_rectangle((vx0, ly0, vx1, ly1), radius=rad, fill=v_bg)
        bx, _, tw, _ = _measure_text(draw, value, font)
        draw.text((vx0 + (val_box_w - tw) // 2 - bx, ty_sb), value, font=font, fill=v_fg)

        ix0 = vx1 + col_gap
        iy0 = ly0 + (box_h - icon_sz) // 2
        if status in ("x", "no", "bad", "cross", "fail"):
            _draw_x_icon(draw, ix0, iy0, icon_sz)
        elif status in ("check", "ok", "yes", "good", "pass"):
            _draw_check_icon(draw, ix0, iy0, icon_sz)

        y_cursor = ly1 + row_gap

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_sticker(ov: dict, width: int, height: int) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    text = str(ov.get("text", "")).strip()
    color = str(ov.get("color", "white")).lower()
    pos = str(ov.get("position", "upper")).lower()
    size = str(ov.get("size", "md")).lower()

    y_map = {"top": 0.13, "upper": 0.22, "middle": 0.48, "lower": 0.60, "bottom": 0.78}
    y_ratio = float(ov.get("y_ratio", y_map.get(pos, 0.22)))

    f_sz = int((76 if size == "lg" else 38 if size == "sm" else 46) * sc)
    font = _load_font(f_sz, heavy=(size == "lg"))
    lines = _wrap_to_width(draw, text, font, int(W * 0.84))

    y_cur = int(H * y_ratio)
    hm_stk = get_normal_headline_metrics(draw, font, leading=1.26)
    for ln in lines:
        _, _, _, y1 = _draw_pill(
            canvas,
            draw,
            W // 2,
            y_cur,
            ln,
            font,
            color_key=color,
            pad_x=int(26 * sc),
            pad_y=int(14 * sc),
            radius=int(16 * sc),
            with_shadow=True,
        )
        y_cur = y1 + hm_stk["pill_gap"]

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_highlight_box(ov: dict, width: int, height: int) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    nx = float(ov.get("x", 0.22))
    ny = float(ov.get("y", 0.56))
    nw = float(ov.get("w", 0.56))
    nh = float(ov.get("h", 0.06))
    x0 = int(W * nx)
    y0 = int(H * ny)
    x1 = int(W * (nx + nw))
    y1 = int(H * (ny + nh))

    rad = int(14 * sc)
    stroke = max(3, int(6 * sc))
    draw.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=rad,
        fill=(250, 204, 21, 32),
        outline=(250, 204, 21, 245),
        width=stroke,
    )
    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_hud_rec(ov: dict, width: int, height: int) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    variant = str(ov.get("variant", "glasses_rec")).lower()
    label = str(ov.get("label", "REC")).upper()

    cap_h = int(62 * sc)
    cap_w = int((212 if "glass" in variant else 156) * sc)
    margin_r = int(58 * sc)
    x1 = W - margin_r
    x0 = x1 - cap_w
    y0 = int(H * float(ov.get("y_ratio", 0.105)))
    y1 = y0 + cap_h

    draw.rounded_rectangle((x0, y0, x1, y1), radius=cap_h // 2, fill=(22, 22, 22, 185))

    # Red recording dot
    dot_r = int(9.5 * sc)
    dot_cx = x0 + int(28 * sc)
    dot_cy = y0 + cap_h // 2
    draw.ellipse((dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r), fill=(255, 36, 52, 255))

    cursor_x = dot_cx + dot_r + int(14 * sc)
    if "glass" in variant:
        # Minimalist smart-glasses wireframe icon
        gw = int(28 * sc)
        gh = int(20 * sc)
        gy0 = dot_cy - gh // 2
        sw = max(2, int(3 * sc))
        draw.rounded_rectangle((cursor_x, gy0, cursor_x + gw, gy0 + gh), radius=int(6 * sc), outline=(255, 255, 255, 240), width=sw)
        bridge_x0 = cursor_x + gw
        bridge_x1 = bridge_x0 + int(10 * sc)
        draw.line([(bridge_x0, dot_cy - int(2 * sc)), (bridge_x1, dot_cy - int(2 * sc))], fill=(255, 255, 255, 240), width=sw)
        rx0 = bridge_x1
        draw.rounded_rectangle((rx0, gy0, rx0 + gw, gy0 + gh), radius=int(6 * sc), outline=(255, 255, 255, 240), width=sw)
        cursor_x = rx0 + gw + int(14 * sc)

    font = _load_font(int(26 * sc), heavy=True)
    bx, by, tw, th = _measure_text(draw, label, font)
    draw.text((cursor_x - bx, dot_cy - th // 2 - by), label, font=font, fill=(255, 255, 255, 245))

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_disclaimer(ov: dict, width: int, height: int) -> Image.Image:
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    text = str(ov.get("text", "")).strip()
    if not text:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    font = _load_font(int(21 * sc), heavy=False)
    lines = _wrap_to_width(draw, text, font, int(W * 0.84))
    y_cur = int(H * float(ov.get("y_ratio", 0.815)))
    hm = get_normal_headline_metrics(draw, font, leading=1.30)

    for ln in lines:
        bx, _, tw, _ = _measure_text(draw, ln, font)
        tx = (W - tw) // 2 - bx
        ty = y_cur - hm["cap_top"]
        sw = max(2, int(2.5 * sc))
        draw.text(
            (tx, ty),
            ln,
            font=font,
            fill=(245, 245, 245, 225),
            stroke_width=sw,
            stroke_fill=(0, 0, 0, 210),
        )
        y_cur += hm["line_step"]

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _draw_sparkle_star(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int) -> None:
    """Draw a crisp warm-gold 4-point editorial sparkle star."""
    inner = max(2, int(r * 0.28))
    pts = [
        (cx, cy - r), (cx + inner, cy - inner),
        (cx + r, cy), (cx + inner, cy + inner),
        (cx, cy + r), (cx - inner, cy + inner),
        (cx - r, cy), (cx - inner, cy - inner),
    ]
    draw.polygon(pts, fill=(252, 214, 102, 255))
    # Tiny companion glint
    gr = max(2, int(r * 0.36))
    gi = max(1, int(gr * 0.3))
    gx, gy = cx + int(r * 0.65), cy - int(r * 0.65)
    gpts = [
        (gx, gy - gr), (gx + gi, gy - gi),
        (gx + gr, gy), (gx + gi, gy + gi),
        (gx, gy + gr), (gx - gi, gy + gi),
        (gx - gr, gy), (gx - gi, gy - gi),
    ]
    draw.polygon(gpts, fill=(255, 236, 158, 240))


def _render_editorial_hook(ov: dict, width: int, height: int) -> Image.Image:
    """Floating editorial serif hook headline + warm butter-yellow sub-headline (no pill box)."""
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    raw_lines = ov.get("lines") or []
    if isinstance(raw_lines, str):
        raw_lines = [ln.strip() for ln in raw_lines.split("/") if ln.strip()]
    if not raw_lines and ov.get("text"):
        raw_lines = [str(ov["text"]).strip()]

    font = _load_font(int(64 * sc), serif=True)
    max_w = int(W * 0.84)
    wrapped: list[str] = []
    for ln in raw_lines:
        wrapped.extend(_wrap_to_width(draw, ln, font, max_w))

    y_cur = int(H * float(ov.get("y_ratio", 0.215)))
    hm = get_normal_headline_metrics(draw, font, leading=1.28)
    for ln in wrapped:
        bx, _, tw, _ = _measure_text(draw, ln, font)
        tx = (W - tw) // 2 - bx
        ty = y_cur - hm["cap_top"]
        _draw_text_soft_shadow(
            canvas, (tx, ty), ln, font, (255, 255, 255, 255),
            blur=int(10 * sc), offset_y=int(4 * sc), shadow_alpha=155,
        )
        y_cur += hm["line_step"]

    sub_text = str(ov.get("sub_text") or "").strip()
    if sub_text:
        sub_rgb = _parse_swatch_rgb(ov.get("sub_color") or "#F4DF95")
        sub_font = _load_font(int(48 * sc), serif=True)
        sub_hm = get_normal_headline_metrics(draw, sub_font, leading=1.28)
        sub_y = int(H * float(ov.get("sub_y_ratio", 0.545)))
        sub_lines = _wrap_to_width(draw, sub_text, sub_font, int(W * 0.86))
        for sln in sub_lines:
            bx, _, tw, _ = _measure_text(draw, sln, sub_font)
            tx = (W - tw) // 2 - bx
            ty = sub_y - sub_hm["cap_top"]
            _draw_text_soft_shadow(
                canvas, (tx, ty), sln, sub_font, (*sub_rgb, 255),
                blur=int(9 * sc), offset_y=int(3 * sc), shadow_alpha=165,
            )
            sub_y += sub_hm["line_step"]

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_step_header(ov: dict, width: int, height: int) -> Image.Image:
    """Clean floating sans-serif step/section header above the creator's head (optional gold sparkles)."""
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    raw_lines = ov.get("lines") or []
    if isinstance(raw_lines, str):
        raw_lines = [ln.strip() for ln in raw_lines.split("/") if ln.strip()]
    if not raw_lines and ov.get("text"):
        raw_lines = [ln.strip() for ln in str(ov["text"]).split("/") if ln.strip()]

    sparkle = bool(ov.get("sparkle", False))
    font = _load_font(int(50 * sc), heavy=False)
    max_w = int(W * 0.82)
    wrapped: list[str] = []
    for ln in raw_lines:
        wrapped.extend(_wrap_to_width(draw, ln, font, max_w))

    y_cur = int(H * float(ov.get("y_ratio", 0.235)))
    hm = get_normal_headline_metrics(draw, font, leading=1.28)
    for idx, ln in enumerate(wrapped):
        bx, _, tw, _ = _measure_text(draw, ln, font)
        tx = (W - tw) // 2 - bx
        ty = y_cur - hm["cap_top"]
        _draw_text_soft_shadow(
            canvas, (tx, ty), ln, font, (255, 255, 255, 255),
            blur=int(10 * sc), offset_y=int(4 * sc), shadow_alpha=155,
        )
        if sparkle and idx == 0:
            d = ImageDraw.Draw(canvas)
            star_r = int(26 * sc)
            cy = y_cur + hm["cap_h"] // 2
            _draw_sparkle_star(d, (W - tw) // 2 - int(36 * sc), cy, star_r)
            _draw_sparkle_star(d, (W + tw) // 2 + int(36 * sc), cy, star_r)
        y_cur += hm["line_step"]

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_formula_row(ov: dict, width: int, height: int) -> Image.Image:
    """Horizontal row of custom-colored swatch pills joined by white square operator badges (=, +, ->)."""
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    tokens = list(ov.get("tokens") or [])
    if not tokens:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    f_sz = int(48 * sc)
    font = _load_font(f_sz, heavy=False)
    op_font = _load_font(int(42 * sc), heavy=False)
    pad_x = int(26 * sc)
    pad_y = int(18 * sc)
    op_pad_x = int(18 * sc)
    rad = int(14 * sc)
    gap = int(18 * sc)

    # Measure total width with uniform font-metric pill heights so adjacent swatches align on one baseline
    def measure_row(fn_sz: int):
        f_main = _load_font(fn_sz, heavy=False)
        f_op = _load_font(int(fn_sz * 0.88), heavy=False)
        hm_main = get_normal_headline_metrics(draw, f_main, leading=1.22)
        px = int(pad_x * (fn_sz / f_sz))
        py = int(pad_y * (fn_sz / f_sz))
        opx = int(op_pad_x * (fn_sz / f_sz))
        g = int(gap * (fn_sz / f_sz))
        uniform_h = hm_main["pill_inner_h"] + py * 2
        parts = []
        tot_w = 0
        for tok in tokens:
            is_op = tok.get("kind") == "op"
            txt = str(tok.get("text", "")).strip()
            use_f = f_op if is_op else f_main
            bx, by, tw, th = _measure_text(draw, txt, use_f)
            bw = tw + (opx * 2 if is_op else px * 2)
            parts.append((tok, txt, use_f, bx, by, tw, th, bw, uniform_h, is_op, hm_main))
            tot_w += bw
        tot_w += g * max(0, len(parts) - 1)
        return parts, tot_w, uniform_h, g

    parts, tot_w, max_h, g = measure_row(f_sz)
    max_row_w = int(W * 0.88)
    if tot_w > max_row_w and tot_w > 0:
        adj_sz = max(int(28 * sc), int(f_sz * (max_row_w / tot_w)))
        parts, tot_w, max_h, g = measure_row(adj_sz)

    y_top = int(H * float(ov.get("y_ratio", 0.195)))
    x_cur = (W - tot_w) // 2

    # First shadow pass
    x_sh = x_cur
    for tok, txt, use_f, bx, by, tw, th, bw, bh, is_op, hm_main in parts:
        y0 = y_top + (max_h - bh) // 2
        _draw_shadow_box(canvas, (x_sh, y0, x_sh + bw, y0 + bh), radius=rad, blur=int(9 * sc), offset_y=int(4 * sc), alpha=60)
        x_sh += bw + g

    # Foreground pills + text
    draw = ImageDraw.Draw(canvas)
    for tok, txt, use_f, bx, by, tw, th, bw, bh, is_op, hm_main in parts:
        y0 = y_top + (max_h - bh) // 2
        if is_op:
            bg = (255, 255, 255, 252)
            fg = (24, 24, 26, 255)
        else:
            rgb = _parse_swatch_rgb(tok.get("color") or "white")
            bg = (*rgb, 248)
            fg = _auto_contrast_fg(rgb)
        draw.rounded_rectangle((x_cur, y0, x_cur + bw, y0 + bh), radius=rad, fill=bg)
        tx = x_cur + (bw - tw) // 2 - bx
        ty = (y0 + (bh - th) // 2 - by) if is_op else (y0 + (bh - hm_main["cap_h"]) // 2 - hm_main["cap_top"])
        draw.text((tx, ty), txt, font=use_f, fill=fg)
        x_cur += bw + g

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _paste_card_image(
    canvas: Image.Image,
    img_path: str,
    box: tuple[int, int, int, int],
    radius: int = 12,
    fit_mode: str = "cover",
    shadow_blur: int = 16,
) -> None:
    """Paste an image card into (x0, y0, x1, y1) with rounded corners and soft editorial drop shadow."""
    p = Path(img_path)
    if not p.exists():
        return
    x0, y0, x1, y1 = box
    bw, bh = max(8, x1 - x0), max(8, y1 - y0)
    try:
        src = Image.open(p).convert("RGBA")
    except Exception:
        return

    sw, sh = src.size
    if fit_mode == "contain":
        # Preserve entire UI screenshot without cropping edges, centered on clean white card
        scale = min(bw / max(1, sw), bh / max(1, sh))
        nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
        resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
        card = Image.new("RGBA", (bw, bh), (255, 255, 255, 255))
        card.paste(resized, ((bw - nw) // 2, (bh - nh) // 2), resized)
    else:
        # Center-crop cover fill for lifestyle/editorial photos
        scale = max(bw / max(1, sw), bh / max(1, sh))
        nw, nh = max(bw, int(round(sw * scale))), max(bh, int(round(sh * scale)))
        resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
        cx, cy = (nw - bw) // 2, (nh - bh) // 2
        card = resized.crop((cx, cy, cx + bw, cy + bh))

    mask = Image.new("L", (bw, bh), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, bw, bh), radius=radius, fill=255)
    card.putalpha(mask)

    _draw_shadow_box(canvas, (x0, y0, x1, y1), radius=radius, blur=shadow_blur, offset_y=max(4, shadow_blur // 3), alpha=85)
    canvas.alpha_composite(card, (x0, y0))


def _render_media_cards(ov: dict, width: int, height: int, visible_count: int | None = None) -> Image.Image:
    """Floating lower-torso & around-head photo/UI cards (single_card, dual_cards, collage_3, float_cluster)."""
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    layout = str(ov.get("layout", "single_card")).lower()
    images = list(ov.get("images") or [])
    if visible_count is not None:
        images = images[:visible_count]
    if not images:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    rad = int(10 * sc)
    sh_blur = int(18 * sc)
    is_landscape = width > height

    if layout == "dual_cards" and len(images) >= 2:
        if is_landscape:
            card_h = int(H * 0.44)
            card_w = int(card_h * 0.78)
            gap = int(W * 0.025)
            left_x = int(W * 0.04)
            right_x = W - int(W * 0.04) - card_w
            top_y = int(H * 0.46)
        else:
            # Left = product UI/builder card (contain/white), Right = real-life photo card (cover)
            card_w = int(W * 0.405)
            card_h = int(H * 0.325)
            gap = int(W * 0.045)
            left_x = (W - (card_w * 2 + gap)) // 2
            right_x = left_x + card_w + gap
            top_y = int(H * float(ov.get("y_ratio", 0.585)))
        left_fit = str(ov.get("left_fit", "contain"))
        right_fit = str(ov.get("right_fit", "cover"))
        _paste_card_image(canvas, images[0], (left_x, top_y, left_x + card_w, top_y + card_h), radius=rad, fit_mode=left_fit, shadow_blur=sh_blur)
        _paste_card_image(canvas, images[1], (right_x, top_y, right_x + card_w, top_y + card_h), radius=rad, fit_mode=right_fit, shadow_blur=sh_blur)
    elif layout == "collage_3" and len(images) >= 3:
        if is_landscape:
            w_side, h_side = int(W * 0.21), int(H * 0.34)
            w_mid, h_mid = int(W * 0.24), int(H * 0.38)
            y_side, y_mid = int(H * 0.54), int(H * 0.56)
            cx = W // 2
            _paste_card_image(canvas, images[0], (cx - w_mid // 2 - int(w_side * 0.85), y_side, cx - w_mid // 2 + int(w_side * 0.15), y_side + h_side), radius=rad, fit_mode="cover", shadow_blur=sh_blur)
            _paste_card_image(canvas, images[2], (cx + w_mid // 2 - int(w_side * 0.15), y_side, cx + w_mid // 2 + int(w_side * 0.85), y_side + h_side), radius=rad, fit_mode="cover", shadow_blur=sh_blur)
            _paste_card_image(canvas, images[1], (cx - w_mid // 2, y_mid, cx + w_mid // 2, y_mid + h_mid), radius=rad, fit_mode="cover", shadow_blur=sh_blur)
        else:
            # 3 staggered overlapping editorial photos across lower chest (like Bed Threads hook!)
            w_side = int(W * 0.36)
            h_side = int(H * 0.215)
            w_mid = int(W * 0.41)
            h_mid = int(H * 0.23)
            y_side = int(H * 0.59)
            y_mid = int(H * 0.645)
            _paste_card_image(canvas, images[0], (int(W * 0.03), y_side, int(W * 0.03) + w_side, y_side + h_side), radius=rad, fit_mode="cover", shadow_blur=sh_blur)
            _paste_card_image(canvas, images[2], (W - int(W * 0.03) - w_side, y_side, W - int(W * 0.03), y_side + h_side), radius=rad, fit_mode="cover", shadow_blur=sh_blur)
            mx = (W - w_mid) // 2
            _paste_card_image(canvas, images[1], (mx, y_mid, mx + w_mid, y_mid + h_mid), radius=rad, fit_mode="cover", shadow_blur=sh_blur)
    elif layout == "float_cluster":
        if is_landscape:
            slots = [
                (int(W * 0.04), int(H * 0.14), int(W * 0.22), int(H * 0.44)),
                (int(W * 0.78), int(H * 0.14), int(W * 0.96), int(H * 0.44)),
                (int(W * 0.78), int(H * 0.50), int(W * 0.96), int(H * 0.80)),
            ]
        else:
            # Small square/portrait example callouts around creator's head/shoulders (leaves face & formula row clear!)
            slots = [
                (int(W * 0.40), int(H * 0.065), int(W * 0.60), int(H * 0.175)),  # top-center above head
                (int(W * 0.03), int(H * 0.43), int(W * 0.28), int(H * 0.57)),    # mid-left shoulder
                (int(W * 0.72), int(H * 0.38), int(W * 0.97), int(H * 0.52)),    # mid-right shoulder
            ]
        for im_p, box in zip(images[:3], slots):
            _paste_card_image(canvas, im_p, box, radius=rad, fit_mode="cover", shadow_blur=sh_blur)
    else:
        # single_card (centered over lower torso in 9:16, or clean side card in 16:9 landscape!)
        fit_m = str(ov.get("fit_mode", "contain"))
        if is_landscape:
            card_h = int(H * float(ov.get("h_ratio", 0.52)))
            card_w = int(card_h * 0.78)
            cx = int(W * float(ov.get("x_ratio", 0.80)))
            top_y = int(H * float(ov.get("y_ratio", 0.26)))
        else:
            card_w = int(W * float(ov.get("w_ratio", 0.43)))
            card_h = int(H * float(ov.get("h_ratio", 0.31)))
            cx = int(W * float(ov.get("x_ratio", 0.50)))
            top_y = int(H * float(ov.get("y_ratio", 0.575)))
        x0 = max(int(W * 0.04), min(W - card_w - int(W * 0.04), cx - card_w // 2))
        _paste_card_image(canvas, images[0], (x0, top_y, x0 + card_w, top_y + card_h), radius=rad, fit_mode=fit_m, shadow_blur=sh_blur)
        lbl = str(ov.get("label") or "").strip()
        if lbl:
            draw = ImageDraw.Draw(canvas)
            lf = _load_font(int(36 * sc), heavy=False)
            bx, by, tw, th = _measure_text(draw, lbl, lf)
            _draw_text_soft_shadow(
                canvas, (x0 + (card_w - tw) // 2 - bx, top_y - th - int(18 * sc) - by),
                lbl, lf, (255, 255, 255, 255), blur=int(8 * sc), offset_y=int(3 * sc), shadow_alpha=155,
            )

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _render_animated_title(ov: dict, width: int, height: int) -> Image.Image:
    """Clean commercial animated text callout / lower-third for 16:9 Amazon SBV & Cut Video (scales cleanly to 9:16)."""
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    title = str(ov.get("title") or ov.get("text") or "").strip()
    sub = str(ov.get("sub_text") or "").strip()
    if not title and not sub:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    pos = str(ov.get("position", "lower_left" if width > height else "upper")).lower()
    style = str(ov.get("style", "badge")).lower()
    accent_rgb = _parse_swatch_rgb(ov.get("accent") or "#F59E0B")

    t_font = _load_font(int(56 * sc), heavy=True)
    s_font = _load_font(int(34 * sc), heavy=False)
    t_hm = get_normal_headline_metrics(draw, t_font, leading=1.28)
    s_hm = get_normal_headline_metrics(draw, s_font, leading=1.30)
    max_w = int(W * (0.58 if width > height else 0.84))
    t_lines = _wrap_to_width(draw, title, t_font, max_w) if title else []
    s_lines = _wrap_to_width(draw, sub, s_font, max_w) if sub else []

    sub_gap = t_hm["sub_gap"] if (t_lines and s_lines) else 0
    block_w = 0
    t_meas = []
    for ln in t_lines:
        bx, _, tw, _ = _measure_text(draw, ln, t_font)
        t_meas.append((ln, bx, tw))
        block_w = max(block_w, tw)
    s_meas = []
    for ln in s_lines:
        bx, _, tw, _ = _measure_text(draw, ln, s_font)
        s_meas.append((ln, bx, tw))
        block_w = max(block_w, tw)

    t_block_h = headline_block_height(len(t_meas), t_hm, include_descender=True)
    s_block_h = headline_block_height(len(s_meas), s_hm, include_descender=True)
    block_h = t_block_h + (sub_gap if (t_meas and s_meas) else 0) + s_block_h

    pad_x = int(34 * sc)
    pad_y = int(26 * sc)
    bar_w = int(10 * sc)
    bar_pad_left = int(24 * sc)
    bar_gap = t_hm["accent_bar_gap"]
    rad = int(18 * sc)
    box_w = block_w + (bar_pad_left + bar_w + bar_gap + pad_x if style == "badge" else pad_x * 2)
    box_h = block_h + pad_y * 2

    if pos == "lower_left":
        x0 = int(W * 0.055)
        y0 = H - box_h - int(H * 0.21)
    elif pos == "lower_right":
        x0 = W - box_w - int(W * 0.055)
        y0 = H - box_h - int(H * 0.21)
    elif pos == "upper":
        x0 = (W - box_w) // 2
        y0 = int(H * 0.12)
    else:  # center
        x0 = (W - box_w) // 2
        y0 = (H - box_h) // 2

    if style == "badge":
        _draw_shadow_box(canvas, (x0, y0, x0 + box_w, y0 + box_h), radius=rad, blur=int(16 * sc), offset_y=int(6 * sc), alpha=110)
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=rad, fill=(14, 18, 26, 212))
        # Left vertical accent bar with balanced normal spacing to headline
        bx0 = x0 + bar_pad_left
        d.rounded_rectangle((bx0, y0 + pad_y, bx0 + bar_w, y0 + box_h - pad_y), radius=max(3, bar_w // 2), fill=(*accent_rgb, 255))
        tx_base = bx0 + bar_w + bar_gap
        y_cur = y0 + pad_y
        for idx, (ln, bx, tw) in enumerate(t_meas):
            d.text((tx_base - bx, y_cur - t_hm["cap_top"]), ln, font=t_font, fill=(255, 255, 255, 255))
            if idx < len(t_meas) - 1:
                y_cur += t_hm["line_step"]
        if s_meas:
            y_cur = y0 + pad_y + t_block_h + sub_gap
            for idx, (ln, bx, tw) in enumerate(s_meas):
                d.text((tx_base - bx, y_cur - s_hm["cap_top"]), ln, font=s_font, fill=(224, 232, 242, 240))
                if idx < len(s_meas) - 1:
                    y_cur += s_hm["line_step"]
    else:
        # Clean floating commercial kinetic headline with crisp soft shadow
        y_cur = y0 + pad_y
        for idx, (ln, bx, tw) in enumerate(t_meas):
            tx = (x0 + (box_w - tw) // 2 if pos in ("center", "upper") else x0 + pad_x) - bx
            _draw_text_soft_shadow(canvas, (tx, y_cur - t_hm["cap_top"]), ln, t_font, (255, 255, 255, 255), blur=int(12 * sc), offset_y=int(5 * sc), shadow_alpha=175)
            if idx < len(t_meas) - 1:
                y_cur += t_hm["line_step"]
        if s_meas:
            y_cur = y0 + pad_y + t_block_h + sub_gap
            for idx, (ln, bx, tw) in enumerate(s_meas):
                tx = (x0 + (box_w - tw) // 2 if pos in ("center", "upper") else x0 + pad_x) - bx
                _draw_text_soft_shadow(canvas, (tx, y_cur - s_hm["cap_top"]), ln, s_font, (*accent_rgb, 255), blur=int(10 * sc), offset_y=int(4 * sc), shadow_alpha=165)
                if idx < len(s_meas) - 1:
                    y_cur += s_hm["line_step"]

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _split_gold_runs(line: str, explicit_gold: list[str] | None = None) -> list[tuple[str, bool]]:
    """Split a sentence-case SBV line into [(text_run, is_gold), ...] supporting *gold* markup or numeric tokens."""
    import re as _re
    if "*" in line:
        runs: list[tuple[str, bool]] = []
        parts = _re.split(r"(\*[^*]+\*)", line)
        for p in parts:
            if not p:
                continue
            if p.startswith("*") and p.endswith("*") and len(p) > 2:
                runs.append((p[1:-1], True))
            else:
                runs.append((p, False))
        return runs

    patterns = [p.strip() for p in (explicit_gold or []) if p.strip()]
    if patterns:
        rx = _re.compile("(" + "|".join(_re.escape(p) for p in sorted(patterns, key=len, reverse=True)) + ")", _re.I)
    else:
        # Auto-highlight hero numbers / units like "20,000 FU", "30-day", "60 capsules"
        rx = _re.compile(r"(\b\d[\d,]*(?:\s*(?:FU|mg|mcg|IU|%)|-day|-capsule)\b)", _re.I)
    runs = []
    pos = 0
    for m in rx.finditer(line):
        if m.start() > pos:
            runs.append((line[pos:m.start()], False))
        runs.append((m.group(0), True))
        pos = m.end()
    if pos < len(line):
        runs.append((line[pos:], False))
    return runs or [(line, False)]


def _render_sbv_card(ov: dict, width: int, height: int) -> Image.Image:
    """Luxury television-commercial Amazon SBV text card (Blissta Corbel standard).

    - Editorial serif (Cormorant Garamond / Lora / Garamond), ~72px on 1080p, sentence case
    - NO pill box, NO outlines, NO drop shadows (optional subtle 20% navy gradient scrim if busy)
    - Signature thin gold hairline rule (#E0C280 on dark, #8A6F30 on light) between clauses or below text
    - Inline gold highlighting on key numbers/hero metrics (e.g. '20,000 FU', '30-day')
    - Strictly inside 10% safe inset (left, upper_left, right, lower_left, center)
    """
    ss = 2
    W, H = width * ss, height * ss
    sc = (min(width, height) / 1080.0) * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    theme = str(ov.get("theme", "dark")).lower()
    is_light = theme == "light"
    fg_main = tuple(ov["fg_main"]) if ov.get("fg_main") else ((8, 31, 68, 255) if is_light else (255, 255, 255, 255))
    fg_gold = tuple(ov["fg_gold"]) if ov.get("fg_gold") else ((122, 94, 34, 255) if is_light else (244, 218, 152, 255))

    raw_sections = ov.get("sections") or []
    if not raw_sections:
        raw_lines = ov.get("lines") or []
        if isinstance(raw_lines, str):
            raw_lines = [s.strip() for s in raw_lines.split("/") if s.strip()]
        if not raw_lines and ov.get("text"):
            raw_lines = [s.strip() for s in str(ov["text"]).split("/") if s.strip()]
        raw_sections = raw_lines
    if not raw_sections:
        return canvas.resize((width, height), Image.Resampling.LANCZOS)

    explicit_gold = ov.get("gold") or []
    if isinstance(explicit_gold, str):
        explicit_gold = [g.strip() for g in explicit_gold.split(",") if g.strip()]

    pos = str(ov.get("position", "left")).lower()
    is_land = width > height
    font_sz = int(float(ov.get("font_size", 76)) * sc)
    font = _load_font(font_sz, luxury_serif=True)
    hero_gold_font = _load_font(int(font_sz * 1.12), luxury_serif=True)
    hm_base = get_normal_headline_metrics(draw, font, leading=1.28)
    hm_hero = get_normal_headline_metrics(draw, hero_gold_font, leading=1.26)

    # Max text block width inside 10% safe margin (left/right third in 16:9 so it never covers center bottle!)
    default_w_ratio = 0.37 if (is_land and pos != "center") else 0.78
    max_w = int(W * float(ov.get("max_w_ratio", default_w_ratio)))
    wrapped_sections: list[list[str]] = []
    for sec in raw_sections:
        clean_for_wrap = sec.replace("*", "")
        # Preserve *gold* markers cleanly while wrapping
        if "*" in sec:
            w_lines = _wrap_to_width(draw, clean_for_wrap, font, max_w)
            import re as _re_w
            starred = _re_w.findall(r"\*([^*]+)\*", sec)
            restored = []
            for wl in w_lines:
                for st in starred:
                    if st in wl:
                        wl = wl.replace(st, f"*{st}*", 1)
                restored.append(wl)
            wrapped_sections.append(restored)
        else:
            wrapped_sections.append(_wrap_to_width(draw, clean_for_wrap, font, max_w))

    # Uniform normal typographic rhythm + balanced signature gold divider line
    rule_w = hm_base["rule_w"]
    rule_h = hm_base["rule_h"]
    rule_pad_top = hm_base["rule_gap_top"]
    rule_pad_bot = hm_base["rule_gap_bot"]
    show_rule = bool(ov.get("rule", True))
    rule_pos = str(ov.get("rule_pos", "between")).lower()  # "between" (after sec 0) or "bottom" (below all lines)

    has_star_markup = any("*" in sec for sec in raw_sections)
    block_w = 0
    sec_blocks: list[list[tuple[list[tuple[str, bool]], int, ImageFont.ImageFont, dict[str, int]]]] = []
    total_h = 0
    for s_idx, sec_lines in enumerate(wrapped_sections):
        lines_data = []
        for l_i, ln in enumerate(sec_lines):
            runs = _split_gold_runs(ln, explicit_gold) if (not has_star_markup or "*" in ln) else [(ln, False)]
            all_gold = len(runs) == 1 and runs[0][1]
            use_hero = all_gold and s_idx == 0 and len(wrapped_sections) > 1
            use_f = hero_gold_font if use_hero else font
            use_hm = hm_hero if use_hero else hm_base
            lw = sum(measure_text_advance(draw, r_txt, use_f) for r_txt, _ in runs)
            block_w = max(block_w, lw)
            lines_data.append((runs, lw, use_f, use_hm))
            if l_i < len(sec_lines) - 1:
                total_h += use_hm["line_step"]
            elif s_idx < len(wrapped_sections) - 1 and (not show_rule or rule_pos == "bottom"):
                # Keep multi-clause headlines without an intervening rule on the exact same normal baseline grid
                total_h += use_hm["line_step"]
            else:
                total_h += use_hm["cap_h"] + use_hm["desc_h"]
        sec_blocks.append(lines_data)
        if show_rule and rule_pos == "between" and s_idx == 0:
            if len(wrapped_sections) > 1:
                total_h += rule_pad_top + rule_h + rule_pad_bot
            else:
                total_h += rule_pad_top + rule_h
    if show_rule and rule_pos == "bottom":
        total_h += rule_pad_top + rule_h

    safe_x = int(W * 0.10)
    safe_y = int(H * 0.10)
    if pos == "upper_left":
        x0 = safe_x
        y0 = int(H * float(ov.get("y_ratio", 0.145)))
    elif pos == "lower_left":
        x0 = safe_x
        y0 = H - safe_y - total_h - int(H * float(ov.get("bottom_pad_ratio", 0.02)))
    elif pos == "upper_right":
        x0 = int(W * float(ov.get("x_ratio", 0.595))) if is_land else (W - safe_x - block_w)
        if x0 + block_w > W - safe_x:
            x0 = max(safe_x, W - safe_x - block_w)
        y0 = int(H * float(ov.get("y_ratio", 0.155)))
    elif pos == "right":
        x0 = int(W * float(ov.get("x_ratio", 0.585))) if is_land else (W - safe_x - block_w)
        if x0 + block_w > W - safe_x:
            x0 = max(safe_x, W - safe_x - block_w)
        y0 = (H - total_h) // 2
    elif pos == "center":
        x0 = (W - block_w) // 2
        y0 = (H - total_h) // 2
    else:  # left (default: vertically centered in the left third, 10% inset)
        x0 = safe_x
        y0 = int(H * float(ov.get("y_ratio", 0.48)) - total_h * 0.5)
    y0 = max(safe_y, min(H - safe_y - total_h, y0))

    # Soft cinema feather vignette behind text (default ON for guaranteed 300px mobile readability, zero hard box!)
    if bool(ov.get("scrim", True)):
        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        pad_x = int(110 * sc)
        pad_y = int(85 * sc)
        scrim_alpha = int(ov.get("scrim_alpha", 112 if is_light else 132))
        scrim_rgb = (248, 245, 238) if is_light else (7, 24, 52)
        sd.rounded_rectangle(
            (max(0, x0 - pad_x), max(0, y0 - pad_y), min(W, x0 + block_w + pad_x), min(H, y0 + total_h + pad_y)),
            radius=int(95 * sc),
            fill=(*scrim_rgb, scrim_alpha),
        )
        scrim = scrim.filter(ImageFilter.GaussianBlur(radius=int(82 * sc)))
        canvas.alpha_composite(scrim)
        draw = ImageDraw.Draw(canvas)

    # Render crisp serif lines on exact font-metric baseline grid + exact typographic horizontal advance
    y_cur = y0
    for s_idx, lines_data in enumerate(sec_blocks):
        for l_i, (runs, lw, use_f, use_hm) in enumerate(lines_data):
            tx = (W - lw) // 2 if pos == "center" else x0
            draw_y = y_cur - use_hm["cap_top"]
            for r_txt, is_gold in runs:
                fill_c = fg_gold if is_gold else fg_main
                adv = measure_text_advance(draw, r_txt, use_f)
                if not is_light:
                    _draw_text_soft_shadow(
                        canvas, (tx, draw_y), r_txt, use_f, fill_c,
                        blur=int(7 * sc), offset_y=int(2 * sc), shadow_alpha=120,
                    )
                    draw = ImageDraw.Draw(canvas)
                else:
                    draw.text((tx, draw_y), r_txt, font=use_f, fill=fill_c)
                tx += adv
            if l_i < len(lines_data) - 1:
                y_cur += use_hm["line_step"]
            elif s_idx < len(sec_blocks) - 1 and (not show_rule or rule_pos == "bottom"):
                y_cur += use_hm["line_step"]
            else:
                y_cur += use_hm["cap_h"] + use_hm["desc_h"]
        if show_rule and rule_pos == "between" and s_idx == 0:
            y_cur += rule_pad_top
            rx0 = (W - rule_w) // 2 if pos == "center" else x0
            draw.rectangle((rx0, y_cur, rx0 + rule_w, y_cur + rule_h), fill=fg_gold)
            y_cur += rule_h + (rule_pad_bot if len(sec_blocks) > 1 else 0)
    if show_rule and rule_pos == "bottom":
        y_cur += rule_pad_top
        rx0 = (W - rule_w) // 2 if pos == "center" else x0
        draw.rectangle((rx0, y_cur, rx0 + rule_w, y_cur + rule_h), fill=fg_gold)

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def materialize_overlays(
    overlays_track: list[dict[str, Any]],
    out_dir: Path,
    width: int,
    height: int,
) -> list[dict[str, Any]]:
    """Render each overlay item (and progressive stages) to transparent PNG files for FFmpeg."""
    if not overlays_track:
        return []

    ov_dir = out_dir / "overlays"
    ov_dir.mkdir(parents=True, exist_ok=True)
    rendered: list[dict[str, Any]] = []

    for idx, ov in enumerate(overlays_track):
        ov_type = str(ov.get("type", "sticker")).lower()
        start = max(0.0, float(ov.get("start", 0.0)))
        end = max(start + 0.2, float(ov.get("end", start + 2.5)))
        progressive = bool(ov.get("progressive", False))

        if ov_type == "pill_stack":
            items = ov.get("items") or []
            if progressive and len(items) > 1:
                step = (end - start) / len(items)
                for st_i in range(len(items)):
                    s_t = round(start + st_i * step, 3)
                    e_t = round(end if st_i == len(items) - 1 else start + (st_i + 1) * step, 3)
                    img = _render_pill_stack(ov, width, height, visible_count=st_i + 1)
                    png_p = ov_dir / f"ov_{idx:03d}_s{st_i}.png"
                    img.save(png_p)
                    rendered.append({"path": str(png_p), "start": s_t, "end": e_t})
            else:
                img = _render_pill_stack(ov, width, height)
                png_p = ov_dir / f"ov_{idx:03d}.png"
                img.save(png_p)
                rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "checklist":
            items = ov.get("items") or []
            if progressive and len(items) > 1:
                step = (end - start) / len(items)
                for st_i in range(len(items)):
                    s_t = round(start + st_i * step, 3)
                    e_t = round(end if st_i == len(items) - 1 else start + (st_i + 1) * step, 3)
                    img = _render_checklist(ov, width, height, visible_count=st_i + 1)
                    png_p = ov_dir / f"ov_{idx:03d}_s{st_i}.png"
                    img.save(png_p)
                    rendered.append({"path": str(png_p), "start": s_t, "end": e_t})
            else:
                img = _render_checklist(ov, width, height)
                png_p = ov_dir / f"ov_{idx:03d}.png"
                img.save(png_p)
                rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "scoreboard":
            rows = ov.get("rows") or []
            if progressive and len(rows) > 1:
                step = (end - start) / len(rows)
                for st_i in range(len(rows)):
                    s_t = round(start + st_i * step, 3)
                    e_t = round(end if st_i == len(rows) - 1 else start + (st_i + 1) * step, 3)
                    img = _render_scoreboard(ov, width, height, visible_count=st_i + 1)
                    png_p = ov_dir / f"ov_{idx:03d}_s{st_i}.png"
                    img.save(png_p)
                    rendered.append({"path": str(png_p), "start": s_t, "end": e_t})
            else:
                img = _render_scoreboard(ov, width, height)
                png_p = ov_dir / f"ov_{idx:03d}.png"
                img.save(png_p)
                rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "hook_banner":
            img = _render_hook_banner(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "highlight_box":
            img = _render_highlight_box(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "hud_rec":
            img = _render_hud_rec(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "disclaimer":
            img = _render_disclaimer(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "editorial_hook":
            img = _render_editorial_hook(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "step_header":
            img = _render_step_header(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "formula_row":
            img = _render_formula_row(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end})
        elif ov_type == "media_cards":
            images = ov.get("images") or []
            if progressive and len(images) > 1:
                step = (end - start) / len(images)
                for st_i in range(len(images)):
                    s_t = round(start + st_i * step, 3)
                    e_t = round(end if st_i == len(images) - 1 else start + (st_i + 1) * step, 3)
                    img = _render_media_cards(ov, width, height, visible_count=st_i + 1)
                    png_p = ov_dir / f"ov_{idx:03d}_s{st_i}.png"
                    img.save(png_p)
                    rendered.append({"path": str(png_p), "start": s_t, "end": e_t, "animate": ov.get("animate", "")})
            else:
                img = _render_media_cards(ov, width, height)
                png_p = ov_dir / f"ov_{idx:03d}.png"
                img.save(png_p)
                rendered.append({"path": str(png_p), "start": start, "end": end, "animate": ov.get("animate", "")})
        elif ov_type == "animated_title":
            img = _render_animated_title(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end, "animate": ov.get("animate", "slide_up")})
        elif ov_type == "sbv_card":
            img = _render_sbv_card(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end, "animate": ov.get("animate", "sbv_fade")})
        else:
            img = _render_sticker(ov, width, height)
            png_p = ov_dir / f"ov_{idx:03d}.png"
            img.save(png_p)
            rendered.append({"path": str(png_p), "start": start, "end": end, "animate": ov.get("animate", "")})

    return rendered

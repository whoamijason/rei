"""
REI - Design System and Graphics Primitives for 128x64 (1-bit) OLED.

Defines the visual grammar shared across all REI views:
- Consistent perimeter frame (1, 1) - (126, 62).
- Unified header bar (y=2..12) with pixel-fitted title and right-side slot.
- Typography engine with real pixel width measurement (compatible with
  Pillow 10+/13 proportional fonts and safe bitmap font fallback).
- Inverted semantic badges (OK, INFO, WARN, ERROR), scrollbar, animated
  spinner, and contextual bottom bar with micro-glyphs.
"""

from functools import lru_cache
from typing import List, Optional, Sequence, Tuple

from PIL import ImageDraw, ImageFont

from core.parser import sanitize_oled_text

# ---------------------------------------------------------------------------
# Standard SH1106 canvas geometry (128x64 px, 1-bit)
# ---------------------------------------------------------------------------
OLED_WIDTH: int = 128
OLED_HEIGHT: int = 64

FRAME_BOX: Tuple[int, int, int, int] = (1, 1, 126, 62)

HEADER_TOP: int = 2
HEADER_BOTTOM: int = 12
HEADER_DIVIDER_Y: int = 13

BODY_TOP: int = 15
BODY_BOTTOM: int = 50

FOOTER_DIVIDER_Y: int = 51
FOOTER_TOP: int = 52
FOOTER_BOTTOM: int = 61

CONTENT_LEFT: int = 4
CONTENT_RIGHT: int = 123

# HeroCardDeckView-specific coordinates (no top header, maximum breathing room for icon)
HERO_ICON_CX: int = 64
HERO_ICON_CY: int = 24
HERO_TITLE_Y: int = 46
HERO_MAX_DOTS: int = 10


# ---------------------------------------------------------------------------
# Cached fonts and real pixel metrics
# ---------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _load_default_sized(size: Optional[int]) -> ImageFont.ImageFont:
    """Loads Pillow's built-in font at an optional size with safe fallback."""
    if size is not None:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            pass
    return ImageFont.load_default()


def get_body_font() -> ImageFont.ImageFont:
    """Crisp primary 1-bit font (10 px, 8 px actual glyph height)."""
    return _load_default_sized(10)


def get_small_font() -> ImageFont.ImageFont:
    """
    Font for headers, badges, and footers.
    Uses 10 px because in Pillow 13 1-bit monochrome rendering sizes <= 8 px
    drop horizontal strokes on digits.
    """
    return _load_default_sized(10)


def get_compact_font() -> ImageFont.ImageFont:
    """
    Crisp compact 9 px font (6 px actual glyph height) for technical detail
    views (DetailCardView), providing better visual breathing room on 128x64.
    """
    return _load_default_sized(9)


def get_hero_font() -> ImageFont.ImageFont:
    """Large-format font (18 px) for hero telemetry numbers."""
    return _load_default_sized(18)


def measure_text_px(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: Optional[ImageFont.ImageFont] = None,
) -> int:
    """Computes the exact pixel width of an already-sanitized string."""
    active_font = font or get_body_font()
    if not text:
        return 0
    if hasattr(draw, "textbbox"):
        bbox = draw.textbbox((0, 0), text, font=active_font)
        return max(0, int(bbox[2] - bbox[0]))
    if hasattr(draw, "textlength"):
        return max(0, int(draw.textlength(text, font=active_font)))
    return len(text) * 6


def _font_vertical_metrics(
    draw: ImageDraw.ImageDraw,
    font: ImageFont.ImageFont,
) -> Tuple[int, int]:
    """Returns reference (top, bottom) bounds for uppercase/ascender vertical alignment."""
    if hasattr(draw, "textbbox"):
        bbox = draw.textbbox((0, 0), "A0", font=font)
        return int(bbox[1]), int(bbox[3])
    return 0, 8


def draw_text_vcenter(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int,
    y_top: int,
    y_bottom: int,
    font: Optional[ImageFont.ImageFont] = None,
    fill: str = "white",
) -> None:
    """Draws sanitized text vertically centered within [y_top, y_bottom]."""
    active_font = font or get_body_font()
    clean = sanitize_oled_text(text)
    if not clean:
        return
    ref_top, ref_bottom = _font_vertical_metrics(draw, active_font)
    glyph_h = max(1, ref_bottom - ref_top)
    box_h = max(1, y_bottom - y_top + 1)
    y_pos = y_top + (box_h - glyph_h) // 2 - ref_top
    draw.text((x, y_pos), clean, font=active_font, fill=fill)


def fit_text_px(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: Optional[ImageFont.ImageFont],
    max_px: int,
    ellipsis: str = "..",
) -> str:
    """
    Sanitizes and truncates text on the right to fit exactly within `max_px`.
    Guarantees that no title or label overflows the OLED frame.
    """
    active_font = font or get_body_font()
    clean = sanitize_oled_text(text).strip()
    if max_px <= 0 or not clean:
        return ""
    if measure_text_px(draw, clean, active_font) <= max_px:
        return clean

    ell_w = measure_text_px(draw, ellipsis, active_font) if ellipsis else 0
    if max_px <= ell_w:
        # No room for ellipsis: take as many characters as fit
        trimmed = clean
        while trimmed and measure_text_px(draw, trimmed, active_font) > max_px:
            trimmed = trimmed[:-1]
        return trimmed

    trimmed = clean
    while trimmed and measure_text_px(draw, trimmed + ellipsis, active_font) > max_px:
        trimmed = trimmed[:-1]
    trimmed = trimmed.rstrip()
    return f"{trimmed}{ellipsis}" if trimmed else ""


def wrap_text_px(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    font: Optional[ImageFont.ImageFont],
    max_px: int,
) -> List[str]:
    """
    Wraps text at word boundaries using real pixel width.
    Only splits a single word when it exceeds `max_px` on its own.
    """
    active_font = font or get_body_font()
    if max_px <= 8:
        return []

    wrapped: List[str] = []
    for raw_line in lines:
        if raw_line is None:
            continue
        sub_lines = str(raw_line).splitlines() or [""]
        for sub_line in sub_lines:
            clean = " ".join(sanitize_oled_text(sub_line).split())
            if not clean:
                continue
            words = clean.split(" ")
            current = ""
            for word in words:
                if measure_text_px(draw, word, active_font) > max_px:
                    if current:
                        wrapped.append(current)
                        current = ""
                    # Split oversized token respecting real pixel width
                    chunk = ""
                    for ch in word:
                        candidate = chunk + ch
                        if chunk and measure_text_px(draw, candidate, active_font) > max_px:
                            wrapped.append(chunk)
                            chunk = ch
                        else:
                            chunk = candidate
                    current = chunk
                elif not current:
                    current = word
                else:
                    candidate = f"{current} {word}"
                    if measure_text_px(draw, candidate, active_font) <= max_px:
                        current = candidate
                    else:
                        wrapped.append(current)
                        current = word
            if current:
                wrapped.append(current)
    return wrapped


# ---------------------------------------------------------------------------
# Frame, header, badge, footer, and control primitives
# ---------------------------------------------------------------------------

def draw_frame(
    draw: ImageDraw.ImageDraw,
    width: int = OLED_WIDTH,
    height: int = OLED_HEIGHT,
) -> None:
    """Draws the standard 1 px perimeter border from (1, 1) to (126, 62)."""
    draw.rectangle((1, 1, width - 2, height - 2), outline="white", fill="black")


def draw_dotted_hline(
    draw: ImageDraw.ImageDraw,
    x1: int,
    x2: int,
    y: int,
    step: int = 2,
) -> None:
    """Draws a subtle dotted horizontal separator for secondary visual hierarchy."""
    for x in range(x1, x2 + 1, max(1, step)):
        draw.point((x, y), fill="white")


def draw_inverted_badge(
    draw: ImageDraw.ImageDraw,
    text: str,
    right_x: int,
    y_top: int = HEADER_TOP + 1,
    y_bottom: int = HEADER_BOTTOM - 1,
    font: Optional[ImageFont.ImageFont] = None,
    pad_x: int = 2,
) -> int:
    """
    Draws a right-aligned high-contrast badge (white fill, black text).
    Returns the left X coordinate of the badge to compute remaining width.
    """
    active_font = font or get_small_font()
    clean = sanitize_oled_text(text).strip().upper()
    if not clean:
        return right_x
    text_w = measure_text_px(draw, clean, active_font)
    left_x = max(CONTENT_LEFT + 12, right_x - text_w - (pad_x * 2) + 1)
    draw.rectangle((left_x, y_top, right_x, y_bottom), fill="white")
    draw_text_vcenter(
        draw,
        clean,
        x=left_x + pad_x,
        y_top=y_top,
        y_bottom=y_bottom,
        font=active_font,
        fill="black",
    )
    return left_x


def draw_header_bar(
    draw: ImageDraw.ImageDraw,
    title: str,
    font: Optional[ImageFont.ImageFont] = None,
    right_badge: Optional[str] = None,
    right_text: Optional[str] = None,
    right_reserved_px: int = 0,
    show_divider: bool = True,
    width: int = OLED_WIDTH,
) -> int:
    """
    Renders REI's unified header bar (y=2..12 + solid divider at y=13).

    - Left: uppercase title fitted in exact pixels.
    - Right: inverted badge (`right_badge`), compact text (`right_text`), or
      reserved space (`right_reserved_px`) for custom controls (dots, spinner,
      or keyboard state).

    Returns the boundary X coordinate where the right zone starts.
    """
    active_font = font or get_small_font()
    right_edge = width - 4  # x=124 on 128px display
    right_limit = right_edge + 1

    if right_badge:
        badge_left = draw_inverted_badge(
            draw,
            right_badge,
            right_x=right_edge,
            y_top=HEADER_TOP + 1,
            y_bottom=HEADER_BOTTOM - 1,
            font=active_font,
            pad_x=1,
        )
        right_limit = badge_left - 2
    elif right_text:
        clean_rt = sanitize_oled_text(right_text).strip()
        if clean_rt:
            rt_w = measure_text_px(draw, clean_rt, active_font)
            rt_x = max(CONTENT_LEFT + 16, right_edge - rt_w + 1)
            draw_text_vcenter(
                draw,
                clean_rt,
                x=rt_x,
                y_top=HEADER_TOP,
                y_bottom=HEADER_BOTTOM,
                font=active_font,
                fill="white",
            )
            right_limit = rt_x - 3
    elif right_reserved_px > 0:
        right_limit = max(CONTENT_LEFT + 16, right_edge - right_reserved_px)

    max_title_px = max(12, right_limit - CONTENT_LEFT)
    clean_title = fit_text_px(draw, title.upper(), active_font, max_title_px)
    if clean_title:
        draw_text_vcenter(
            draw,
            clean_title,
            x=CONTENT_LEFT,
            y_top=HEADER_TOP,
            y_bottom=HEADER_BOTTOM,
            font=active_font,
            fill="white",
        )

    if show_divider:
        draw.line((2, HEADER_DIVIDER_Y, width - 3, HEADER_DIVIDER_Y), fill="white")

    return right_limit


def draw_scrollbar(
    draw: ImageDraw.ImageDraw,
    total_items: int,
    visible_items: int,
    offset: int,
    top: int = BODY_TOP + 1,
    bottom: int = BODY_BOTTOM - 1,
    x: int = 123,
) -> None:
    """Draws a clean vertical scrollbar with a dotted track."""
    if total_items <= visible_items or bottom <= top:
        return

    # Subtle dotted track
    for py in range(top, bottom + 1, 2):
        draw.point((x + 1, py), fill="white")

    track_h = bottom - top + 1
    thumb_h = max(6, int(track_h * (visible_items / float(total_items))))
    thumb_h = min(track_h, thumb_h)
    max_scroll = max(1, total_items - visible_items)
    clamped = max(0, min(offset, max_scroll))
    thumb_range = max(0, track_h - thumb_h)
    thumb_y = top + int(round(thumb_range * (clamped / float(max_scroll))))
    draw.rectangle((x, thumb_y, x + 1, thumb_y + thumb_h - 1), fill="white")


def draw_spinner(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    tick: int,
    radius: int = 4,
) -> None:
    """
    Draws a symmetric 8-position monochrome orbital spinner.
    Displays 4 active rotating segments for maximum 1-bit clarity.
    """
    if radius <= 3:
        ring: Tuple[Tuple[int, int], ...] = (
            (0, -3),
            (2, -2),
            (3, 0),
            (2, 2),
            (0, 3),
            (-2, 2),
            (-3, 0),
            (-2, -2),
        )
    else:
        ring = (
            (0, -4),
            (3, -3),
            (4, 0),
            (3, 3),
            (0, 4),
            (-3, 3),
            (-4, 0),
            (-3, -3),
        )
    head = tick % len(ring)
    for trail_idx in (0, 1, 2, 3):
        dx, dy = ring[(head - trail_idx) % len(ring)]
        if trail_idx < 2:
            draw.rectangle((cx + dx, cy + dy, cx + dx + 1, cy + dy + 1), fill="white")
        else:
            draw.point((cx + dx, cy + dy), fill="white")


def draw_mini_glyph(
    draw: ImageDraw.ImageDraw,
    name: str,
    x: int,
    y: int,
    fill: str = "white",
) -> int:
    """
    Draws consistent 5-9 px wide micro-glyphs for footers and headers.
    Returns the occupied width in pixels.
    """
    glyph = name.lower().strip()

    if glyph == "check":
        # 7x5 px
        draw.line((x, y + 3, x + 2, y + 5), fill=fill)
        draw.line((x + 2, y + 5, x + 6, y + 1), fill=fill)
        return 7

    if glyph == "cross":
        # 5x5 px
        draw.line((x, y + 1, x + 4, y + 5), fill=fill)
        draw.line((x + 4, y + 1, x, y + 5), fill=fill)
        return 5

    if glyph == "warn":
        # 7x6 px triangle with !
        draw.polygon([(x + 3, y), (x, y + 5), (x + 6, y + 5)], outline=fill)
        draw.line((x + 3, y + 2, x + 3, y + 3), fill=fill)
        draw.point((x + 3, y + 4), fill=fill)
        return 7

    if glyph == "info":
        # 5x6 px
        draw.point((x + 2, y), fill=fill)
        draw.line((x + 2, y + 2, x + 2, y + 5), fill=fill)
        draw.line((x + 1, y + 5, x + 3, y + 5), fill=fill)
        return 5

    if glyph == "arrow_left":
        # 5x5 px
        draw.line((x + 4, y + 1, x + 1, y + 3), fill=fill)
        draw.line((x + 1, y + 3, x + 4, y + 5), fill=fill)
        return 5

    if glyph == "arrow_right":
        # 5x5 px
        draw.line((x + 1, y + 1, x + 4, y + 3), fill=fill)
        draw.line((x + 4, y + 3, x + 1, y + 5), fill=fill)
        return 5

    if glyph == "chevron_left":
        # 4x7 px for lateral carousel navigation
        draw.line((x + 3, y, x, y + 3), fill=fill)
        draw.line((x, y + 3, x + 3, y + 6), fill=fill)
        return 4

    if glyph == "chevron_right":
        # 4x7 px for lateral carousel navigation
        draw.line((x, y, x + 3, y + 3), fill=fill)
        draw.line((x + 3, y + 3, x, y + 6), fill=fill)
        return 4

    if glyph == "arrow_up":
        # 5x3 px
        draw.point((x + 2, y + 1), fill=fill)
        draw.line((x + 1, y + 2, x + 3, y + 2), fill=fill)
        draw.line((x, y + 3, x + 4, y + 3), fill=fill)
        return 5

    if glyph == "arrow_down":
        # 5x3 px
        draw.line((x, y + 1, x + 4, y + 1), fill=fill)
        draw.line((x + 1, y + 2, x + 3, y + 2), fill=fill)
        draw.point((x + 2, y + 3), fill=fill)
        return 5

    if glyph == "scroll":
        # 5x7 px up + down arrows
        draw.point((x + 2, y), fill=fill)
        draw.line((x + 1, y + 1, x + 3, y + 1), fill=fill)
        draw.line((x + 1, y + 4, x + 3, y + 4), fill=fill)
        draw.point((x + 2, y + 5), fill=fill)
        return 5

    if glyph == "refresh":
        # 6x6 px compact circular arrow
        draw.arc((x, y, x + 5, y + 5), 40, 320, fill=fill)
        draw.point((x + 4, y + 1), fill=fill)
        draw.point((x + 5, y + 2), fill=fill)
        return 6

    if glyph == "eye_closed":
        # 9x6 px solid pupil = hidden
        draw.ellipse((x, y, x + 8, y + 5), outline=fill)
        draw.rectangle((x + 3, y + 2, x + 4, y + 3), fill=fill)
        return 9

    if glyph == "eye_open":
        # 9x6 px hollow pupil = visible
        draw.ellipse((x, y, x + 8, y + 5), outline=fill)
        return 9

    if glyph == "bang":
        # 3x6 px exclamation mark for error headers
        draw.rectangle((x + 1, y, x + 1, y + 3), fill=fill)
        draw.point((x + 1, y + 5), fill=fill)
        return 3

    if glyph == "bolt":
        # 5x7 px charging bolt for battery telemetry
        draw.line((x + 3, y, x + 1, y + 3), fill=fill)
        draw.line((x + 1, y + 3, x + 4, y + 3), fill=fill)
        draw.line((x + 3, y + 3, x + 1, y + 6), fill=fill)
        return 5

    return 0


def draw_footer_bar(
    draw: ImageDraw.ImageDraw,
    left_text: str = "",
    hints: Optional[Sequence[Tuple[Optional[str], str]]] = None,
    font: Optional[ImageFont.ImageFont] = None,
    show_divider: bool = True,
    width: int = OLED_WIDTH,
) -> None:
    """
    Draws the unified contextual bottom bar (y=52..61) with a dotted separator.

    `hints` is a sequence of `(glyph_name, label)` tuples arranged from right
    to left with uniform spacing (e.g., `[("refresh", "K2"), ("arrow_left", "K3")]`).
    """
    active_font = font or get_small_font()

    if show_divider:
        draw_dotted_hline(draw, 4, width - 5, FOOTER_DIVIDER_Y, step=2)

    right_cursor = width - 5
    if hints:
        for glyph_name, label in reversed(hints):
            clean_label = sanitize_oled_text(label).strip()
            if not clean_label:
                continue
            label_w = measure_text_px(draw, clean_label, active_font)
            label_x = right_cursor - label_w + 1
            glyph_w = 0
            if glyph_name:
                # Known glyph widths
                glyph_widths = {
                    "check": 7,
                    "cross": 5,
                    "warn": 7,
                    "info": 5,
                    "arrow_left": 5,
                    "arrow_right": 5,
                    "arrow_up": 5,
                    "arrow_down": 5,
                    "scroll": 5,
                    "refresh": 6,
                    "eye_open": 9,
                    "eye_closed": 9,
                    "bang": 3,
                    "bolt": 5,
                }
                glyph_w = glyph_widths.get(glyph_name.lower(), 0)

            block_left = label_x - (glyph_w + 2 if glyph_w else 0)
            if block_left < CONTENT_LEFT:
                break

            draw_text_vcenter(
                draw,
                clean_label,
                x=label_x,
                y_top=FOOTER_TOP,
                y_bottom=FOOTER_BOTTOM,
                font=active_font,
                fill="white",
            )
            if glyph_name and glyph_w:
                draw_mini_glyph(draw, glyph_name, x=block_left, y=FOOTER_TOP + 2, fill="white")

            right_cursor = block_left - 6

    if left_text:
        max_left_px = max(12, right_cursor - CONTENT_LEFT)
        fitted_left = fit_text_px(draw, left_text, active_font, max_left_px)
        if fitted_left:
            draw_text_vcenter(
                draw,
                fitted_left,
                x=CONTENT_LEFT,
                y_top=FOOTER_TOP,
                y_bottom=FOOTER_BOTTOM,
                font=active_font,
                fill="white",
            )


def draw_clean_header_bar(
    draw: ImageDraw.ImageDraw,
    title: str,
    font: Optional[ImageFont.ImageFont] = None,
    left_glyph: Optional[str] = None,
    right_text: Optional[str] = None,
    right_reserved_px: int = 0,
    dotted_divider: bool = False,
    show_divider: bool = True,
    width: int = OLED_WIDTH,
) -> int:
    """
    Renders a lightweight frameless header (y=2..11 + divider at y=13).
    Returns the boundary X coordinate where the right zone starts.
    """
    active_font = font or get_small_font()
    left_x = 3
    if left_glyph:
        gw = draw_mini_glyph(draw, left_glyph, x=left_x, y=4, fill="white")
        if gw > 0:
            left_x += gw + 3

    right_edge = width - 4
    right_limit = right_edge + 1

    if right_text:
        clean_rt = sanitize_oled_text(right_text).strip()
        if clean_rt:
            rt_w = measure_text_px(draw, clean_rt, active_font)
            rt_x = max(left_x + 12, right_edge - rt_w + 1)
            draw_text_vcenter(
                draw,
                clean_rt,
                x=rt_x,
                y_top=HEADER_TOP,
                y_bottom=HEADER_BOTTOM - 1,
                font=active_font,
                fill="white",
            )
            right_limit = rt_x - 3
    elif right_reserved_px > 0:
        right_limit = max(left_x + 12, right_edge - right_reserved_px)

    max_title_px = max(12, right_limit - left_x)
    clean_title = fit_text_px(draw, title.upper(), active_font, max_title_px)
    if clean_title:
        draw_text_vcenter(
            draw,
            clean_title,
            x=left_x,
            y_top=HEADER_TOP,
            y_bottom=HEADER_BOTTOM - 1,
            font=active_font,
            fill="white",
        )

    if show_divider:
        if dotted_divider:
            draw_dotted_hline(draw, 2, width - 3, HEADER_DIVIDER_Y, step=2)
        else:
            draw.line((2, HEADER_DIVIDER_Y, width - 3, HEADER_DIVIDER_Y), fill="white")

    return right_limit


def draw_inverted_header_bar(
    draw: ImageDraw.ImageDraw,
    title: str,
    font: Optional[ImageFont.ImageFont] = None,
    icon_glyph: Optional[str] = "bang",
    right_text: Optional[str] = None,
    width: int = OLED_WIDTH,
) -> None:
    """
    Renders a high-contrast inverted header strip (white/black)
    strictly respecting the 1 px outer margin (y=1..12, x=2..width-3).
    """
    active_font = font or get_small_font()
    draw.rectangle((2, 1, width - 3, 12), fill="white")

    left_x = 5
    if icon_glyph:
        gw = draw_mini_glyph(draw, icon_glyph, x=left_x, y=4, fill="black")
        if gw > 0:
            left_x += gw + 3

    right_edge = width - 5
    right_limit = right_edge + 1
    if right_text:
        clean_rt = sanitize_oled_text(right_text).strip().upper()
        if clean_rt:
            rt_w = measure_text_px(draw, clean_rt, active_font)
            rt_x = max(left_x + 12, right_edge - rt_w + 1)
            draw_text_vcenter(
                draw,
                clean_rt,
                x=rt_x,
                y_top=1,
                y_bottom=12,
                font=active_font,
                fill="black",
            )
            right_limit = rt_x - 4

    max_title_px = max(12, right_limit - left_x)
    clean_title = fit_text_px(draw, title.upper(), active_font, max_title_px)
    if clean_title:
        draw_text_vcenter(
            draw,
            clean_title,
            x=left_x,
            y_top=1,
            y_bottom=12,
            font=active_font,
            fill="black",
        )


def draw_kv_row(
    draw: ImageDraw.ImageDraw,
    label: str,
    value: str,
    y: int,
    left_x: int = 3,
    right_x: int = 124,
    font: Optional[ImageFont.ImageFont] = None,
    min_gap: int = 6,
) -> None:
    """
    Draws a two-column tabular row: left-aligned label and right-aligned value,
    guaranteeing minimum spacing and zero overlap.
    """
    active_font = font or get_body_font()
    total_px = max(16, right_x - left_x + 1)
    clean_label = sanitize_oled_text(label).strip()
    clean_value = sanitize_oled_text(value).strip()

    if not clean_label and not clean_value:
        return

    if not clean_value:
        fitted = fit_text_px(draw, clean_label, active_font, total_px)
        if fitted:
            draw.text((left_x, y), fitted, font=active_font, fill="white")
        return

    if not clean_label:
        fitted = fit_text_px(draw, clean_value, active_font, total_px)
        if fitted:
            val_w = measure_text_px(draw, fitted, active_font)
            draw.text((max(left_x, right_x - val_w + 1), y), fitted, font=active_font, fill="white")
        return

    # Reserve enough space for short label and right-aligned value
    max_val_px = max(16, total_px - min_gap - 12)
    val_w = measure_text_px(draw, clean_value, active_font)
    lbl_w = measure_text_px(draw, clean_label, active_font)

    if lbl_w + min_gap + val_w <= total_px:
        fitted_lbl = clean_label
        fitted_val = clean_value
    else:
        # Prioritize showing the full label when short (<= 55% of width)
        lbl_budget = min(lbl_w, int(total_px * 0.45))
        fitted_lbl = fit_text_px(draw, clean_label, active_font, lbl_budget)
        fitted_lbl_w = measure_text_px(draw, fitted_lbl, active_font)
        val_budget = max(12, total_px - fitted_lbl_w - min_gap)
        fitted_val = fit_text_px(draw, clean_value, active_font, min(max_val_px, val_budget))

    if fitted_lbl:
        draw.text((left_x, y), fitted_lbl, font=active_font, fill="white")
    if fitted_val:
        final_val_w = measure_text_px(draw, fitted_val, active_font)
        draw.text((max(left_x, right_x - final_val_w + 1), y), fitted_val, font=active_font, fill="white")


def draw_gauge_bar(
    draw: ImageDraw.ImageDraw,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    ratio: float,
) -> None:
    """Draws a crisp 1-bit horizontal gauge bar with a thin outline."""
    clamped = max(0.0, min(1.0, float(ratio)))
    draw.rectangle((x1, y1, x2, y2), outline="white", fill="black")
    inner_left = x1 + 2
    inner_right = x2 - 2
    inner_top = y1 + 2
    inner_bottom = y2 - 2
    if inner_right < inner_left or inner_bottom < inner_top:
        return
    inner_max = inner_right - inner_left + 1
    fill_w = int(round(inner_max * clamped))
    if clamped > 0.02 and fill_w < 1:
        fill_w = 1
    if fill_w > 0:
        draw.rectangle(
            (inner_left, inner_top, min(inner_right, inner_left + fill_w - 1), inner_bottom),
            fill="white",
        )


def draw_battery_gauge(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    height: int,
    percentage: int,
    segments: int = 5,
) -> None:
    """
    Draws a 1-bit battery graphic with a positive terminal and lit segments
    proportional to the charge percentage (0..100).
    """
    pct = max(0, min(100, int(percentage)))
    body_right = x + max(14, width) - 4
    body_bottom = y + max(10, height) - 1
    draw.rectangle((x, y, body_right, body_bottom), outline="white", fill="black")

    # Right positive terminal
    nub_top = y + max(2, height // 4)
    nub_bottom = body_bottom - max(2, height // 4)
    if nub_bottom < nub_top:
        nub_bottom = nub_top
    draw.rectangle((body_right + 1, nub_top, x + width - 1, nub_bottom), fill="white")

    # Segmented interior with 2 px padding from outline
    in_left = x + 2
    in_right = body_right - 2
    in_top = y + 2
    in_bottom = body_bottom - 2
    in_w = in_right - in_left + 1
    if in_w <= 2 or in_bottom < in_top:
        return

    seg_count = max(1, segments)
    gap = 1
    usable_w = in_w - (gap * (seg_count - 1))
    if usable_w < seg_count:
        draw_gauge_bar(draw, x, y, body_right, body_bottom, pct / 100.0)
        return

    lit_segments = int(round((pct / 100.0) * seg_count))
    if pct > 0 and lit_segments == 0:
        lit_segments = 1

    seg_w = usable_w // seg_count
    extra = usable_w % seg_count
    cur_x = in_left
    for idx in range(seg_count):
        w_this = seg_w + (1 if idx < extra else 0)
        if idx < lit_segments:
            draw.rectangle((cur_x, in_top, cur_x + w_this - 1, in_bottom), fill="white")
        cur_x += w_this + gap


def draw_scroll_arrows(
    draw: ImageDraw.ImageDraw,
    can_up: bool,
    can_down: bool,
    x: int = 120,
    top_y: int = 16,
    bottom_y: int = 57,
) -> None:
    """Draws subtle up/down indicators when scrollable content is available."""
    if can_up:
        draw_mini_glyph(draw, "arrow_up", x=x, y=top_y, fill="white")
    if can_down:
        draw_mini_glyph(draw, "arrow_down", x=x, y=bottom_y, fill="white")


def draw_status_badge_icon(
    draw: ImageDraw.ImageDraw,
    kind: str,
    x: int,
    y: int,
) -> None:
    """
    Draws a crisp 12x12 px semantic icon for lightweight notice headers:
    - "ok": circle with checkmark
    - "info": circle with i
    - "warn": triangle with !
    - "warn_solid": solid white triangle with black !
    - "error": circle with x
    """
    token = kind.lower().strip()
    if token == "warn_solid":
        draw.polygon([(x + 5, y), (x, y + 9), (x + 10, y + 9)], fill="white")
        draw.line((x + 5, y + 3, x + 5, y + 6), fill="black")
        draw.point((x + 5, y + 8), fill="black")
        return

    if token == "warn":
        draw.polygon([(x + 5, y), (x, y + 10), (x + 10, y + 10)], outline="white")
        draw.line((x + 5, y + 3, x + 5, y + 6), fill="white")
        draw.point((x + 5, y + 8), fill="white")
        return

    draw.ellipse((x, y, x + 10, y + 10), outline="white")
    if token == "ok":
        draw.line((x + 2, y + 5, x + 4, y + 7), fill="white")
        draw.line((x + 4, y + 7, x + 8, y + 3), fill="white")
    elif token == "error":
        draw.line((x + 3, y + 3, x + 7, y + 7), fill="white")
        draw.line((x + 7, y + 3, x + 3, y + 7), fill="white")
    else:
        draw.point((x + 5, y + 3), fill="white")
        draw.line((x + 5, y + 5, x + 5, y + 8), fill="white")


def draw_titled_modal_box(
    draw: ImageDraw.ImageDraw,
    title: str,
    icon_glyph: Optional[str] = None,
    bottom_left_text: Optional[str] = None,
    bottom_right_text: Optional[str] = None,
    font: Optional[ImageFont.ImageFont] = None,
    width: int = OLED_WIDTH,
    height: int = OLED_HEIGHT,
) -> Tuple[int, int, int, int]:
    """
    Draws a W3-style TUI modal frame with embedded title/icon in the top border
    and embedded action hints in the bottom border.
    Returns the safe inner bounding box `(x1, y1, x2, y2)`.
    """
    active_font = font or get_small_font()
    x_left = 2
    y_top = 6
    x_right = width - 3
    y_bottom = height - 7

    draw.rectangle((x_left, y_top, x_right, y_bottom), outline="white", fill="black")

    # Embedded top segment: icon + uppercase title
    glyph_widths = {
        "bang": 3,
        "check": 7,
        "cross": 5,
        "info": 5,
        "warn": 7,
    }
    glyph_name = icon_glyph.lower().strip() if icon_glyph else ""
    gw = glyph_widths.get(glyph_name, 0)

    title_x = x_left + 4
    text_x = title_x + (gw + 3 if gw > 0 else 0)
    max_title_px = max(12, (x_right - 8) - text_x)
    clean_title = fit_text_px(draw, title.upper(), active_font, max_title_px)
    title_w = measure_text_px(draw, clean_title, active_font) if clean_title else 0

    end_x = (text_x + title_w + 1) if clean_title else (title_x + gw + 1)
    draw.line((title_x - 2, y_top, min(x_right - 3, end_x), y_top), fill="black")

    if gw > 0:
        draw_mini_glyph(draw, glyph_name, x=title_x, y=3, fill="white")
    if clean_title:
        draw_text_vcenter(
            draw,
            clean_title,
            x=text_x,
            y_top=2,
            y_bottom=10,
            font=active_font,
            fill="white",
        )

    # Embedded hints on the bottom border
    right_limit = x_right - 4
    if bottom_right_text:
        clean_br = fit_text_px(draw, bottom_right_text.upper(), active_font, max(12, x_right - x_left - 12))
        if clean_br:
            rw = measure_text_px(draw, clean_br, active_font)
            rx = x_right - 5 - rw + 1
            draw.line((max(x_left + 3, rx - 2), y_bottom, min(x_right - 3, rx + rw + 1), y_bottom), fill="black")
            draw_text_vcenter(
                draw,
                clean_br,
                x=rx,
                y_top=53,
                y_bottom=61,
                font=active_font,
                fill="white",
            )
            right_limit = rx - 6

    if bottom_left_text:
        lx = x_left + 6
        max_bl = max(12, right_limit - lx)
        clean_bl = fit_text_px(draw, bottom_left_text.upper(), active_font, max_bl)
        if clean_bl:
            lw = measure_text_px(draw, clean_bl, active_font)
            draw.line((lx - 2, y_bottom, min(right_limit - 1, lx + lw + 1), y_bottom), fill="black")
            draw_text_vcenter(
                draw,
                clean_bl,
                x=lx,
                y_top=53,
                y_bottom=61,
                font=active_font,
                fill="white",
            )

    return (x_left + 4, 14, x_right - 4, 50)


# ---------------------------------------------------------------------------
# Unified Technical Detail Card primitives (Hybrid P1+P2+P3)
# ---------------------------------------------------------------------------

_MINI_GLYPH_WIDTHS = {
    "check": 7,
    "cross": 5,
    "warn": 7,
    "info": 5,
    "arrow_left": 5,
    "arrow_right": 5,
    "chevron_left": 4,
    "chevron_right": 4,
    "arrow_up": 5,
    "arrow_down": 5,
    "scroll": 5,
    "refresh": 6,
    "eye_open": 9,
    "eye_closed": 9,
    "bang": 3,
    "bolt": 5,
}


def draw_status_dot(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    active: bool = True,
    radius: int = 2,
) -> None:
    """Draws a compact circular status dot (solid=active, hollow=inactive)."""
    r = max(1, radius)
    box = (cx - r, cy - r, cx + r, cy + r)
    if active:
        draw.ellipse(box, fill="white", outline="white")
    else:
        draw.ellipse(box, fill="black", outline="white")


def draw_signal_bars(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    signal_pct: int,
    bars: int = 4,
) -> int:
    """
    Draws a compact Wi-Fi signal meter (4 ascending bars, 11x8 px).
    Unlit bars show a 1 px base tick for crisp 1-bit legibility.
    Returns the total occupied width in pixels.
    """
    pct = max(0, min(100, int(signal_pct)))
    count = max(1, bars)
    lit = 0
    if pct > 0:
        lit = min(count, max(1, int((pct + (100 / count) - 1) // (100 / count))))

    heights = (2, 4, 6, 8) if count == 4 else tuple(max(2, int(round(8 * (i + 1) / count))) for i in range(count))
    base_y = y + 7
    cur_x = x
    for idx in range(count):
        h = heights[idx]
        if idx < lit:
            draw.rectangle((cur_x, base_y - h + 1, cur_x + 1, base_y), fill="white")
        else:
            draw.line((cur_x, base_y, cur_x + 1, base_y), fill="white")
        cur_x += 3
    return (count * 3) - 1


def draw_dotted_vline(
    draw: ImageDraw.ImageDraw,
    x: int,
    y1: int,
    y2: int,
    step: int = 2,
) -> None:
    """Draws a subtle dotted vertical guide for 1-bit tabular columns."""
    for py in range(y1, y2 + 1, max(1, step)):
        draw.point((x, py), fill="white")


def draw_hero_metric_row(
    draw: ImageDraw.ImageDraw,
    tag: str,
    value: str,
    y: int = 15,
    left_x: int = 6,
    right_x: int = 121,
    font: Optional[ImageFont.ImageFont] = None,
    small_font: Optional[ImageFont.ImageFont] = None,
    status_active: Optional[bool] = None,
    signal_pct: Optional[int] = None,
) -> None:
    """
    Renders a clean hero metric row (Proposal A) using the standard font (10 px):
    - No inverted badges or decorative dots crowding the OLED.
    - With `signal_pct`: left-aligned text and right-aligned signal bars.
    - Without side widget: hero value cleanly centered inside the frame.
    """
    body_font = font or get_body_font()
    row_bottom = y + 9

    if signal_pct is not None:
        bars_w = 11
        bars_x = right_x - bars_w + 1
        draw_signal_bars(draw, x=bars_x, y=y + 1, signal_pct=signal_pct, bars=4)
        max_val_px = max(12, (bars_x - 4) - left_x + 1)
        fitted_val = fit_text_px(draw, value, body_font, max_val_px)
        if fitted_val:
            draw_text_vcenter(
                draw,
                fitted_val,
                x=left_x,
                y_top=y,
                y_bottom=row_bottom,
                font=body_font,
                fill="white",
            )
        return

    total_px = max(12, right_x - left_x + 1)
    fitted_val = fit_text_px(draw, value, body_font, total_px)
    if fitted_val:
        val_w = measure_text_px(draw, fitted_val, body_font)
        val_x = left_x + max(0, (total_px - val_w) // 2)
        draw_text_vcenter(
            draw,
            fitted_val,
            x=val_x,
            y_top=y,
            y_bottom=row_bottom,
            font=body_font,
            fill="white",
        )


def draw_tabular_kv_row(
    draw: ImageDraw.ImageDraw,
    label: str,
    value: str,
    y: int,
    left_x: int = 6,
    gutter_x: int = 36,
    right_x: int = 121,
    font: Optional[ImageFont.ImageFont] = None,
    status_active: Optional[bool] = None,
) -> None:
    """
    Draws a fixed-column tabular row with a vertical dotted guide (P3):
    short left-aligned label + dotted separator + aligned value.
    """
    active_font = font or get_compact_font()
    row_bottom = y + 7

    lbl_max_px = max(10, gutter_x - left_x - 3)
    fitted_lbl = fit_text_px(draw, label.upper(), active_font, lbl_max_px, ellipsis="")
    if fitted_lbl:
        draw_text_vcenter(
            draw,
            fitted_lbl,
            x=left_x,
            y_top=y,
            y_bottom=row_bottom,
            font=active_font,
            fill="white",
        )

    draw_dotted_vline(draw, gutter_x, y + 1, y + 6, step=2)

    val_left = gutter_x + 4
    val_right = right_x
    if status_active is not None:
        dot_cx = right_x - 2
        draw_status_dot(draw, cx=dot_cx, cy=y + 3, active=status_active, radius=2)
        val_right = dot_cx - 6

    val_max_px = max(12, val_right - val_left + 1)
    fitted_val = fit_text_px(draw, value, active_font, val_max_px)
    if fitted_val:
        draw_text_vcenter(
            draw,
            fitted_val,
            x=val_left,
            y_top=y,
            y_bottom=row_bottom,
            font=active_font,
            fill="white",
        )


def draw_instrument_frame(
    draw: ImageDraw.ImageDraw,
    title: str,
    icon_glyph: Optional[str] = None,
    right_text: Optional[str] = None,
    page_index: int = 0,
    total_pages: int = 1,
    is_loading: bool = False,
    loading_tick: int = 0,
    bottom_left: Optional[Tuple[Optional[str], str]] = None,
    bottom_right: Optional[Tuple[Optional[str], str]] = None,
    font: Optional[ImageFont.ImageFont] = None,
    width: int = OLED_WIDTH,
    height: int = OLED_HEIGHT,
) -> Tuple[int, int, int, int]:
    """
    Unified instrument-style technical frame (P2) for detail views:
    - Thin 1 px border (2, 6) - (width-3, height-7) consistent with NoticeView.
    - Embedded top border: micro-icon + title on the left and pagination dots /
      status / loading indicator on the right.
    - Embedded bottom border: contextual shortcuts with micro-glyphs (K2 / K3).
    Returns the safe inner bounding rectangle `(x1, y1, x2, y2)`.
    """
    active_font = font or get_small_font()
    x_left = 2
    y_top = 6
    x_right = width - 3
    y_bottom = height - 7

    draw.rectangle((x_left, y_top, x_right, y_bottom), outline="white", fill="black")

    # --- Top-right slot: loading indicator, pagination, or status ---
    top_right_limit = x_right - 6
    if is_loading:
        # 3 subtle animated dots embedded in the top-right border
        dots_w = 11
        start_x = x_right - 5 - dots_w + 1
        draw.line((start_x - 2, y_top, min(x_right - 3, start_x + dots_w + 1), y_top), fill="black")
        active_dot = loading_tick % 3
        for idx in range(3):
            dx = start_x + (idx * 4)
            if idx == active_dot:
                draw.rectangle((dx, y_top - 1, dx + 2, y_top + 1), fill="white")
            else:
                draw.point((dx + 1, y_top), fill="white")
        top_right_limit = start_x - 5
    elif total_pages > 1:
        if total_pages <= 6:
            dots_w = (total_pages * 5) - 2
            start_x = x_right - 5 - dots_w + 1
            draw.line((start_x - 2, y_top, min(x_right - 3, start_x + dots_w + 1), y_top), fill="black")
            clamped_idx = max(0, min(page_index, total_pages - 1))
            for idx in range(total_pages):
                dx = start_x + (idx * 5)
                if idx == clamped_idx:
                    draw.rectangle((dx, y_top - 1, dx + 2, y_top + 1), fill="white")
                else:
                    draw.point((dx + 1, y_top), fill="white")
            top_right_limit = start_x - 5
        else:
            counter = f"{max(1, min(page_index + 1, total_pages))}/{total_pages}"
            cw = measure_text_px(draw, counter, active_font)
            cx = x_right - 5 - cw + 1
            draw.line((max(x_left + 16, cx - 2), y_top, min(x_right - 3, cx + cw + 1), y_top), fill="black")
            draw_text_vcenter(draw, counter, x=cx, y_top=2, y_bottom=10, font=active_font, fill="white")
            top_right_limit = cx - 5
    elif right_text:
        clean_rt = fit_text_px(draw, right_text.upper(), active_font, max_px=34, ellipsis="")
        if clean_rt:
            rw = measure_text_px(draw, clean_rt, active_font)
            rx = x_right - 5 - rw + 1
            draw.line((max(x_left + 16, rx - 2), y_top, min(x_right - 3, rx + rw + 1), y_top), fill="black")
            draw_text_vcenter(draw, clean_rt, x=rx, y_top=2, y_bottom=10, font=active_font, fill="white")
            top_right_limit = rx - 5

    # --- Top-left slot: optional micro-icon + title ---
    glyph_name = icon_glyph.lower().strip() if icon_glyph else ""
    gw = _MINI_GLYPH_WIDTHS.get(glyph_name, 0)
    title_x = x_left + 4
    text_x = title_x + (gw + 3 if gw > 0 else 0)
    max_title_px = max(12, top_right_limit - text_x)
    clean_title = fit_text_px(draw, title.upper(), active_font, max_title_px)
    title_w = measure_text_px(draw, clean_title, active_font) if clean_title else 0

    end_x = (text_x + title_w + 1) if clean_title else (title_x + gw + 1)
    if clean_title or gw > 0:
        draw.line((title_x - 2, y_top, min(top_right_limit, end_x), y_top), fill="black")
    if gw > 0:
        draw_mini_glyph(draw, glyph_name, x=title_x, y=3, fill="white")
    if clean_title:
        draw_text_vcenter(draw, clean_title, x=text_x, y_top=2, y_bottom=10, font=active_font, fill="white")

    # --- Embedded bottom border: contextual action hints ---
    bottom_right_limit = x_right - 4
    if bottom_right is not None:
        br_glyph, br_label = bottom_right
        clean_br = fit_text_px(draw, br_label.upper(), active_font, max_px=48)
        if clean_br:
            br_gname = br_glyph.lower().strip() if br_glyph else ""
            br_gw = _MINI_GLYPH_WIDTHS.get(br_gname, 0)
            lw = measure_text_px(draw, clean_br, active_font)
            total_w = lw + (br_gw + 2 if br_gw > 0 else 0)
            start_x = x_right - 5 - total_w + 1
            draw.line(
                (max(x_left + 3, start_x - 2), y_bottom, min(x_right - 3, start_x + total_w + 1), y_bottom),
                fill="black",
            )
            if br_gw > 0:
                draw_mini_glyph(draw, br_gname, x=start_x, y=54, fill="white")
                lbl_x = start_x + br_gw + 2
            else:
                lbl_x = start_x
            draw_text_vcenter(draw, clean_br, x=lbl_x, y_top=53, y_bottom=61, font=active_font, fill="white")
            bottom_right_limit = start_x - 6

    if bottom_left is not None:
        bl_glyph, bl_label = bottom_left
        bl_gname = bl_glyph.lower().strip() if bl_glyph else ""
        bl_gw = _MINI_GLYPH_WIDTHS.get(bl_gname, 0)
        start_x = x_left + 6
        max_bl_px = max(10, bottom_right_limit - start_x - (bl_gw + 2 if bl_gw > 0 else 0))
        clean_bl = fit_text_px(draw, bl_label.upper(), active_font, max_px=max_bl_px)
        if clean_bl:
            lw = measure_text_px(draw, clean_bl, active_font)
            total_w = lw + (bl_gw + 2 if bl_gw > 0 else 0)
            draw.line(
                (start_x - 2, y_bottom, min(bottom_right_limit - 1, start_x + total_w + 1), y_bottom),
                fill="black",
            )
            if bl_gw > 0:
                draw_mini_glyph(draw, bl_gname, x=start_x, y=54, fill="white")
                lbl_x = start_x + bl_gw + 2
            else:
                lbl_x = start_x
            draw_text_vcenter(draw, clean_bl, x=lbl_x, y_top=53, y_bottom=61, font=active_font, fill="white")

    return (x_left + 4, 13, x_right - 4, 51)

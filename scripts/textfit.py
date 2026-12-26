#!/usr/bin/env python3
"""Shared text-fit estimation for build_deck.py and validate_deck.py.

Widths are estimated with PIL font metrics when a TTF is available, otherwise a
deterministic character-class heuristic (CJK = 1.0 em, ASCII ~0.55 em). The same
function is used at build time and validation time so checks are consistent.
"""
import os
import re

_FONT_CACHE = {}
FONT_FLOOR = {"title": 26, "body": 18, "caption": 11, "footer": 9}


def _find_ttf():
    try:
        import matplotlib
        p = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf", "DejaVuSans.ttf")
        if os.path.exists(p):
            return p
    except Exception:
        pass
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            return p
    return None


def _pil_font(size_pt):
    key = int(size_pt * 4)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    font = None
    ttf = _find_ttf()
    if ttf:
        try:
            from PIL import ImageFont
            font = ImageFont.truetype(ttf, key)  # 4x px per pt for precision
        except Exception:
            font = None
    _FONT_CACHE[key] = font
    return font


def char_width_em(ch):
    o = ord(ch)
    if o >= 0x2E80:  # CJK & fullwidth
        return 1.0
    if ch in "ilj|.,:;'!()[] ":
        return 0.32
    if ch in "mwMW@%":
        return 0.9
    if ch.isupper():
        return 0.68
    if ch.isdigit():
        return 0.56
    return 0.52


def text_width_pt(text, size_pt):
    font = _pil_font(size_pt)
    if font is not None:
        try:
            w = font.getlength(text) / 4.0
            # PIL DejaVu lacks CJK; add CJK estimate for missing glyphs
            cjk = sum(1 for c in text if ord(c) >= 0x2E80)
            if cjk:
                w = font.getlength("".join(c for c in text if ord(c) < 0x2E80)) / 4.0 + cjk * size_pt
            return w
        except Exception:
            pass
    return sum(char_width_em(c) for c in text) * size_pt


def wrap_lines(text, size_pt, box_width_pt):
    """Word-aware greedy wrap for Latin text; character wrap for CJK. Returns
    list of lines. Handles explicit newlines. Avoids splitting Latin words."""
    lines = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        # segments: individual CJK chars, whole Latin words, whitespace runs
        segs = re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9][^\s\u4e00-\u9fff]*|\s+|[^\s\u4e00-\u9fff]", para)
        cur = ""
        for seg in segs:
            if text_width_pt(cur + seg, size_pt) <= box_width_pt or not cur.strip():
                cur += seg
            else:
                lines.append(cur.rstrip())
                cur = seg.lstrip()
                if text_width_pt(cur, size_pt) > box_width_pt:
                    # single long token: char-split it
                    acc = ""
                    for ch in cur:
                        if text_width_pt(acc + ch, size_pt) <= box_width_pt or not acc:
                            acc += ch
                        else:
                            lines.append(acc)
                            acc = ch
                    cur = acc
        lines.append(cur.rstrip())
    return lines


def fit_text(text, size_pt, box_width_pt, box_height_pt, floor_pt, line_spacing=1.18):
    """Return (size_pt, lines, overflow_bool). Shrinks to floor, never below.

    overflow True means content still exceeds the box at the floor size; caller
    must rewrite/move content instead of shrinking further.
    """
    size = size_pt
    while True:
        lines = wrap_lines(text, size, box_width_pt)
        h = len(lines) * size * line_spacing
        if h <= box_height_pt or size <= floor_pt:
            return size, lines, h > box_height_pt
        size = max(floor_pt, size - 1)


def emu_to_pt(emu):
    return emu / 12700.0
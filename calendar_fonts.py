"""Font selection. PDF's built-in fonts have no ă, ș or ț, so installed fonts fill the gap."""
import os
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont

_BUILT_IN = {
    "Helvetica": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Times-Roman": ("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"),
    "Courier": ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"),
}
_STYLES = ("Normal", "Bold", "Italic", "Bold-Italic")

# Files for each style, in the order of _STYLES. Used as fallback in this order.
_INSTALLED = {
    "Liberation Sans": ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf",
                        "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "DejaVu Sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf",
                    "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
    "Noto Sans": ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf",
                  "NotoSans-Italic.ttf", "NotoSans-BoldItalic.ttf"),
}


@lru_cache(maxsize=None)
def _font_files():
    """Map lower-case file names of installed TrueType fonts to their paths."""
    if sys.platform == "win32":
        folders = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
    elif sys.platform == "darwin":
        folders = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    else:
        folders = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local/share/fonts"]
    return {path.name.lower(): path for folder in folders if folder.is_dir()
            for path in folder.rglob("*.[tT][tT][fF]")}


@lru_cache(maxsize=None)
def installed_families():
    return [family for family, names in _INSTALLED.items() if names[0].lower() in _font_files()]


def font_families():
    """Families that can be chosen on this computer."""
    return list(_BUILT_IN) + installed_families()


def ui_font_path():
    """A font file for the interface, able to show Romanian letters."""
    for name in ("roboto-regular.ttf", "dejavusans.ttf", "liberationsans-regular.ttf", "arial.ttf"):
        if name in _font_files():
            return str(_font_files()[name])
    return None


@lru_cache(maxsize=None)
def font_name(family, style):
    """Return the PDF font name for a family and style, registering it if needed."""
    index = _STYLES.index(style)
    if family in _BUILT_IN:
        return _BUILT_IN[family][index]
    if family not in installed_families():
        return _BUILT_IN["Helvetica"][index]  # Settings from another computer
    path = _font_files().get(_INSTALLED[family][index].lower())
    if path is None:  # This style is not installed
        return font_name(family, "Normal") if index else "Helvetica"
    name = path.stem
    try:
        pdfmetrics.registerFont(TTFont(name, str(path)))
    except TTFError:
        return _BUILT_IN["Helvetica"][index]
    return name


def _encodable(text):
    try:
        text.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def fit_font(text, font):
    """Return (text, font) that can be drawn, switching font only if letters are missing."""
    style = next((_STYLES[names.index(font)] for names in _BUILT_IN.values() if font in names), None)
    if style is None or _encodable(text):
        return text, font
    if installed_families():
        return text, font_name(installed_families()[0], style)
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return plain.encode("cp1252", "replace").decode("cp1252"), font


def text_width(text, font, size):
    text, font = fit_font(text, font)
    return pdfmetrics.stringWidth(text, font, size)


def draw_text(c, x, y, text, font, size, align="left"):
    text, font = fit_font(text, font)
    c.setFont(font, size)
    {"left": c.drawString, "center": c.drawCentredString, "right": c.drawRightString}[align](x, y, text)


def wrap_text(text, font, size, width, max_lines):
    """Wrap text at spaces into at most max_lines, shortening what does not fit."""
    lines = []
    for word in text.split():
        if lines and text_width(f"{lines[-1]} {word}", font, size) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return [shorten(line, font, size, width) for line in lines]


def shorten(text, font, size, width):
    if text_width(text, font, size) <= width:
        return text
    while text and text_width(text + "...", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "..."

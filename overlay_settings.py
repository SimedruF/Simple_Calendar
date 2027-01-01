"""Settings and marked days of the transparent desktop calendar."""
from dataclasses import dataclass, field, fields
from datetime import date

from calendar_settings import LANGUAGES, load_json, load_settings, save_json, settings_path

SHAPES = ("circle", "square", "fill", "underline", "dot")
LAYERS = ("bottom", "normal", "top")

# Allowed range of each number
RANGES = {
    "num_months": (1, 24), "columns": (1, 12), "first_month": (-23, 12), "size": (8, 48),
    "background_opacity": (0, 100), "text_opacity": (20, 100),
}


@dataclass
class Mark:
    """A day marked by the user."""
    day: str  # ISO date
    shape: str = "circle"
    color: tuple = (255, 215, 0)
    note: str = ""
    yearly: bool = False

    def __post_init__(self):
        date.fromisoformat(self.day)
        self.color = _color(self.color)
        if self.shape not in SHAPES:
            raise ValueError(f"unknown shape {self.shape!r}")

    def is_on(self, day):
        marked = date.fromisoformat(self.day)
        if self.yearly:
            return (marked.month, marked.day) == (day.month, day.day)
        return marked == day


@dataclass
class OverlaySettings:
    x: int | None = None  # None until the calendar is first moved or shown
    y: int | None = None
    locked: bool = False
    layer: str = "bottom"

    num_months: int = 6
    columns: int = 1
    first_month: int = 0  # Relative to the current month; -1 makes the current month the second one
    language: str = field(default_factory=lambda: load_settings()[0].language)

    size: int = 16  # Height of the day numbers, in pixels; everything else follows
    font_family: str = ""  # Empty means the first available of the preferred fonts
    uppercase: bool = True
    shadow: bool = True
    text_opacity: int = 100
    background_opacity: int = 0

    text_color: tuple = (255, 255, 255)
    weekend_color: tuple = (255, 170, 170)
    holiday_color: tuple = (255, 95, 95)
    today_color: tuple = (255, 0, 0)
    birthday_color: tuple = (255, 150, 200)
    background_color: tuple = (0, 0, 0)

    show_week_numbers: bool = True
    show_holidays: bool = True
    show_birthdays: bool = True
    show_moon_phases: bool = False

    marks: list = field(default_factory=list)  # [Mark]

    def mark_on(self, day):
        """The mark shown on a day; one for that exact date wins over a yearly one."""
        found = [mark for mark in self.marks if mark.is_on(day)]
        return min(found, key=lambda mark: mark.yearly, default=None)


def _color(value):
    color = tuple(int(v) for v in value)
    if len(color) != 3 or not all(0 <= v <= 255 for v in color):
        raise ValueError("invalid color")
    return color


def _from_json(data):
    defaults = OverlaySettings()
    values = {}
    for name in {f.name for f in fields(OverlaySettings)} & data.keys():
        value, default = data[name], getattr(defaults, name)
        if name in ("x", "y"):
            value = None if value is None else int(value)
        elif name == "marks":
            value = [Mark(**mark) for mark in value]
        elif isinstance(default, tuple):
            value = _color(value)
        elif type(value) is not type(default):
            raise ValueError(f"invalid value for {name}")
        if name in RANGES and not RANGES[name][0] <= value <= RANGES[name][1]:
            raise ValueError(f"{name} out of range")
        values[name] = value
    settings = OverlaySettings(**values)
    if settings.layer not in LAYERS or settings.language not in LANGUAGES:
        raise ValueError("unknown option")
    return settings


def overlay_path():
    """Kept next to the settings of the main application, which overwrites its own file."""
    return settings_path().with_name("overlay.json")


def load_overlay():
    return load_json(overlay_path(), _from_json, OverlaySettings)


def save_overlay(settings):
    save_json(overlay_path(), settings)

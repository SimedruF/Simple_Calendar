"""Calendar settings: what to draw and how, plus saving them between sessions."""
import json
import os
import sys
from calendar import isleap, monthrange
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path

from calendar_data import ROMANIAN_HOLIDAY_NAMES, holidays_for_year

MIN_YEAR, MAX_YEAR = 1900, 2100

# Setting value -> label shown to the user
FORMATS = {
    "office": "Office cards (A4)",
    "full": "12 months/page (A4 landscape)",
    "monthly": "1 month/page with photo and notes (A4)",
    "both": "Office cards + 12 months/page",
    "all": "All formats",
}
OFFICE_LAYOUTS = {
    "half": "4 months, half page",
    "eight": "8 months, full page",
    "copies": "4 months, two copies per page",
}
LANGUAGES = {"en": "English", "ro": "Română"}
FONT_STYLES = ("Normal", "Bold", "Italic", "Bold-Italic")


@dataclass
class Birthday:
    month: int
    day: int
    name: str = ""
    year: int | None = None  # Birth year, if known

    def __post_init__(self):
        date(self.year or 2000, self.month, self.day)  # Raises ValueError if it does not exist

    def day_in(self, year):
        """Day of the month to mark; 29 February moves to the 28th in common years."""
        if (self.month, self.day) == (2, 29) and not isleap(year):
            return 28
        return self.day

    def label(self, year, show_age=True):
        """Name, with the age reached in the given year when it is known."""
        if show_age and self.year and year > self.year:
            return f"{self.name} ({year - self.year})"
        return self.name


@dataclass
class CalendarSettings:
    year: int = field(default_factory=lambda: date.today().year)
    format: str = "both"
    office_layout: str = "half"
    language: str = "en"
    output_dir: str = ""  # Empty means the application folder
    photo_dir: str = ""

    font_family: str = "Helvetica"
    font_style: str = "Bold"
    month_font_size: int = 12
    day_font_size: int = 11

    # Colors are RGB, 0-255
    bg_color: tuple = (255, 255, 255)
    normal_text_color: tuple = (0, 0, 0)
    weekend_bg_color: tuple = (240, 240, 240)
    holiday_bg_color: tuple = (255, 230, 230)
    week_num_text_color: tuple = (128, 128, 128)
    week_num_bg_color: tuple = (255, 255, 255)
    equinox_circle_color: tuple = (0, 128, 255)
    moon_phase_color: tuple = (76, 76, 153)
    birthday_square_color: tuple = (255, 191, 204)

    show_week_numbers: bool = True
    highlight_holidays: bool = True
    show_equinoxes: bool = False
    show_moon_phases: bool = False
    moon_phase_size: int = 10
    show_birthdays: bool = False
    show_birthday_legend: bool = True
    show_ages: bool = True

    disabled_holidays: list = field(default_factory=list)  # English holiday names
    custom_holidays: dict = field(default_factory=dict)  # {month: [days]}
    birthdays: list = field(default_factory=list)  # [Birthday]

    def holiday_names(self, year):
        """Holidays to highlight, as {month: {day: [names]}} in the calendar language."""
        result = {}
        for month, days in holidays_for_year(year).items():
            result[month] = {}
            for day, names in days.items():
                names = [name for name in names if name not in self.disabled_holidays]
                if names:
                    if self.language == "ro":
                        names = [ROMANIAN_HOLIDAY_NAMES[name] for name in names]
                    result[month][day] = names
            for day in self.custom_holidays.get(month, []):
                if day <= monthrange(year, month)[1]:
                    result[month].setdefault(day, [])
        return result

    def birthdays_in(self, year, month):
        """Birthdays to mark in a month, as {day: [Birthday]} sorted by day."""
        result = {}
        if self.show_birthdays:
            for birthday in sorted(self.birthdays, key=lambda b: (b.day, b.name)):
                if birthday.month == month:
                    result.setdefault(birthday.day_in(year), []).append(birthday)
        return result

    def output_folder(self):
        return Path(self.output_dir).expanduser() if self.output_dir else Path(__file__).resolve().parent


def parse_days(text, month):
    """
    Parse comma-separated days of a month.

    Returns (valid days, invalid entries) so that one typo does not discard the rest.
    """
    days, invalid = [], []
    for part in filter(None, (part.strip() for part in text.split(","))):
        # A leap year, so that 29 February is accepted
        if part.isdecimal() and 1 <= int(part) <= monthrange(2000, month)[1]:
            if int(part) not in days:
                days.append(int(part))
        else:
            invalid.append(part)
    return days, invalid


def settings_path():
    """Location of the settings file; SIMPLE_CALENDAR_CONFIG overrides it."""
    if os.environ.get("SIMPLE_CALENDAR_CONFIG"):
        return Path(os.environ["SIMPLE_CALENDAR_CONFIG"])
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "simple-calendar" / "settings.json"


def _from_json(data):
    known = {f.name: f for f in fields(CalendarSettings)}
    defaults = CalendarSettings()
    values = {}
    for name, value in data.items():
        if name not in known:
            continue  # Written by another version
        default = getattr(defaults, name)
        if isinstance(default, tuple):
            value = tuple(int(v) for v in value)
            if len(value) != 3 or not all(0 <= v <= 255 for v in value):
                raise ValueError(f"invalid color for {name}")
        elif type(value) is not type(default):
            raise ValueError(f"invalid value for {name}")
        values[name] = value
    values["birthdays"] = [Birthday(**b) for b in values.get("birthdays", [])]
    values["custom_holidays"] = {
        int(month): [int(day) for day in days]
        for month, days in values.get("custom_holidays", {}).items()
    }
    settings = CalendarSettings(**values)
    for value, allowed in ((settings.format, FORMATS), (settings.office_layout, OFFICE_LAYOUTS),
                           (settings.language, LANGUAGES), (settings.font_style, FONT_STYLES)):
        if value not in allowed:
            raise ValueError(f"unknown option {value!r}")
    if not MIN_YEAR <= settings.year <= MAX_YEAR:
        raise ValueError("year out of range")
    # A year saved long ago is not useful any more, one planned ahead is
    settings.year = max(settings.year, defaults.year)
    return settings


def load_json(path, parse, default):
    """
    Read a settings file with the given parser. Returns (settings, warning or None).

    An unreadable file is kept with a .bak ending instead of being overwritten.
    """
    path = Path(path)
    if not path.exists():
        return default(), None
    try:
        return parse(json.loads(path.read_text(encoding="utf-8"))), None
    except (ValueError, TypeError, AttributeError) as error:
        backup = path.with_name(path.name + ".bak")
        os.replace(path, backup)
        return default(), f"Settings could not be read ({error}); defaults loaded, old file kept as {backup}"


def save_json(path, settings):
    """Write a settings object in one step, so that the file is never half-written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def load_settings(path=None):
    """Load the saved settings. Returns (settings, warning or None)."""
    return load_json(path or settings_path(), _from_json, CalendarSettings)


def save_settings(settings, path=None):
    save_json(path or settings_path(), settings)

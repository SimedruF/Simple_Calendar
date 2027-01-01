"""Import and export of iCalendar (.ics) files."""
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from calendar_settings import Birthday


def _escape(text):
    return re.sub(r"([\\;,])", r"\\\1", text).replace("\n", "\\n")


def _unescape(text):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], text)


def _fold(line):
    """Split a line so that no part is over 75 bytes, as the format requires."""
    parts, current, size = [], "", 0
    for char in line:
        length = len(char.encode())
        if size + length > 75:
            parts.append(current)
            current, size = " ", 1
        current += char
        size += length
    return "\r\n".join(parts + [current])


def export_ics(path, settings):
    """
    Write the selected holidays and all birthdays. Returns the number of events.

    Birthdays repeat every year. Holidays are written for settings.year only,
    because some of them move.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Simple Calendar//EN", "CALSCALE:GREGORIAN"]
    romanian = settings.language == "ro"
    count = 0

    def add(uid, day, summary, *extra):
        nonlocal count
        count += 1
        lines.extend(["BEGIN:VEVENT", f"UID:{uid}@simple-calendar", f"DTSTAMP:{stamp}",
                      f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                      f"SUMMARY:{_escape(summary)}", "TRANSP:TRANSPARENT", *extra, "END:VEVENT"])

    for month, days in settings.holiday_names(settings.year).items():
        for day, names in days.items():
            summary = " / ".join(names) or ("Zi liberă" if romanian else "Holiday")
            add(f"holiday-{settings.year}{month:02}{day:02}", date(settings.year, month, day), summary,
                "CATEGORIES:HOLIDAY")

    for index, birthday in enumerate(settings.birthdays):
        # Without a birth year, 29 February has to start in a leap year
        start_year = birthday.year or (2000 if (birthday.month, birthday.day) == (2, 29) else settings.year)
        name = birthday.name or ("Zi de naștere" if romanian else "Birthday")
        extra = ["RRULE:FREQ=YEARLY", "CATEGORIES:BIRTHDAY"]
        if birthday.year:
            extra.append(f"X-SIMPLE-CALENDAR-BIRTH-YEAR:{birthday.year}")
        add(f"birthday-{birthday.month:02}{birthday.day:02}-{index}",
            date(start_year, birthday.month, birthday.day), name, *extra)

    lines.append("END:VCALENDAR")
    Path(path).write_bytes(("\r\n".join(_fold(line) for line in lines) + "\r\n").encode("utf-8"))
    return count


def import_birthdays(path):
    """
    Read birthdays: events that repeat yearly or are in a birthday category.

    Returns (birthdays, number of other events skipped). The start year of an
    event is often not the birth year, so it is used only when this
    application wrote the file.
    """
    text = Path(path).read_text(encoding="utf-8-sig")
    if "BEGIN:VCALENDAR" not in text.upper():
        raise ValueError("not an iCalendar file")
    birthdays, skipped = [], 0
    event, depth = None, 0
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        name, _, value = line.partition(":")
        name = name.split(";")[0].upper()
        if name == "BEGIN" and value.strip().upper() == "VEVENT":
            event, depth = {}, 0
        elif event is None:
            continue
        elif name == "BEGIN":
            depth += 1  # An alarm inside the event
        elif name == "END" and depth:
            depth -= 1
        elif name == "END":
            is_birthday = ("FREQ=YEARLY" in event.get("RRULE", "").upper()
                           or "BIRTHDAY" in event.get("CATEGORIES", "").upper())
            start = re.match(r"(\d{4})(\d\d)(\d\d)", event.get("DTSTART", ""))
            if is_birthday and start:
                birth_year = event.get("X-SIMPLE-CALENDAR-BIRTH-YEAR", "").strip()
                birthdays.append(Birthday(int(start[2]), int(start[3]), _unescape(event.get("SUMMARY", "")).strip(),
                                          int(birth_year) if birth_year.isdecimal() else None))
            else:
                skipped += 1
            event = None
        elif not depth:
            event[name] = value
    return birthdays, skipped

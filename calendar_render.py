"""Draws calendars to PDF. Everything is controlled by a CalendarSettings object."""
import os
import tempfile
from array import array
from calendar import Calendar
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from calendar_data import equinoxes_solstices_for_year, moon_phases_for_year
from calendar_fonts import draw_text, font_name, shorten, text_width, wrap_text

MONTH_NAMES = {
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "ro": ["Ianuarie", "Februarie", "Martie", "Aprilie", "Mai", "Iunie", "Iulie",
           "August", "Septembrie", "Octombrie", "Noiembrie", "Decembrie"],
}
DAY_NAMES = {
    "en": ["Mo", "Tue", "We", "Th", "Fr", "Sat", "Sun"],
    "ro": ["Lu", "Ma", "Mi", "Jo", "Vi", "Sâ", "Du"],
}
NOTES_TITLE = {"en": "Notes", "ro": "Notițe"}
PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

RED = (255, 0, 0)
GRAY = (128, 128, 128)
TODAY_COLOR = (0, 102, 204)

# Office cards are cut out at this size; each holds two months
CARD_WIDTH, CARD_HEIGHT = 10 * cm, 13 * cm


def _fill(c, color):
    c.setFillColorRGB(*(v / 255 for v in color))


def _stroke(c, color):
    c.setStrokeColorRGB(*(v / 255 for v in color))


def _fonts(settings):
    """Names of the chosen font and of its regular version, used for small text."""
    return (font_name(settings.font_family, settings.font_style),
            font_name(settings.font_family, "Normal"))


def _day_text_color(settings, weekday, is_holiday):
    if is_holiday or weekday == 6:
        return RED
    return GRAY if weekday == 5 else settings.normal_text_color


def _day_background(settings, weekday, is_holiday):
    if is_holiday:
        return settings.holiday_bg_color
    return settings.weekend_bg_color if weekday >= 5 else settings.bg_color


def draw_cutting_border(c, x, y, width, height):
    """Draws a dashed border for easier paper trimming."""
    c.setLineWidth(0.5)
    _stroke(c, GRAY)
    c.setDash(3, 3)
    c.rect(x, y, width, height)
    c.setDash()


def draw_moon(c, x, y, radius, phase, color):
    """Draws a moon phase; the filled part is the dark part of the moon."""
    _stroke(c, color)
    _fill(c, color)
    c.setLineWidth(1)
    c.circle(x, y, radius, stroke=1, fill=int(phase == "new"))
    if phase in ("first", "last"):
        # The first quarter is lit on the right, the last quarter on the left
        path = c.beginPath()
        path.moveTo(x, y - radius)
        path.arcTo(x - radius, y - radius, x + radius, y + radius, 90 if phase == "first" else 270, 180)
        path.close()
        c.drawPath(path, stroke=0, fill=1)


def draw_calendar(c, settings, year, month, x, y, row_pitch=0.7 * cm, today=None, title_style=None):
    """
    Draws a small calendar for one month.

    The title is 7 cm above (x, y). row_pitch is the distance between weeks:
    layouts that stack months closely need a smaller value so that a sixth week
    does not reach the next month. A today date, if given, is highlighted.
    title_style overrides the font style of the month name.
    """
    font, _ = _fonts(settings)
    size = settings.day_font_size
    scale = size / 11
    weeks = Calendar().monthdayscalendar(year, month)
    holidays = settings.holiday_names(year)[month] if settings.highlight_holidays else {}
    equinoxes = equinoxes_solstices_for_year(year).get(month, []) if settings.show_equinoxes else []
    moons = moon_phases_for_year(year)[month] if settings.show_moon_phases else {}
    birthdays = settings.birthdays_in(year, month)

    _fill(c, settings.bg_color)
    c.rect(x - 1.5 * cm, y - 0.5 * cm, 8 * cm, 7.5 * cm, fill=1, stroke=0)
    _fill(c, settings.normal_text_color)
    draw_text(c, x + 2.5 * cm, y + 7 * cm, MONTH_NAMES[settings.language][month - 1],
              font_name(settings.font_family, title_style or settings.font_style), settings.month_font_size, "center")
    for weekday, name in enumerate(DAY_NAMES[settings.language]):
        draw_text(c, x + (weekday - 0.1) * cm, y + 6 * cm + 10, name, font, size, "center")

    # Every day with its position, for the drawing passes below
    cells = [(day, weekday, x + (weekday - 0.1) * cm, y + 5.6 * cm - row * row_pitch)
             for row, week in enumerate(weeks) for weekday, day in enumerate(week) if day]

    cell_width = 0.95 * cm * scale
    cell_height = min(0.65 * cm * scale, row_pitch - 0.05 * cm)
    for day, weekday, day_x, day_y in cells:
        _fill(c, _day_background(settings, weekday, day in holidays))
        c.rect(day_x - cell_width / 2, day_y - cell_height / 2, cell_width, cell_height, fill=1, stroke=0)

    if settings.show_week_numbers:
        for row, week in enumerate(weeks):
            number = date(year, month, next(day for day in week if day)).isocalendar()[1]
            number_x, number_y = x - 1.6 * cm, y + 5.6 * cm - row * row_pitch
            _fill(c, settings.week_num_bg_color)
            c.rect(number_x - 0.15 * cm, number_y - 0.15 * cm, 0.6 * cm, 0.45 * cm, fill=1, stroke=0)
            _fill(c, settings.week_num_text_color)
            draw_text(c, number_x, number_y, str(number), font, size)

    for day, weekday, day_x, day_y in cells:
        if today == date(year, month, day):
            _fill(c, TODAY_COLOR)
            c.roundRect(day_x - 0.4 * cm * scale, day_y - 0.14 * cm * scale,
                        0.8 * cm * scale, 0.54 * cm * scale, 0.12 * cm, fill=1, stroke=0)
            _fill(c, (255, 255, 255))
        else:
            _fill(c, _day_text_color(settings, weekday, day in holidays))
        draw_text(c, day_x, day_y, str(day), font, size, "center")

    # Markers go on top of everything
    for day, weekday, day_x, day_y in cells:
        if day in equinoxes:
            _stroke(c, settings.equinox_circle_color)
            c.setLineWidth(1.5)
            c.circle(day_x, day_y + 0.15 * cm, 0.28 * cm * scale, stroke=1, fill=0)
        if day in moons:
            draw_moon(c, day_x + 0.48 * cm, day_y + 0.25 * cm, settings.moon_phase_size / 2.8,
                      moons[day], settings.moon_phase_color)
        if day in birthdays:
            half_width, half_height = 0.35 * cm * scale, 0.28 * cm * scale
            _stroke(c, settings.birthday_square_color)
            c.setLineWidth(1.5)
            c.rect(day_x - half_width, day_y + 0.1 * cm - half_height,
                   half_width * 2, half_height * 2, stroke=1, fill=0)


def _legend_lines(settings, year, months, font, size, width):
    """Named birthdays such as "20 Feb: Ana (30)", arranged in lines of the given width."""
    if not settings.show_birthday_legend:
        return []
    lines = []
    for month in months:
        for birthdays in settings.birthdays_in(year, month).values():
            for birthday in birthdays:
                if not birthday.name:
                    continue
                month_name = MONTH_NAMES[settings.language][month - 1][:3]
                entry = f"{birthday.day} {month_name}: {birthday.label(year, settings.show_ages)}"
                entry = shorten(entry, font, size, width)
                if lines and text_width(f"{lines[-1]}   {entry}", font, size) <= width:
                    lines[-1] += f"   {entry}"
                else:
                    lines.append(entry)
    return lines


def _draw_card(c, settings, year, month, x, y):
    """Draws two months and their birthday legend; (x, y) is the corner."""
    _fill(c, settings.bg_color)
    c.rect(x, y, CARD_WIDTH, CARD_HEIGHT, fill=1, stroke=0)
    draw_calendar(c, settings, year, month, x + 2 * cm, y - 0.7 * cm + 5.7 * cm)
    draw_calendar(c, settings, year, month + 1, x + 2 * cm, y - 0.7 * cm)
    _, small_font = _fonts(settings)
    size, width = 7, CARD_WIDTH - 0.8 * cm
    lines = _legend_lines(settings, year, (month, month + 1), small_font, size, width)
    if len(lines) > 3:
        lines = lines[:2] + [shorten(lines[2] + "   " + lines[3], small_font, size, width)]
    _fill(c, settings.normal_text_color)
    for index, line in enumerate(lines):
        draw_text(c, x + 0.4 * cm, y + 0.85 * cm - index * 0.32 * cm, line, small_font, size)


def create_office_pdf(filename, settings):
    """Creates 10 x 13 cm cards with two months each, on A4 pages."""
    c = canvas.Canvas(str(filename), pagesize=A4)
    width, height = A4
    left = (width - 20.5 * cm) / 2
    top = (height - 1 * cm) / 2 + 0.7 * cm
    # Positions on the page: top left, top right, bottom left, bottom right
    slots = [(left, top), (left + CARD_WIDTH, top),
             (left, top - CARD_HEIGHT), (left + CARD_WIDTH, top - CARD_HEIGHT)]
    months = list(range(1, 13, 2))
    if settings.office_layout == "eight":
        pages = [months[:4], months[4:]]
    else:
        pages = [months[:2], months[2:4], months[4:]]
        if settings.office_layout == "copies":
            pages = [page * 2 for page in pages]
    for page in pages:
        for month, (x, y) in zip(page, slots):
            _draw_card(c, settings, settings.year, month, x, y)
        # After all the cards, whose backgrounds would cover part of the lines
        for _, (x, y) in zip(page, slots):
            draw_cutting_border(c, x, y, CARD_WIDTH, CARD_HEIGHT)
        c.showPage()
    c.save()


def create_full_year_pdf(filename, settings):
    """Creates all the months of a year on a single A4 landscape sheet."""
    c = canvas.Canvas(str(filename), pagesize=landscape(A4))
    width, height = landscape(A4)
    font, small_font = _fonts(settings)
    _fill(c, settings.bg_color)
    c.rect(0, 0, width, height, fill=1, stroke=0)

    # The birthday legend goes at the bottom; the months shrink to make room for it
    size, line_height, bottom = 8, 0.4 * cm, 0.6 * cm
    lines = _legend_lines(settings, settings.year, range(1, 13), small_font, size, width - 2 * cm)
    max_lines = 10
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [shorten("   ".join(lines[max_lines - 1:]), small_font, size, width - 2 * cm)]
    c.saveState()
    if lines:
        scale = 1 - (bottom + len(lines) * line_height) / height
        c.translate(width * (1 - scale) / 2, height * (1 - scale))
        c.scale(scale, scale)
    _fill(c, settings.normal_text_color)
    draw_text(c, width / 2, height - 0.5 * cm, str(settings.year), font, 18, "center")
    for index in range(12):
        row, column = divmod(index, 3)
        draw_calendar(c, settings, settings.year, index + 1, (2 + column * 10) * cm + 13,
                      height - (8.5 + row * 5) * cm + 12, row_pitch=0.6 * cm)
    c.restoreState()

    _fill(c, settings.normal_text_color)
    for index, line in enumerate(lines):
        draw_text(c, 1 * cm, bottom + (len(lines) - 1 - index) * line_height, line, small_font, size)
    c.save()


def list_photos(folder):
    """Photos in a folder, sorted by name."""
    if not folder:
        return []
    path = Path(folder).expanduser()
    if not path.is_dir():
        raise ValueError(f"photo folder not found: {path}")
    photos = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in PHOTO_SUFFIXES)
    if not photos:
        raise ValueError(f"no photos found in {path}")
    return photos


def _draw_photo(c, path, x, y, width, height):
    """Draws a photo cropped to fill the given area."""
    try:
        with Image.open(path) as photo:
            photo = ImageOps.exif_transpose(photo).convert("RGB")
            target = (round(width / cm / 2.54 * 250), round(height / cm / 2.54 * 250))  # 250 dpi
            photo = ImageOps.fit(photo, target)
    except OSError as error:
        raise ValueError(f"cannot read photo {path.name}") from error
    c.drawImage(ImageReader(photo), x, y, width, height)


def create_monthly_pdf(filename, settings):
    """Creates one A4 page per month: photo (if any), large day cells and lines for notes."""
    c = canvas.Canvas(str(filename), pagesize=A4)
    width, height = A4
    photos = list_photos(settings.photo_dir)
    for month in range(1, 13):
        _fill(c, settings.bg_color)
        c.rect(0, 0, width, height, fill=1, stroke=0)
        photo = photos[(month - 1) % len(photos)] if photos else None
        _draw_month_page(c, settings, month, photo)
        c.showPage()
    c.save()


def _draw_month_page(c, settings, month, photo):
    page_width, page_height = A4
    margin = 1.5 * cm
    width = page_width - 2 * margin
    year = settings.year
    font, small_font = _fonts(settings)
    top = page_height - margin
    if photo:
        photo_height = 11 * cm
        _draw_photo(c, photo, margin, top - photo_height, width, photo_height)
        top -= photo_height + 0.4 * cm
    grid_height = 9 * cm if photo else 14 * cm

    _fill(c, settings.normal_text_color)
    draw_text(c, page_width / 2, top - 0.8 * cm, f"{MONTH_NAMES[settings.language][month - 1]} {year}",
              font, 24, "center")
    top -= 1.8 * cm

    weeks = Calendar().monthdayscalendar(year, month)
    holidays = settings.holiday_names(year)[month] if settings.highlight_holidays else {}
    equinoxes = equinoxes_solstices_for_year(year).get(month, []) if settings.show_equinoxes else []
    moons = moon_phases_for_year(year)[month] if settings.show_moon_phases else {}
    birthdays = settings.birthdays_in(year, month)
    week_column = 0.9 * cm if settings.show_week_numbers else 0
    cell_width = (width - week_column) / 7
    cell_height = grid_height / len(weeks)
    left = margin + week_column

    for weekday, name in enumerate(DAY_NAMES[settings.language]):
        _fill(c, settings.normal_text_color)
        draw_text(c, left + (weekday + 0.5) * cell_width, top, name, font, 12, "center")
    top -= 0.25 * cm

    for row, week in enumerate(weeks):
        cell_y = top - (row + 1) * cell_height
        if settings.show_week_numbers:
            number = date(year, month, next(day for day in week if day)).isocalendar()[1]
            _fill(c, settings.week_num_bg_color)
            c.rect(margin, cell_y, week_column, cell_height, fill=1, stroke=0)
            _fill(c, settings.week_num_text_color)
            draw_text(c, margin + 0.1 * cm, cell_y + cell_height - 0.55 * cm, str(number), small_font, 9)
        for weekday, day in enumerate(week):
            if not day:
                continue
            cell_x = left + weekday * cell_width
            _fill(c, _day_background(settings, weekday, day in holidays))
            _stroke(c, (200, 200, 200))
            c.setLineWidth(0.5)
            c.rect(cell_x, cell_y, cell_width, cell_height, fill=1, stroke=1)
            number_x, number_y = cell_x + 0.42 * cm, cell_y + cell_height - 0.6 * cm
            _fill(c, _day_text_color(settings, weekday, day in holidays))
            draw_text(c, number_x, number_y, str(day), font, 14, "center")
            if day in equinoxes:
                _stroke(c, settings.equinox_circle_color)
                c.setLineWidth(1.2)
                c.circle(number_x, number_y + 0.17 * cm, 0.35 * cm, stroke=1, fill=0)
            if day in moons:
                draw_moon(c, cell_x + cell_width - 0.4 * cm, number_y + 0.17 * cm,
                          settings.moon_phase_size / 2.8, moons[day], settings.moon_phase_color)
            if day in birthdays:
                _stroke(c, settings.birthday_square_color)
                c.setLineWidth(2)
                c.rect(cell_x + 1.5, cell_y + 1.5, cell_width - 3, cell_height - 3, stroke=1, fill=0)

            # Holiday and birthday names, as many lines as fit under the number
            size, line_height = 6.5, 0.26 * cm
            text_y = number_y - 0.38 * cm
            entries = [(name, RED) for name in holidays.get(day, [])]
            if settings.show_birthday_legend:
                entries += [(b.label(year, settings.show_ages), settings.normal_text_color)
                            for b in birthdays.get(day, []) if b.name]
            for text, color in entries:
                _fill(c, color)
                for line in wrap_text(text, small_font, size, cell_width - 0.3 * cm, 2):
                    if text_y >= cell_y + 0.1 * cm:
                        draw_text(c, cell_x + 0.15 * cm, text_y, line, small_font, size)
                        text_y -= line_height

    notes_y = top - grid_height - 0.8 * cm
    _fill(c, settings.normal_text_color)
    draw_text(c, margin, notes_y, NOTES_TITLE[settings.language], font, 11)
    _stroke(c, (200, 200, 200))
    c.setLineWidth(0.5)
    line_y = notes_y - 0.8 * cm
    while line_y >= 1.2 * cm:
        c.line(margin, line_y, page_width - margin, line_y)
        line_y -= 0.8 * cm


CREATORS = {"office": create_office_pdf, "full": create_full_year_pdf, "monthly": create_monthly_pdf}


def selected_formats(settings):
    return {"both": ["office", "full"], "all": list(CREATORS)}.get(settings.format, [settings.format])


def generate_pdfs(settings):
    """Writes the selected formats to the output folder and returns their paths."""
    folder = settings.output_folder()
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in selected_formats(settings):
        path = folder / f"calendar_{settings.year}_{name}.pdf"
        # Written next to the target first, so an error does not damage an existing calendar
        temporary = path.with_name(path.name + ".tmp")
        try:
            CREATORS[name](temporary, settings)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        paths.append(path)
    return paths


def find_poppler():
    """Folder of Poppler installed with WinGet on Windows, or None to search PATH."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return None
    packages = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    folders = sorted(packages.glob("oschwartz10612.Poppler*/poppler-*/Library/bin"))
    return str(folders[-1]) if folders else None


def pdf_page_image(path, dpi=150):
    """Renders the first page of a PDF as a PIL image."""
    from pdf2image import convert_from_path
    return convert_from_path(str(path), dpi=dpi, first_page=1, last_page=1, poppler_path=find_poppler())[0]


def texture_data(image):
    """Convert a PIL image to the 0-1 RGBA floats that Dear PyGui textures need."""
    lookup = [value / 255 for value in range(256)]
    return array("f", map(lookup.__getitem__, image.convert("RGBA").tobytes()))


@dataclass
class WidgetStyle:
    """Look of the month column shown on the desktop."""
    colors: dict
    month_font_size: int
    day_font_size: int
    moon_phase_size: int
    month_height: float
    row_pitch: float


def render_month_column(settings, style, today, num_months=6):
    """
    Renders consecutive months, starting with today's, as one tall PIL image.

    Uses the saved language, holidays and birthdays, with the colors and sizes of the widget.
    """
    settings = replace(settings, font_family="Helvetica", font_style="Normal",
                       month_font_size=style.month_font_size, day_font_size=style.day_font_size,
                       moon_phase_size=style.moon_phase_size, show_week_numbers=True,
                       highlight_holidays=True, show_equinoxes=True, show_moon_phases=True, **style.colors)
    # draw_calendar puts the title 7 cm above its origin, week numbers up to
    # 1.75 cm to the left of it, and the last moon symbol 6.5 cm to the right
    width = 8.7 * cm
    top_margin = 0.8 * cm
    height = top_margin + (num_months - 1) * style.month_height + 5.5 * cm
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "months.pdf")
        c = canvas.Canvas(path, pagesize=(width, height))
        _fill(c, settings.bg_color)
        c.rect(0, 0, width, height, fill=1, stroke=0)
        for index in range(num_months):
            years_ahead, month_index = divmod(today.month - 1 + index, 12)
            draw_calendar(c, settings, today.year + years_ahead, month_index + 1, 1.95 * cm,
                          height - top_margin - 7 * cm - index * style.month_height,
                          row_pitch=style.row_pitch, today=today, title_style="Bold")
        c.save()
        return pdf_page_image(path, dpi=200)

#!/usr/bin/env python3
"""Calendar Generator: the application window."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import dearpygui.dearpygui as dpg

from calendar_data import holidays_for_year
from calendar_fonts import font_families, ui_font_path
from calendar_ics import export_ics, import_birthdays
from calendar_render import CREATORS, generate_pdfs, pdf_page_image, selected_formats, texture_data
from calendar_settings import (FONT_STYLES, FORMATS, LANGUAGES, MAX_YEAR, MIN_YEAR, OFFICE_LAYOUTS, Birthday,
                               CalendarSettings, load_settings, parse_days, save_settings)

APP_DIR = Path(__file__).resolve().parent
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]

TITLE_COLOR = (100, 200, 255)
MONTH_COLOR = (150, 150, 255)
HINT_COLOR = (180, 180, 180)
OK_COLOR = (0, 255, 0)
WARNING_COLOR = (255, 200, 80)
ERROR_COLOR = (255, 100, 100)

SECTIONS = ["basic", "fonts", "colors", "features", "holidays", "birthdays"]

# Settings whose widget has the same tag as the setting and holds its value directly
PLAIN_FIELDS = ["year", "output_dir", "photo_dir", "font_family", "font_style", "month_font_size", "day_font_size",
                "show_week_numbers", "highlight_holidays", "show_equinoxes", "show_moon_phases", "moon_phase_size",
                "show_birthdays", "show_birthday_legend", "show_ages"]
COLOR_FIELDS = ["bg_color", "normal_text_color", "weekend_bg_color", "holiday_bg_color", "week_num_text_color",
                "week_num_bg_color", "equinox_circle_color", "moon_phase_color", "birthday_square_color"]
# Settings chosen from a list, with the label of each value
CHOICE_FIELDS = {"format": FORMATS, "office_layout": OFFICE_LAYOUTS, "language": LANGUAGES}

# Names of the holidays the user has unticked, kept when the year changes
disabled_holidays = set()
# Rows of the birthday table; the inputs of a row are tagged birthday_<row>_<field>
birthday_rows = []
last_pdf = None


def set_status(text, color=OK_COLOR):
    dpg.set_value("status_text", text)
    dpg.configure_item("status_text", color=color)


# --- Reading the settings from the widgets

def collect_settings():
    """Returns (settings, list of problems). Invalid entries are left out and reported."""
    values = {name: dpg.get_value(name) for name in PLAIN_FIELDS}
    for name, labels in CHOICE_FIELDS.items():
        values[name] = next(key for key, label in labels.items() if label == dpg.get_value(name))
    for name in COLOR_FIELDS:
        values[name] = tuple(min(255, max(0, round(v))) for v in dpg.get_value(name)[:3])

    problems = []
    custom_holidays = {}
    for month in range(1, 13):
        days, invalid = parse_days(dpg.get_value(f"custom_{month}"), month)
        if days:
            custom_holidays[month] = days
        if invalid:
            problems.append(f"custom holidays in {MONTH_NAMES[month - 1]}: {', '.join(invalid)}")

    birthdays = []
    for row in birthday_rows:
        day, month_name, name, birth_year = (dpg.get_value(f"birthday_{row}_{key}")
                                             for key in ("day", "month", "name", "year"))
        birth_year = birth_year.strip()
        try:
            year = int(birth_year) if birth_year else None
            if year is not None and not MIN_YEAR <= year <= MAX_YEAR:
                raise ValueError
            birthdays.append(Birthday(MONTH_NAMES.index(month_name) + 1, day, name.strip(), year))
        except ValueError:
            problems.append(f"birthday {day} {month_name} {name} {birth_year}".rstrip())

    settings = CalendarSettings(**values, disabled_holidays=sorted(disabled_holidays),
                                custom_holidays=custom_holidays, birthdays=birthdays)
    return settings, problems


# --- Actions

def generate_callback():
    global last_pdf
    try:
        settings, problems = collect_settings()
        save_settings(settings)
        paths = generate_pdfs(settings)
    except Exception as error:
        set_status(f"Error: {error}", ERROR_COLOR)
        return
    last_pdf = paths[0]
    dpg.show_item("open_pdf_button")
    message = f"Generated {', '.join(path.name for path in paths)} in {paths[0].parent}"
    if problems:
        set_status(f"{message}\nIgnored invalid entries - {'; '.join(problems)}", WARNING_COLOR)
    else:
        set_status(message)


def open_pdf_callback():
    try:
        if sys.platform == "win32":
            os.startfile(last_pdf)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(last_pdf)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        set_status(f"Could not open the PDF: {error}", ERROR_COLOR)


def preview_callback():
    """Shows the first page of each selected format."""
    try:
        settings, problems = collect_settings()
        images = {}
        with tempfile.TemporaryDirectory() as folder:
            for name in selected_formats(settings):
                path = Path(folder) / f"{name}.pdf"
                CREATORS[name](path, settings)
                images[name] = pdf_page_image(path, dpi=110)
    except ImportError:
        set_status("Preview needs pdf2image: pip install -r requirements.txt", ERROR_COLOR)
        return
    except Exception as error:
        set_status(f"Preview error: {error}", ERROR_COLOR)
        return
    for name in CREATORS:
        close_preview(None, None, name)
    for index, (name, image) in enumerate(images.items()):
        show_preview(name, image, 40 + index * 60)
    if problems:
        set_status(f"Ignored invalid entries - {'; '.join(problems)}", WARNING_COLOR)
    else:
        set_status("")


def show_preview(name, image, offset):
    scale = min(1, 850 / image.width, 510 / image.height)
    width, height = int(image.width * scale), int(image.height * scale)
    with dpg.texture_registry():
        texture = dpg.add_static_texture(image.width, image.height, texture_data(image))
    with dpg.window(label=f"Preview: {FORMATS[name]}", tag=f"preview_{name}", user_data=texture,
                    width=width + 35, height=height + 75, pos=[offset, offset],
                    on_close=lambda: close_preview(None, None, name)):
        dpg.add_image(texture, width=width, height=height)
        dpg.add_button(label="Close Preview", width=200, callback=close_preview, user_data=name)


def close_preview(sender, app_data, name):
    window = f"preview_{name}"
    if dpg.does_item_exist(window):
        texture = dpg.get_item_user_data(window)
        dpg.delete_item(window)
        dpg.delete_item(texture)


def export_ics_callback():
    try:
        settings, problems = collect_settings()
        folder = settings.output_folder()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"calendar_{settings.year}.ics"
        count = export_ics(path, settings)
    except Exception as error:
        set_status(f"Export error: {error}", ERROR_COLOR)
        return
    if problems:
        set_status(f"Wrote {count} events to {path}\nIgnored invalid entries - {'; '.join(problems)}", WARNING_COLOR)
    else:
        set_status(f"Wrote {count} events to {path}")


def import_ics_callback(sender, app_data):
    try:
        # selections holds the files that were clicked; file_path_name a typed one
        path = next(iter(app_data["selections"].values()), app_data["file_path_name"])
        imported, skipped = import_birthdays(path)
        existing = collect_settings()[0].birthdays
    except Exception as error:
        set_status(f"Import error: {error}", ERROR_COLOR)
        return
    new = [birthday for birthday in imported if birthday not in existing]
    for birthday in new:
        add_birthday_row(birthday)
    if new:
        dpg.set_value("show_birthdays", True)
    set_status(f"Added {len(new)} birthdays, skipped {len(imported) - len(new)} already present "
               f"and {skipped} other events")


def folder_chosen(sender, app_data, target):
    dpg.set_value(target, app_data["file_path_name"])


# --- Parts of the window that change

def toggle_holiday(sender, app_data, user_data):
    """Remembers whether the holidays on a day (user_data: names) are included."""
    if app_data:
        disabled_holidays.difference_update(user_data)
    else:
        disabled_holidays.update(user_data)


def refresh_holiday_checkboxes():
    """Rebuilds the holiday checkboxes for the selected year."""
    for month, days in holidays_for_year(dpg.get_value("year")).items():
        group = f"holidays_month_{month}"
        dpg.delete_item(group, children_only=True)
        for day, names in days.items():
            dpg.add_checkbox(label=f"{day} - {' / '.join(names)}", parent=group,
                             default_value=not disabled_holidays.issuperset(names),
                             callback=toggle_holiday, user_data=names)


def add_birthday_row(birthday):
    row = dpg.generate_uuid()
    prefix = f"birthday_{row}_"
    with dpg.table_row(parent="birthday_table", tag=row):
        dpg.add_input_int(tag=prefix + "day", default_value=birthday.day, width=-1, step=0,
                          min_value=1, max_value=31, min_clamped=True, max_clamped=True)
        dpg.add_combo(MONTH_NAMES, tag=prefix + "month", default_value=MONTH_NAMES[birthday.month - 1], width=-1)
        dpg.add_input_text(tag=prefix + "name", default_value=birthday.name, width=-1)
        dpg.add_input_text(tag=prefix + "year", default_value=str(birthday.year or ""), width=-1, decimal=True)
        dpg.add_button(label="Delete", width=-1, callback=delete_birthday_row, user_data=row)
    birthday_rows.append(row)


def delete_birthday_row(sender, app_data, row):
    birthday_rows.remove(row)
    dpg.delete_item(row)


def switch_section(sender, app_data, section):
    for name in SECTIONS:
        dpg.configure_item(f"{name}_section", show=name == section)


# --- Building the window

def section_title(text):
    dpg.add_spacer(height=10)
    dpg.add_text(text, color=TITLE_COLOR)
    dpg.add_separator()
    dpg.add_spacer(height=10)


def labeled(label, add_widget, *args, **kwargs):
    """Adds a widget with its label at the left, aligned with the others in the section."""
    with dpg.group(horizontal=True, xoffset=200):
        dpg.add_text(label)
        with dpg.group(horizontal=True):
            add_widget(*args, **kwargs)
    dpg.add_spacer(height=10)


def add_color(label, name, settings):
    labeled(label, dpg.add_color_edit, tag=name, default_value=(*getattr(settings, name), 255), width=200,
            no_alpha=True, input_mode=dpg.mvColorEdit_input_rgb)


def add_choice(label, name, settings):
    labels = CHOICE_FIELDS[name]
    labeled(label, dpg.add_combo, list(labels.values()), tag=name, default_value=labels[getattr(settings, name)],
            width=330)


def add_folder(label, name, settings, hint):
    def widgets():
        dpg.add_input_text(tag=name, default_value=getattr(settings, name), hint=hint, width=330)
        dpg.add_button(label="Browse", callback=lambda: dpg.show_item(f"{name}_dialog"))
    labeled(label, widgets)
    dpg.add_file_dialog(directory_selector=True, show=False, tag=f"{name}_dialog", callback=folder_chosen,
                        user_data=name, width=700, height=450, default_path=str(Path.home()))


def build_basic(settings):
    section_title("Basic Settings")
    labeled("Year:", dpg.add_input_int, tag="year", default_value=settings.year, width=130,
            min_value=MIN_YEAR, max_value=MAX_YEAR, min_clamped=True, max_clamped=True,
            callback=refresh_holiday_checkboxes)
    add_choice("Format:", "format", settings)
    add_choice("Office cards layout:", "office_layout", settings)
    add_choice("Calendar language:", "language", settings)
    add_folder("Save in folder:", "output_dir", settings, "application folder")
    add_folder("Photos folder:", "photo_dir", settings, "optional, for 1 month/page")
    dpg.add_text("Photos are used in name order, one for each month.", color=HINT_COLOR)
    dpg.add_spacer(height=15)
    dpg.add_button(label="Export holidays and birthdays (.ics)", width=330, height=30, callback=export_ics_callback)


def build_fonts(settings):
    section_title("Font Settings")
    families = font_families()
    family = settings.font_family if settings.font_family in families else "Helvetica"
    labeled("Font family:", dpg.add_combo, families, tag="font_family", default_value=family, width=200)
    labeled("Font style:", dpg.add_combo, FONT_STYLES, tag="font_style", default_value=settings.font_style, width=200)
    labeled("Month name size:", dpg.add_slider_int, tag="month_font_size", default_value=settings.month_font_size,
            min_value=8, max_value=20, width=300)
    labeled("Day numbers size:", dpg.add_slider_int, tag="day_font_size", default_value=settings.day_font_size,
            min_value=6, max_value=16, width=300)


def build_colors(settings):
    section_title("Color Settings")
    add_color("Background:", "bg_color", settings)
    add_color("Normal days text:", "normal_text_color", settings)
    add_color("Weekend background:", "weekend_bg_color", settings)
    add_color("Holiday background:", "holiday_bg_color", settings)
    add_color("Week number text:", "week_num_text_color", settings)
    add_color("Week number background:", "week_num_bg_color", settings)


def add_option(label, name, settings):
    dpg.add_checkbox(label=label, tag=name, default_value=getattr(settings, name))
    dpg.add_spacer(height=10)


def build_features(settings):
    section_title("Features")
    add_option("Show week numbers", "show_week_numbers", settings)
    add_option("Highlight holidays with color", "highlight_holidays", settings)
    add_option("Mark equinoxes & solstices", "show_equinoxes", settings)
    add_color("    Circle color:", "equinox_circle_color", settings)
    add_option("Show moon phases", "show_moon_phases", settings)
    add_color("    Symbol color:", "moon_phase_color", settings)
    labeled("    Symbol size:", dpg.add_slider_int, tag="moon_phase_size", default_value=settings.moon_phase_size,
            min_value=6, max_value=14, width=300)


def build_holidays(settings):
    section_title("Legal Holidays (check to include)")
    with dpg.group(horizontal=True):
        for first_month in (1, 5, 9):
            with dpg.child_window(width=240, height=500):
                for month in range(first_month, first_month + 4):
                    dpg.add_text(f"{MONTH_NAMES[month - 1]}:", color=MONTH_COLOR)
                    dpg.add_group(tag=f"holidays_month_{month}")
                    dpg.add_text("  Custom days (e.g., 10,15):", color=HINT_COLOR)
                    dpg.add_input_text(tag=f"custom_{month}", width=200,
                                       default_value=", ".join(map(str, settings.custom_holidays.get(month, []))))
                    dpg.add_spacer(height=5)


def build_birthdays(settings):
    section_title("Birthdays")
    add_option("Show birthdays", "show_birthdays", settings)
    add_option("Write names on the calendar", "show_birthday_legend", settings)
    add_option("Show the age reached, when the birth year is known", "show_ages", settings)
    add_color("Marker color:", "birthday_square_color", settings)
    with dpg.group(horizontal=True):
        dpg.add_button(label="Add birthday", width=150, callback=lambda: add_birthday_row(Birthday(1, 1)))
        dpg.add_button(label="Import from .ics", width=150, callback=lambda: dpg.show_item("import_dialog"))
    dpg.add_spacer(height=5)
    with dpg.table(tag="birthday_table", height=290, scrollY=True, freeze_rows=1, borders_innerH=True,
                   policy=dpg.mvTable_SizingStretchProp):
        for label, weight in (("Day", 1), ("Month", 2), ("Name", 5), ("Birth year", 1.5), ("", 1.2)):
            dpg.add_table_column(label=label, init_width_or_weight=weight)
    for birthday in sorted(settings.birthdays, key=lambda b: (b.month, b.day)):
        add_birthday_row(birthday)
    with dpg.file_dialog(tag="import_dialog", show=False, callback=import_ics_callback, width=700, height=450,
                         default_path=str(Path.home())):
        dpg.add_file_extension(".ics")


def load_ui_font():
    path = ui_font_path()
    if path:
        with dpg.font_registry():
            with dpg.font(path, 16) as font:
                dpg.add_font_range_hint(dpg.mvFontRangeHint_Default)
                dpg.add_font_range(0x0100, 0x024F)  # Letters such as ă, ș and ț
        dpg.bind_font(font)


def load_icons():
    """Returns {section: texture} for the icons that are available."""
    textures = {}
    for name in SECTIONS:
        image = dpg.load_image(str(APP_DIR / "icons" / f"{name}.png"))
        if image:
            width, height, _, data = image
            with dpg.texture_registry():
                textures[name] = dpg.add_static_texture(width, height, data)
    return textures


def build_window(settings):
    icons = load_icons()
    with dpg.window(tag="primary_window"):
        with dpg.group(horizontal=True):
            dpg.add_text("PDF Calendar Generator", color=TITLE_COLOR)
            dpg.add_spacer(width=150)
            dpg.add_button(label="Preview Calendar", callback=preview_callback, width=200, height=35)
            dpg.add_button(label="Generate Calendar", callback=generate_callback, width=200, height=35)
            dpg.add_button(label="Open PDF", tag="open_pdf_button", callback=open_pdf_callback, width=120, height=35,
                           show=False)
        dpg.add_separator()
        with dpg.child_window(height=50, border=False):
            dpg.add_text("", tag="status_text", wrap=960)

        with dpg.group(horizontal=True):
            with dpg.child_window(width=180, height=600):
                dpg.add_text("Settings", color=TITLE_COLOR)
                dpg.add_separator()
                dpg.add_spacer(height=10)
                for name in SECTIONS:
                    with dpg.group(horizontal=True):
                        if name in icons:
                            dpg.add_image(icons[name], width=32, height=32)
                        dpg.add_button(label=name.capitalize(), width=120, height=32,
                                       callback=switch_section, user_data=name)
                    dpg.add_spacer(height=5)
            with dpg.child_window(width=790, height=600):
                builders = (build_basic, build_fonts, build_colors, build_features, build_holidays, build_birthdays)
                for name, build in zip(SECTIONS, builders):
                    with dpg.group(tag=f"{name}_section", show=name == "basic"):
                        build(settings)


def main():
    settings, warning = load_settings()
    disabled_holidays.update(settings.disabled_holidays)
    dpg.create_context()
    dpg.create_viewport(title="Calendar Generator", width=1000, height=750)
    load_ui_font()
    build_window(settings)
    refresh_holiday_checkboxes()
    if warning:
        set_status(warning, WARNING_COLOR)
    dpg.setup_dearpygui()
    dpg.show_viewport()
    dpg.set_primary_window("primary_window", True)
    dpg.start_dearpygui()
    try:
        save_settings(collect_settings()[0])
    except OSError as error:
        print(f"Settings were not saved: {error}", file=sys.stderr)
    dpg.destroy_context()


if __name__ == "__main__":
    main()

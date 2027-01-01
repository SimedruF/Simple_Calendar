# Simple Calendar

A customizable calendar generator for creating PDF calendars with full control over fonts, colors, holidays, astronomical events, moon phases, and birthdays.

## Features

- **Three PDF formats**:
  - Office cards: 10 x 13 cm cards with two months each and cutting borders, on A4. Print 4 months on half a page, 8 months on a full page, or two copies of 4 months.
  - 12 months on one A4 landscape page
  - 1 month per A4 page, with an optional photo, large day cells and lines for notes
- **Any year from 1900 to 2100**: Romanian legal holidays (including Orthodox Easter and Pentecost), moon phases, equinoxes and solstices are computed, in Romanian local time
- **Birthdays with names**, written on the calendar with the age reached if the birth year is known
- **English or Romanian** calendars
- **iCalendar files**: export holidays and birthdays, import birthdays
- **Custom fonts, sizes and colors**
- **Transparent desktop calendar** that can be moved, marked and configured
- **Simple desktop window** with the next six months
- **Settings are remembered** between sessions

## Screenshots

### Transparent desktop calendar

| Default look, in Romanian | Two columns on a dark background, with moon phases and the current month second |
|---|---|
| ![Four months in one column over a picture](docs/images/overlay_default.jpg) | ![Four months in two columns on a dark, half-transparent background](docs/images/overlay_background.jpg) |

Three columns with dark text on a light background:

![Three months side by side on a light background](docs/images/overlay_light.jpg)

Settings:

![The three tabs of the settings window](docs/images/overlay_settings.png)

### PDF calendars

| 12 months per page | The same page with other colors and font, in Romanian |
|---|---|
| ![A year on one page](docs/images/pdf_full.png) | ![A year on one page with a cream background](docs/images/pdf_full_custom_colors.png) |

| 1 month per page, with photo and notes | Office cards, 8 months per page |
|---|---|
| ![January with a photo, large day cells and lines for notes](docs/images/pdf_monthly.png) | ![Four cards with two months each](docs/images/pdf_office.png) |

The pictures use made-up data. To create them again, run `python docs/make_screenshots.py`.

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate.bat
pip install -r requirements.txt
```

The preview and the simple desktop window also need Poppler: `sudo apt install poppler-utils` on Debian and Ubuntu, `brew install poppler` on macOS. On Windows, run `winget install oschwartz10612.Poppler`, which the application finds by itself, or download it and add its `bin` folder to `PATH`.

## Usage

### Application

Run `./run_calendar.sh`, or double-click `run_calendar.bat` on Windows.

Choose the year, format and options, then press **Preview Calendar** or **Generate Calendar**. The files are named `calendar_<year>_office.pdf`, `calendar_<year>_full.pdf` and `calendar_<year>_monthly.pdf`, and are saved in the application folder unless you choose another one.

Settings and birthdays are saved when you generate a calendar and when you close the window, in `~/.config/simple-calendar/settings.json` (`%APPDATA%\simple-calendar` on Windows). Set `SIMPLE_CALENDAR_CONFIG` to use another file.

When importing an `.ics` file, only events that repeat yearly or are in a birthday category are added.

### Command line

Uses the saved settings, except for the options you give:

```bash
python gen_calendar.py --year 2027 --format full --language ro
python gen_calendar.py --format office --layout eight --output-dir ~/Documents
python gen_calendar.py --export-ics calendar.ics
python gen_calendar.py --import-ics birthdays.ics
```

### Transparent desktop calendar

Run `./run_overlay_calendar.sh`, or double-click `run_overlay_calendar.bat` on Windows. The wallpaper shows through it.

- **Move it** by dragging. *Lock position* in the menu prevents moving it by mistake.
- **Mark a day** by clicking it: circle, square, filled, underline or dot, in any color, with a note, once or every year. Notes, holidays and birthdays show when the mouse is over a day.
- **See other months** with the mouse wheel.
- **Configure it** from the right-click menu: months, place of the current month in the list, columns, size, font, colors, opacity, language, position under or above windows, and starting at login (Linux).

Holidays and birthdays come from the application. The look and the marked days are saved in `overlay.json`, next to `settings.json`.

### Simple desktop window

Run `./run_desktop_calendar.sh` for a window with the next six months. It highlights today, updates by itself, and uses the language, holidays and birthdays saved by the application.

## Customization

To use the holidays of another country, edit `FIXED_HOLIDAYS` and `EASTER_HOLIDAYS` in `calendar_data.py`, and their translations in `ROMANIAN_HOLIDAY_NAMES`.

## Code

| File | Purpose |
|---|---|
| `calendar_data.py` | Holidays and astronomical events |
| `calendar_settings.py` | Settings, birthdays, saving and loading |
| `calendar_render.py` | Drawing the PDFs and the desktop image |
| `calendar_fonts.py` | Fonts and text |
| `calendar_ics.py` | iCalendar import and export |
| `calendar_gui.py`, `gen_calendar.py` | Application window and command line |
| `overlay_calendar.py`, `overlay_settings.py` | Transparent desktop calendar |
| `desktop_calendar.py` | Simple desktop window |

Run the tests with `python -m unittest discover tests`.

## Icons

The application includes custom-generated icons for each section:
- **Basic**: Gear icon for general settings
- **Fonts**: Letter 'A' icon
- **Colors**: Palette icon
- **Features**: Star icon
- **Holidays**: Calendar grid icon
- **Birthdays**: Gift box icon

To regenerate icons, run:
```bash
python create_icons.py
```

## Credits

Developed by SimedruF, with the help of AI tools.

## License

Open source - free to use and modify.
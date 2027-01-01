#!/usr/bin/env python3
"""
Creates the pictures shown in README.md, in docs/images.

Uses made-up birthdays and a generated wallpaper; your own settings are neither read nor changed.
"""
import os
import random
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "docs" / "images"
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication, QTabWidget

import overlay_calendar as overlay
from calendar_render import CREATORS, pdf_page_image
from calendar_settings import Birthday, CalendarSettings, save_settings
from overlay_settings import Mark, OverlaySettings

TODAY = date(2027, 1, 15)
BIRTHDAYS = [Birthday(1, 9, "Ana", 1990), Birthday(2, 20, "Ștefan", 1985), Birthday(4, 12, "Mihai"),
             Birthday(5, 24, "Ioana", 2015), Birthday(9, 3, "Elena", 1958), Birthday(12, 16, "Radu", 1979)]
MARKS = [Mark("2027-01-20", "fill", (0, 140, 90), "Holiday"), Mark("2027-01-21", "fill", (0, 140, 90), "Holiday"),
         Mark("2027-01-27", "circle", (255, 215, 0), "Dentist"), Mark("2027-02-10", "underline", (80, 200, 255), "Rent"),
         Mark("2027-02-17", "dot", (120, 255, 120), "Delivery"), Mark("2027-03-10", "square", (255, 160, 0), "Deadline")]
GREEN = ("#2f4a22", "#8fae5a", "#dfe8cf", "#5b3b2a", "#4d6b35", "#d9652f")
BLUE = ("#16324f", "#2f6690", "#9fc4dc", "#3a7ca5", "#f2c14e", "#0e1f33")


def wallpaper(width, height, colors, seed):
    """An out-of-focus picture, made of soft spots of color."""
    random.seed(seed)
    picture = QPixmap(width, height)
    picture.fill(QColor(colors[0]))
    painter = QPainter(picture)
    for _ in range(45):
        spot = QRadialGradient(random.randrange(width), random.randrange(height), random.randrange(80, 320))
        color = QColor(random.choice(colors))
        spot.setColorAt(0, color)
        color.setAlpha(0)
        spot.setColorAt(1, color)
        painter.fillRect(picture.rect(), spot)
    painter.end()
    return picture


def calendar_window(**settings):
    window = overlay.CalendarWindow(OverlaySettings(**settings))
    window.today = TODAY
    window.apply_settings()
    window.show()
    return window


def save_overlay_picture(name, colors, seed, margin=30, **settings):
    window = calendar_window(**settings)
    picture = wallpaper(window.width() + 2 * margin, window.height() + 2 * margin, colors, seed)
    painter = QPainter(picture)
    painter.drawPixmap(QPoint(margin, margin), window.grab())
    painter.end()
    picture.save(str(IMAGES / name), quality=90)


def save_settings_picture():
    window = calendar_window(language="en", marks=MARKS)
    dialog = overlay.SettingsDialog(window)
    dialog.show()
    tabs, pictures = dialog.findChild(QTabWidget), []
    for index in range(tabs.count()):
        tabs.setCurrentIndex(index)
        QApplication.processEvents()
        pictures.append(dialog.grab())
    gap = 12
    result = QPixmap(sum(p.width() for p in pictures) + gap * (len(pictures) - 1), pictures[0].height())
    result.fill(Qt.transparent)
    painter = QPainter(result)
    x = 0
    for picture in pictures:
        painter.drawPixmap(x, 0, picture)
        x += picture.width() + gap
    painter.end()
    result.save(str(IMAGES / "overlay_settings.png"))


def save_pdf_pictures(folder):
    photos = folder / "photos"
    photos.mkdir()
    wallpaper(1600, 980, GREEN, 8).save(str(photos / "1.jpg"))
    common = dict(year=2027, birthdays=BIRTHDAYS, show_birthdays=True, show_moon_phases=True, show_equinoxes=True)
    examples = {
        "full": ("full", CalendarSettings(**common)),
        "office": ("office", CalendarSettings(**common, language="ro", office_layout="eight")),
        "monthly": ("monthly", CalendarSettings(**common, language="ro", photo_dir=str(photos))),
        "full_custom_colors": ("full", CalendarSettings(
            **common, language="ro", font_family="Times-Roman", bg_color=(250, 245, 232),
            normal_text_color=(70, 50, 35), weekend_bg_color=(238, 226, 200), holiday_bg_color=(246, 205, 185),
            week_num_bg_color=(250, 245, 232), week_num_text_color=(165, 140, 110))),
    }
    for name, (format_name, settings) in examples.items():
        path = folder / f"{name}.pdf"
        CREATORS[format_name](path, settings)
        pdf_page_image(path, dpi=80).save(IMAGES / f"pdf_{name}.png", optimize=True)


def main():
    IMAGES.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        os.environ["SIMPLE_CALENDAR_CONFIG"] = str(folder / "settings.json")
        save_settings(CalendarSettings(birthdays=BIRTHDAYS))
        save_overlay_picture("overlay_default.jpg", GREEN, 4, language="ro", num_months=4, marks=MARKS)
        save_overlay_picture("overlay_background.jpg", BLUE, 11, language="en", num_months=4, columns=2, size=18,
                             first_month=-1, background_opacity=45, show_moon_phases=True, marks=MARKS)
        save_overlay_picture("overlay_light.jpg", GREEN, 21, language="ro", num_months=3, columns=3, size=17,
                             background_opacity=80, background_color=(255, 255, 255), shadow=False,
                             text_color=(40, 45, 50), weekend_color=(200, 90, 90), holiday_color=(215, 0, 0),
                             today_color=(0, 102, 204), birthday_color=(220, 80, 150), uppercase=False,
                             show_week_numbers=False, marks=MARKS)
        save_settings_picture()
        save_pdf_pictures(folder)
    del app


if __name__ == "__main__":
    main()

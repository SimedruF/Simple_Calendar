#!/usr/bin/env python3
"""
Transparent desktop calendar: move it by dragging, click a day to mark it,
right-click for the menu, turn the mouse wheel to see other months.
"""
import os
import signal
import sys
from calendar import Calendar
from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QLockFile, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFontComboBox, QFormLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QPushButton, QSlider, QSpinBox, QTabWidget, QToolTip, QVBoxLayout, QWidget)

from calendar_data import equinoxes_solstices_for_year, moon_phases_for_year
from calendar_render import MONTH_NAMES
from calendar_settings import LANGUAGES, MAX_YEAR, MIN_YEAR, load_settings, settings_path
from overlay_settings import LAYERS, RANGES, SHAPES, Mark, load_overlay, overlay_path, save_overlay

APP_DIR = Path(__file__).resolve().parent
AUTOSTART_FILE = (Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
                  / "autostart" / "simple-calendar-overlay.desktop")
# Geometric fonts first; Qt adds the foundry to a name that several fonts share
PREFERRED_FONTS = ("URW Gothic", "URW Gothic [urw]", "Century Gothic", "Futura", "Jost", "Montserrat", "Lato",
                   "Segoe UI")
DAY_LETTERS = {"en": "MTWTFSS", "ro": "LMMJVSD"}
MAX_MONTHS_AWAY = 1200  # Limit for the mouse wheel

TEXTS = {
    "en": {
        "mark": "Mark {}...", "edit": "Edit the mark on {}...", "unmark": "Remove the mark on {}",
        "today": "Back to the current month", "settings": "Settings...", "lock": "Lock position",
        "autostart": "Start at login", "quit": "Close the calendar", "title": "Desktop calendar settings",
        "view": "Calendar", "look": "Look", "marks": "Marked days", "num_months": "Months shown",
        "columns": "Columns", "position": "Current month is number", "language": "Language", "layer": "Position",
        "bottom": "On the desktop, under windows", "normal": "Like other windows", "top": "Always on top",
        "size": "Size", "font_family": "Font", "text_opacity": "Text opacity",
        "background_opacity": "Background opacity", "text_color": "Text", "weekend_color": "Weekends",
        "holiday_color": "Holidays", "today_color": "Today", "birthday_color": "Birthdays",
        "background_color": "Background", "uppercase": "Month names in capitals", "shadow": "Shadow under the text",
        "show_week_numbers": "Week numbers", "show_holidays": "Holidays", "show_birthdays": "Birthdays",
        "show_moon_phases": "Moon phases", "shape": "Shape", "color": "Color", "note": "Note",
        "yearly": "Repeat every year", "circle": "Circle", "square": "Square", "fill": "Filled",
        "underline": "Underline", "dot": "Dot", "edit_button": "Edit...", "delete_button": "Delete",
        "every_year": "every year", "new": "New moon", "first": "First quarter", "full": "Full moon",
        "last": "Last quarter", "equinox": "Equinox", "solstice": "Solstice", "birthday": "Birthday",
        "holiday": "Holiday", "ok": "OK", "cancel": "Cancel",
    },
    "ro": {
        "mark": "Marchează {}...", "edit": "Modifică marcajul din {}...", "unmark": "Șterge marcajul din {}",
        "today": "Înapoi la luna curentă", "settings": "Setări...", "lock": "Blochează poziția",
        "autostart": "Pornește la autentificare", "quit": "Închide calendarul", "title": "Setări calendar desktop",
        "view": "Calendar", "look": "Aspect", "marks": "Zile marcate", "num_months": "Luni afișate",
        "columns": "Coloane", "position": "Poziția lunii curente", "language": "Limba", "layer": "Poziție",
        "bottom": "Pe desktop, sub ferestre", "normal": "Ca o fereastră obișnuită", "top": "Mereu deasupra",
        "size": "Mărime", "font_family": "Font", "text_opacity": "Opacitate text",
        "background_opacity": "Opacitate fundal", "text_color": "Text", "weekend_color": "Weekend",
        "holiday_color": "Sărbători", "today_color": "Ziua curentă", "birthday_color": "Zile de naștere",
        "background_color": "Fundal", "uppercase": "Lunile cu majuscule", "shadow": "Umbră sub text",
        "show_week_numbers": "Numerele săptămânilor", "show_holidays": "Sărbători",
        "show_birthdays": "Zile de naștere", "show_moon_phases": "Fazele lunii", "shape": "Formă",
        "color": "Culoare", "note": "Notă", "yearly": "Repetă în fiecare an", "circle": "Cerc", "square": "Pătrat",
        "fill": "Plin", "underline": "Subliniat", "dot": "Punct", "edit_button": "Modifică...",
        "delete_button": "Șterge", "every_year": "în fiecare an", "new": "Lună nouă", "first": "Primul pătrar",
        "full": "Lună plină", "last": "Ultimul pătrar", "equinox": "Echinocțiu", "solstice": "Solstițiu",
        "birthday": "Zi de naștere", "holiday": "Zi liberă", "ok": "OK", "cancel": "Renunță",
    },
}


def default_font_family():
    available = set(QFontDatabase.families())
    return next((name for name in PREFERRED_FONTS if name in available), QApplication.font().family())


def add_months(year, month, count):
    years, index = divmod(month - 1 + count, 12)
    return year + years, index + 1


class CalendarWindow(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.scrolled = 0  # Months moved with the mouse wheel
        self.today = date.today()
        self.days = []  # [(QRectF, date)], for finding the day under the mouse
        self.press = None  # (mouse position, window position) while the button is down
        self.dragging = False
        self.dialog = None
        self.setWindowTitle("Simple Calendar")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.load_app_settings()
        self.apply_settings()
        self.place()

        timer = QTimer(self)
        timer.timeout.connect(self.check_changes)
        timer.start(15_000)

    # --- Settings and data

    def text(self, key):
        return TEXTS[self.settings.language][key]

    def app_settings_time(self):
        path = settings_path()
        return path.stat().st_mtime_ns if path.exists() else None

    def load_app_settings(self):
        """Holidays and birthdays come from the main application."""
        self.app_settings_read = self.app_settings_time()
        self.app_settings, warning = load_settings()
        if warning:
            print(warning, file=sys.stderr)

    def check_changes(self):
        """Follows the date and the birthdays and holidays edited in the main application."""
        if date.today() != self.today or self.app_settings_time() != self.app_settings_read:
            self.today = date.today()
            self.load_app_settings()
            self.apply_settings()

    def apply_settings(self):
        """Updates the window after any change of settings."""
        # Tool windows stay out of the taskbar
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint
        flags |= {"bottom": Qt.WindowStaysOnBottomHint, "top": Qt.WindowStaysOnTopHint}.get(
            self.settings.layer, Qt.Widget)
        if self.windowFlags() != flags:
            visible = self.isVisible()
            self.setWindowFlags(flags)
            if visible:
                self.show()

        self.app = replace(self.app_settings, language=self.settings.language, show_birthdays=True)
        size = self.settings.size
        self.column = size * 1.42
        self.row = size * 1.2
        self.left = size * (1.9 if self.settings.show_week_numbers else 0.5)
        self.month_width = self.left + 7 * self.column + size * 0.5
        self.month_height = size * 2.6 + 6 * self.row + size * 0.3
        columns = min(self.settings.columns, self.settings.num_months)
        rows = -(-self.settings.num_months // columns)
        self.setFixedSize(round(columns * self.month_width), round(rows * self.month_height))
        self.find_days()
        self.update()

    def place(self):
        """Restores the position, or uses the top right corner if it is not on any screen."""
        x, y = self.settings.x, self.settings.y
        if x is not None and y is not None:
            self.move(x, y)
            # Enough must be visible to drag it back
            if any((area := screen.availableGeometry().intersected(self.geometry())).width() >= 40
                   and area.height() >= 40 for screen in QApplication.screens()):
                return
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 20, area.top() + 10)

    def months(self):
        """[(year, month, x, y)] of the months shown."""
        columns = min(self.settings.columns, self.settings.num_months)
        result = []
        for index in range(self.settings.num_months):
            year, month = add_months(self.today.year, self.today.month,
                                     self.settings.first_month + self.scrolled + index)
            if MIN_YEAR <= year <= MAX_YEAR:
                row, column = divmod(index, columns)
                result.append((year, month, column * self.month_width, row * self.month_height))
        return result

    def find_days(self):
        self.days = []
        for year, month, x, y in self.months():
            for row, week in enumerate(Calendar().monthdayscalendar(year, month)):
                for weekday, day in enumerate(week):
                    if day:
                        rect = QRectF(x + self.left + weekday * self.column,
                                      y + self.settings.size * 2.6 + row * self.row, self.column, self.row)
                        self.days.append((rect, date(year, month, day)))

    def day_at(self, point):
        return next((day for rect, day in self.days if rect.contains(QPointF(point))), None)

    def describe(self, day):
        """Lines of the tooltip: everything known about a day."""
        lines = []
        holidays = self.app.holiday_names(day.year)[day.month]
        if day.day in holidays:
            lines += holidays[day.day] or [self.text("holiday")]
        for birthday in self.app.birthdays_in(day.year, day.month).get(day.day, []):
            label = birthday.label(day.year, self.app.show_ages)
            lines.append(f"{self.text('birthday')}: {label}" if label else self.text("birthday"))
        if day.day in equinoxes_solstices_for_year(day.year).get(day.month, []):
            lines.append(self.text("equinox" if day.month in (3, 9) else "solstice"))
        phase = moon_phases_for_year(day.year)[day.month].get(day.day)
        if phase:
            lines.append(self.text(phase))
        mark = self.settings.mark_on(day)
        if mark and mark.note:
            lines.append(mark.note)
        return lines

    def day_name(self, day):
        month = MONTH_NAMES[self.settings.language][day.month - 1]
        return f"{day.day} {month.lower() if self.settings.language == 'ro' else month} {day.year}"

    # --- Drawing

    def font(self, factor, weight=QFont.DemiBold):
        font = QFont(self.settings.font_family or default_font_family())
        font.setPixelSize(max(5, round(self.settings.size * factor)))
        font.setWeight(weight)
        return font

    def draw_text(self, painter, text, font, color, center_x, baseline):
        """Draws centered text with a soft shadow, to be readable on any picture."""
        path = QPainterPath()
        path.addText(QPointF(center_x - QFontMetricsF(font).horizontalAdvance(text) / 2, baseline), font, text)
        if self.settings.shadow:
            self.draw_shadow(painter, path)
        painter.fillPath(path, QColor(*color))

    def draw_shadow(self, painter, path):
        painter.save()
        offset = self.settings.size / 16
        painter.translate(offset, offset)
        for width, alpha in ((4, 35), (2.5, 55), (1, 110)):
            painter.strokePath(path, QPen(QColor(0, 0, 0, alpha), width * offset, Qt.SolidLine,
                                          Qt.RoundCap, Qt.RoundJoin))
        painter.restore()

    def draw_mark(self, painter, rect, shape, color, width=0.13):
        """Draws a marker around, under or behind a day."""
        size = self.settings.size
        center = rect.center()
        color = QColor(*color)
        path = QPainterPath()
        if shape == "circle":
            path.addEllipse(center, size * 0.66, size * 0.66)
        elif shape in ("square", "fill"):
            box = QRectF(0, 0, size * 1.22, size * 1.06)
            box.moveCenter(center)
            path.addRoundedRect(box, size * 0.18, size * 0.18)
        elif shape == "underline":
            path.moveTo(center.x() - size * 0.5, rect.bottom() - size * 0.06)
            path.lineTo(center.x() + size * 0.5, rect.bottom() - size * 0.06)
        else:
            path.addEllipse(QPointF(rect.right() - size * 0.12, rect.top() + size * 0.16), size * 0.15, size * 0.15)
        if shape in ("fill", "dot"):
            if shape == "fill":
                color.setAlpha(170)
            painter.fillPath(path, color)
        else:
            if self.settings.shadow:
                painter.strokePath(path, QPen(QColor(0, 0, 0, 90), size * (width + 0.1)))
            painter.strokePath(path, QPen(color, size * width, Qt.SolidLine, Qt.RoundCap))

    def draw_moon(self, painter, rect, phase):
        """Small moon at the top left of a day, with the lit part filled."""
        size = self.settings.size
        radius = size * 0.17
        center = QPointF(rect.left() + size * 0.1, rect.top() + size * 0.18)
        box = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        painter.setPen(QPen(QColor(*self.settings.text_color), size * 0.05))
        painter.setBrush(QColor(0, 0, 0, 150))
        painter.drawEllipse(box)
        painter.setBrush(QColor(*self.settings.text_color))
        if phase == "full":
            painter.drawEllipse(box)
        elif phase in ("first", "last"):
            # Angles are in sixteenths of a degree; the first quarter is lit on the right
            painter.drawPie(box, (270 if phase == "first" else 90) * 16, 180 * 16)
        painter.setBrush(Qt.NoBrush)

    def paintEvent(self, event):
        settings = self.settings
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # Never fully transparent: Windows passes clicks on such pixels to the window below
        alpha = max(1, round(settings.background_opacity * 2.55))
        background = QPainterPath()
        background.addRoundedRect(QRectF(self.rect()), settings.size * 0.6, settings.size * 0.6)
        painter.fillPath(background, QColor(*settings.background_color, alpha))
        painter.setOpacity(settings.text_opacity / 100)
        for year, month, x, y in self.months():
            self.draw_month(painter, year, month, x, y)

    def draw_month(self, painter, year, month, x, y):
        settings, size = self.settings, self.settings.size
        name = MONTH_NAMES[settings.language][month - 1]
        if settings.uppercase:
            name = name.upper()
        title_font, year_font = self.font(1.3, QFont.Normal), self.font(0.62)
        title_width = QFontMetricsF(title_font).horizontalAdvance(name)
        year_width = QFontMetricsF(year_font).horizontalAdvance(str(year))
        # The year is at the right edge; a long month name moves left to leave it room
        year_left = x + self.left + 7 * self.column - year_width
        center = min(x + self.left + 3.5 * self.column, year_left - size * 0.25 - title_width / 2)
        self.draw_text(painter, name, title_font, settings.text_color, center, y + size * 1.3)
        self.draw_text(painter, str(year), year_font, settings.text_color, year_left + year_width / 2, y + size * 0.8)
        for weekday, letter in enumerate(DAY_LETTERS[settings.language]):
            self.draw_text(painter, letter, self.font(0.55), settings.text_color,
                           x + self.left + (weekday + 0.5) * self.column, y + size * 2.25)

        holidays = self.app.holiday_names(year)[month] if settings.show_holidays else {}
        birthdays = self.app.birthdays_in(year, month) if settings.show_birthdays else {}
        moons = moon_phases_for_year(year)[month] if settings.show_moon_phases else {}
        number_font, week_font = self.font(1), self.font(0.62)
        # Centers the digits in their row
        drop = QFontMetricsF(number_font).capHeight() / 2
        for rect, day in self.days:
            if (day.year, day.month) != (year, month):
                continue
            if settings.show_week_numbers and (day.day == 1 or day.weekday() == 0):
                self.draw_text(painter, str(day.isocalendar()[1]), week_font, settings.text_color,
                               x + size, rect.center().y() + drop)
            mark = settings.mark_on(day)
            if mark and mark.shape == "fill":
                self.draw_mark(painter, rect, "fill", mark.color)
            color = settings.text_color
            if day.day in holidays:
                color = settings.holiday_color
            elif day.weekday() >= 5:
                color = settings.weekend_color
            self.draw_text(painter, str(day.day), number_font, color, rect.center().x(), rect.center().y() + drop)
            if day.day in birthdays:
                self.draw_mark(painter, rect, "square", settings.birthday_color, 0.09)
            if day == self.today:
                self.draw_mark(painter, rect, "circle", settings.today_color, 0.2)
            if mark and mark.shape != "fill":
                self.draw_mark(painter, rect, mark.shape, mark.color)
            if day.day in moons:
                self.draw_moon(painter, rect, moons[day.day])

    # --- Mouse

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press = (event.globalPosition().toPoint(), self.pos())
            self.dragging = False

    def mouseMoveEvent(self, event):
        if self.press and event.buttons() & Qt.LeftButton:
            moved = event.globalPosition().toPoint() - self.press[0]
            if not self.dragging and moved.manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
                if not self.settings.locked and QApplication.platformName() == "wayland":
                    self.windowHandle().startSystemMove()  # Windows cannot move themselves there
            if self.dragging and not self.settings.locked:
                self.move(self.press[1] + moved)
            return
        day = self.day_at(event.position())
        lines = self.describe(day) if day else []
        if lines:
            QToolTip.showText(event.globalPosition().toPoint(), "\n".join([self.day_name(day), *lines]), self)
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.press:
            return
        self.press = None
        if self.dragging:
            if not self.settings.locked:
                self.settings.x, self.settings.y = self.x(), self.y()
                self.save()
        elif day := self.day_at(event.position()):
            self.edit_mark(day)

    def wheelEvent(self, event):
        steps = event.angleDelta().y()
        if steps:
            self.scroll_to(self.scrolled + (-1 if steps > 0 else 1))

    def scroll_to(self, months):
        self.scrolled = max(-MAX_MONTHS_AWAY, min(MAX_MONTHS_AWAY, months))
        self.find_days()
        self.update()

    def contextMenuEvent(self, event):
        self.build_menu(self.day_at(event.pos())).exec(event.globalPos())

    def build_menu(self, day):
        menu = QMenu(self)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        if day:
            mark = self.settings.mark_on(day)
            menu.addAction(self.text("edit" if mark else "mark").format(self.day_name(day)),
                           lambda: self.edit_mark(day))
            if mark:
                menu.addAction(self.text("unmark").format(self.day_name(day)), lambda: self.remove_mark(mark))
            menu.addSeparator()
        if self.scrolled:
            menu.addAction(self.text("today"), lambda: self.scroll_to(0))
        if self.settings.num_months > 1:
            positions = menu.addMenu(self.text("position"))
            for position in range(1, self.settings.num_months + 1):
                action = positions.addAction(str(position), lambda position=position: self.set_position(position))
                action.setCheckable(True)
                action.setChecked(position == self.current_position())
        menu.addAction(self.text("settings"), self.open_settings)
        self.add_toggle(menu, "lock", self.settings.locked, self.set_locked)
        if sys.platform.startswith("linux"):
            self.add_toggle(menu, "autostart", AUTOSTART_FILE.exists(), set_autostart)
        menu.addSeparator()
        menu.addAction(self.text("quit"), QApplication.quit)
        return menu

    def add_toggle(self, menu, key, checked, callback):
        action = QAction(self.text(key), menu, checkable=True, checked=checked)
        action.toggled.connect(callback)
        menu.addAction(action)

    # --- Changes made by the user

    def save(self):
        try:
            save_overlay(self.settings)
        except OSError as error:
            print(f"Settings were not saved: {error}", file=sys.stderr)

    def current_position(self):
        """Place of the current month in the list, starting from 1."""
        return 1 - self.settings.first_month

    def set_position(self, position):
        self.settings.first_month = 1 - position
        self.scrolled = 0  # Otherwise the month would not be where it was asked for
        self.apply_settings()
        self.save()

    def set_locked(self, locked):
        self.settings.locked = locked
        self.save()

    def edit_mark(self, day):
        current = self.settings.mark_on(day)
        dialog = MarkDialog(self, day, current)
        if dialog.exec() == QDialog.Accepted:
            self.replace_mark(current, dialog.mark())

    def replace_mark(self, current, mark):
        if current in self.settings.marks:
            self.settings.marks.remove(current)
        self.settings.marks.append(mark)
        self.settings.marks.sort(key=lambda m: m.day)
        self.save()
        self.update()

    def remove_mark(self, mark):
        self.settings.marks.remove(mark)
        self.save()
        self.update()

    def open_settings(self):
        if self.dialog:
            self.dialog.raise_()
            self.dialog.activateWindow()
            return
        self.dialog = SettingsDialog(self)
        self.dialog.finished.connect(self.settings_closed)
        self.dialog.show()

    def settings_closed(self):
        self.dialog.deleteLater()
        self.dialog = None


class ColorButton(QPushButton):
    def __init__(self, color, changed=None):
        super().__init__()
        self.changed = changed
        self.clicked.connect(self.choose)
        self.set_color(color)

    def set_color(self, color):
        self.color = tuple(color)
        self.setStyleSheet("background-color: rgb({}, {}, {}); border: 1px solid gray; border-radius: 3px; min-height: 22px;".format(*self.color))

    def choose(self):
        color = QColorDialog.getColor(QColor(*self.color), self)
        if color.isValid():
            self.set_color(color.getRgb()[:3])
            if self.changed:
                self.changed(self.color)


def dialog_buttons(window, dialog):
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText(window.text("ok"))
    buttons.button(QDialogButtonBox.Cancel).setText(window.text("cancel"))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


class MarkDialog(QDialog):
    def __init__(self, window, day, mark):
        super().__init__(None)  # Without a parent, so it is not kept under other windows
        self.day = day
        mark = mark or Mark(day.isoformat())
        self.setWindowTitle(window.day_name(day))
        self.shape = QComboBox()
        for shape in SHAPES:
            self.shape.addItem(window.text(shape), shape)
        self.shape.setCurrentIndex(SHAPES.index(mark.shape))
        self.color = ColorButton(mark.color)
        self.note = QLineEdit(mark.note)
        self.note.setMinimumWidth(260)
        self.yearly = QCheckBox(window.text("yearly"))
        self.yearly.setChecked(mark.yearly)
        form = QFormLayout(self)
        form.addRow(window.text("shape"), self.shape)
        form.addRow(window.text("color"), self.color)
        form.addRow(window.text("note"), self.note)
        form.addRow(self.yearly)
        form.addRow(dialog_buttons(window, self))
        self.note.setFocus()

    def mark(self):
        return Mark(self.day.isoformat(), self.shape.currentData(), self.color.color,
                    self.note.text().strip(), self.yearly.isChecked())


class SettingsDialog(QDialog):
    """Changes show at once on the calendar; Cancel brings the old look back."""

    def __init__(self, window):
        super().__init__(None)
        self.window_ = window
        self.before = deepcopy(window.settings)
        self.setWindowTitle(window.text("title"))
        tabs = QTabWidget()
        tabs.addTab(self.view_tab(), window.text("view"))
        tabs.addTab(self.look_tab(), window.text("look"))
        tabs.addTab(self.marks_tab(), window.text("marks"))
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(dialog_buttons(window, self))

    def change(self, name, value):
        setattr(self.window_.settings, name, value)
        if name == "num_months":
            self.position.setMaximum(value)  # Also moves the current month back into the list
        elif name == "first_month":
            self.window_.scrolled = 0
        self.window_.apply_settings()

    def add_number(self, form, name, slider=False):
        widget = QSlider(Qt.Horizontal) if slider else QSpinBox()
        widget.setRange(*RANGES[name])
        widget.setValue(getattr(self.window_.settings, name))
        widget.valueChanged.connect(lambda value: self.change(name, value))
        form.addRow(self.window_.text(name), widget)

    def add_choice(self, form, name, labels):
        widget = QComboBox()
        for value, label in labels.items():
            widget.addItem(label, value)
        widget.setCurrentIndex(list(labels).index(getattr(self.window_.settings, name)))
        widget.currentIndexChanged.connect(lambda: self.change(name, widget.currentData()))
        form.addRow(self.window_.text(name), widget)

    def add_check(self, form, name):
        widget = QCheckBox(self.window_.text(name))
        widget.setChecked(getattr(self.window_.settings, name))
        widget.toggled.connect(lambda checked: self.change(name, checked))
        form.addRow(widget)

    def view_tab(self):
        tab = QWidget()
        form = QFormLayout(tab)
        for name in ("num_months", "columns"):
            self.add_number(form, name)
        self.position = QSpinBox()
        self.position.setRange(1, self.window_.settings.num_months)
        self.position.setValue(self.window_.current_position())
        self.position.valueChanged.connect(lambda value: self.change("first_month", 1 - value))
        form.addRow(self.window_.text("position"), self.position)
        self.add_choice(form, "language", LANGUAGES)
        self.add_choice(form, "layer", {layer: self.window_.text(layer) for layer in LAYERS})
        for name in ("show_week_numbers", "show_holidays", "show_birthdays", "show_moon_phases"):
            self.add_check(form, name)
        return tab

    def look_tab(self):
        tab = QWidget()
        form = QFormLayout(tab)
        self.add_number(form, "size", slider=True)
        font = QFontComboBox()
        font.setCurrentFont(QFont(self.window_.settings.font_family or default_font_family()))
        font.currentFontChanged.connect(lambda chosen: self.change("font_family", chosen.family()))
        form.addRow(self.window_.text("font_family"), font)
        self.add_number(form, "text_opacity", slider=True)
        self.add_number(form, "background_opacity", slider=True)
        for name in ("text_color", "weekend_color", "holiday_color", "today_color", "birthday_color",
                     "background_color"):
            button = ColorButton(getattr(self.window_.settings, name),
                                 lambda color, name=name: self.change(name, color))
            form.addRow(self.window_.text(name), button)
        self.add_check(form, "uppercase")
        self.add_check(form, "shadow")
        return tab

    def marks_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.edit_selected)
        layout.addWidget(self.list)
        buttons = QHBoxLayout()
        for key, callback in (("edit_button", self.edit_selected), ("delete_button", self.delete_selected)):
            button = QPushButton(self.window_.text(key))
            button.clicked.connect(callback)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.fill_list()
        return tab

    def fill_list(self):
        self.list.clear()
        for mark in self.window_.settings.marks:
            parts = [self.window_.day_name(date.fromisoformat(mark.day))]
            if mark.yearly:
                parts.append(f"({self.window_.text('every_year')})")
            parts.append(f"- {mark.note or self.window_.text(mark.shape)}")
            item = QListWidgetItem(" ".join(parts))
            item.setData(Qt.UserRole, self.window_.settings.marks.index(mark))
            self.list.addItem(item)

    def selected_mark(self):
        item = self.list.currentItem()
        return self.window_.settings.marks[item.data(Qt.UserRole)] if item else None

    def edit_selected(self, *_):
        mark = self.selected_mark()
        if mark:
            dialog = MarkDialog(self.window_, date.fromisoformat(mark.day), mark)
            if dialog.exec() == QDialog.Accepted:
                self.window_.replace_mark(mark, dialog.mark())
                self.fill_list()

    def delete_selected(self):
        mark = self.selected_mark()
        if mark:
            self.window_.remove_mark(mark)
            self.fill_list()

    def accept(self):
        self.window_.save()
        super().accept()

    def reject(self):
        # Marks and the position are saved when they change, so they are not undone here
        current = self.window_.settings
        self.window_.settings = replace(self.before, marks=current.marks, x=current.x, y=current.y,
                                        locked=current.locked)
        self.window_.apply_settings()
        self.window_.save()
        super().reject()


def set_autostart(enabled):
    if not enabled:
        AUTOSTART_FILE.unlink(missing_ok=True)
        return
    # In a desktop entry, these characters have a special meaning inside quotes
    script = str(APP_DIR / "run_overlay_calendar.sh")
    for char in '\\"`$':
        script = script.replace(char, "\\" + char)
    script = script.replace("\\", "\\\\").replace("%", "%%")
    AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
    AUTOSTART_FILE.write_text(f'[Desktop Entry]\nType=Application\nName=Simple Calendar\nExec="{script}"\n',
                              encoding="utf-8")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Simple Calendar")
    app.setQuitOnLastWindowClosed(False)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    path = overlay_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path.with_suffix(".lock")))
    lock.setStaleLockTime(0)  # Only a running process holds it
    if not lock.tryLock(100):
        print("The desktop calendar is already running.", file=sys.stderr)
        return 1
    settings, warning = load_overlay()
    if warning:
        print(warning, file=sys.stderr)
    window = CalendarWindow(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

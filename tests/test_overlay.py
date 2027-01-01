import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import overlay_calendar as overlay
from calendar_settings import Birthday, CalendarSettings, save_settings
from overlay_settings import Mark, OverlaySettings, load_overlay, overlay_path, save_overlay

app = QApplication.instance() or QApplication([])


class OverlayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        environment = patch.dict(os.environ, SIMPLE_CALENDAR_CONFIG=str(Path(folder.name) / "settings.json"))
        environment.start()
        self.addCleanup(environment.stop)
        save_settings(CalendarSettings(language="ro", birthdays=[Birthday(2, 20, "Ana", 1990)]))

    def window(self, **settings):
        window = overlay.CalendarWindow(OverlaySettings(**settings))
        window.today = date(2027, 1, 1)
        window.apply_settings()
        window.show()
        self.addCleanup(window.deleteLater)
        return window

    def position(self, window, day):
        return next(rect.center().toPoint() for rect, other in window.days if other == day)

    def test_settings_round_trip(self):
        settings = OverlaySettings(x=-5, y=7, marks=[Mark("2027-03-08", "fill", (1, 2, 3), "Notă", True)])
        save_overlay(settings)
        self.assertEqual(load_overlay(), (settings, None))
        self.assertEqual(settings.language, "ro")  # Taken from the main application

    def test_unreadable_settings_are_kept(self):
        for content in ("{", '{"size": 9999}', '{"marks": [{"day": "x"}]}', '{"layer": "x"}'):
            overlay_path().write_text(content)
            self.assertEqual(load_overlay()[0], OverlaySettings())
            self.assertEqual(overlay_path().with_name("overlay.json.bak").read_text(), content)

    def test_exact_mark_wins_over_yearly(self):
        yearly, exact = Mark("2020-05-01", yearly=True), Mark("2027-05-01", "dot")
        settings = OverlaySettings(marks=[yearly, exact])
        self.assertIs(settings.mark_on(date(2027, 5, 1)), exact)
        self.assertIs(settings.mark_on(date(2028, 5, 1)), yearly)
        self.assertIsNone(settings.mark_on(date(2027, 5, 2)))

    def test_months_shown(self):
        window = self.window(num_months=3, first_month=-1)
        self.assertEqual([m[:2] for m in window.months()], [(2026, 12), (2027, 1), (2027, 2)])
        window.scroll_to(12)
        self.assertEqual(window.months()[0][:2], (2027, 12))

    def test_position_of_the_current_month(self):
        window = self.window(num_months=4)
        window.scroll_to(5)
        menu = window.build_menu(None)
        positions = next(a.menu() for a in menu.actions() if a.menu())
        self.assertEqual([a.isChecked() for a in positions.actions()], [True, False, False, False])
        positions.actions()[2].trigger()
        self.assertEqual(window.months()[2][:2], (2027, 1))
        self.assertEqual(load_overlay()[0].first_month, -2)

        dialog = overlay.SettingsDialog(window)
        self.assertEqual(dialog.position.value(), 3)
        dialog.change("num_months", 2)  # The third place no longer exists
        self.assertEqual(window.months()[1][:2], (2027, 1))
        dialog.reject()
        self.assertEqual(window.months()[2][:2], (2027, 1))

    def test_drag_moves_and_saves(self):
        window = self.window()
        start = window.pos()
        QTest.mousePress(window, Qt.LeftButton, pos=QPoint(20, 20))
        QTest.mouseMove(window, QPoint(20, 60))
        QTest.mouseMove(window, QPoint(20, 60))
        QTest.mouseRelease(window, Qt.LeftButton, pos=QPoint(20, 20))
        self.assertNotEqual(window.pos(), start)
        self.assertEqual((load_overlay()[0].x, load_overlay()[0].y), (window.x(), window.y()))

    def test_locked_calendar_does_not_move(self):
        window = self.window(locked=True)
        start = window.pos()
        QTest.mousePress(window, Qt.LeftButton, pos=QPoint(20, 20))
        QTest.mouseMove(window, QPoint(20, 90))
        QTest.mouseRelease(window, Qt.LeftButton, pos=QPoint(20, 90))
        self.assertEqual(window.pos(), start)

    def test_click_marks_the_day_under_the_mouse(self):
        window = self.window()
        day = date(2027, 3, 8)
        with patch.object(overlay.MarkDialog, "exec", return_value=QDialog.Accepted):
            QTest.mouseClick(window, Qt.LeftButton, pos=self.position(window, day))
            QTest.mouseClick(window, Qt.LeftButton, pos=self.position(window, day))
        self.assertEqual([mark.day for mark in load_overlay()[0].marks], ["2027-03-08"])

    def test_tooltip_describes_the_day(self):
        window = self.window()
        self.assertEqual(window.describe(date(2027, 2, 20)), ["Zi de naștere: Ana (37)"])
        self.assertEqual(window.describe(date(2027, 5, 2)), ["Paștele"])

    def test_settings_dialog_cancel_restores_look_but_keeps_marks(self):
        window = self.window()
        dialog = overlay.SettingsDialog(window)
        dialog.change("size", 30)
        window.replace_mark(None, Mark("2027-01-05"))
        dialog.reject()
        self.assertEqual((window.settings.size, len(window.settings.marks)), (16, 1))

    def test_position_outside_the_screens_is_not_used(self):
        window = self.window(x=90000, y=90000)
        self.assertTrue(QApplication.primaryScreen().geometry().contains(window.pos()))

    def test_texts_exist_in_every_language(self):
        self.assertEqual(overlay.TEXTS["en"].keys(), overlay.TEXTS["ro"].keys())

    def test_everything_can_be_drawn(self):
        marks = [Mark(f"2027-01-{10 + i}", shape) for i, shape in enumerate(overlay.SHAPES)]
        window = self.window(marks=marks, show_moon_phases=True, background_opacity=40, columns=3)
        self.assertFalse(window.grab().isNull())


if __name__ == "__main__":
    unittest.main()

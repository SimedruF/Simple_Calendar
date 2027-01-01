import os
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import calendar_render as render
import gen_calendar
from calendar_data import equinoxes_solstices_for_year, holidays_for_year, moon_phases_for_year, orthodox_easter
from calendar_ics import export_ics, import_birthdays
from calendar_settings import FORMATS, OFFICE_LAYOUTS, Birthday, CalendarSettings, load_settings, parse_days, save_settings

SAMPLE = CalendarSettings(
    year=2027, language="ro", show_birthdays=True, show_moon_phases=True, show_equinoxes=True,
    disabled_holidays=["Epiphany"], custom_holidays={5: [14], 2: [29]},
    birthdays=[Birthday(2, 20, "Ștefan, Țuțu; \\ test", 1990), Birthday(2, 29, "Ana"), Birthday(12, 5)])


class TempDirTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        environment = patch.dict(os.environ, SIMPLE_CALENDAR_CONFIG=str(self.folder / "settings.json"))
        environment.start()
        self.addCleanup(environment.stop)


class DataTest(unittest.TestCase):
    def test_orthodox_easter(self):
        for expected in (date(2024, 5, 5), date(2025, 4, 20), date(2026, 4, 12), date(2027, 5, 2), date(2028, 4, 16)):
            self.assertEqual(orthodox_easter(expected.year), expected)

    def test_holidays_on_the_same_day_are_kept_together(self):
        self.assertEqual(holidays_for_year(2026)[6][1], ["Children's Day", "Pentecost Monday"])

    def test_moon_phases(self):
        self.assertEqual(moon_phases_for_year(2026)[1], {3: "full", 10: "last", 18: "new", 26: "first"})
        self.assertEqual(moon_phases_for_year(2027)[1], {7: "new", 15: "first", 22: "full", 29: "last"})

    def test_equinoxes_and_solstices(self):
        self.assertEqual(equinoxes_solstices_for_year(2027), {3: [20], 6: [21], 9: [23], 12: [22]})


class SettingsTest(TempDirTest):
    def test_parse_days_keeps_valid_entries(self):
        self.assertEqual(parse_days("5, abc, 31, 5,,29", 2), ([5, 29], ["abc", "31"]))

    def test_round_trip(self):
        sample = replace(SAMPLE, year=2099)
        save_settings(sample)
        self.assertEqual(load_settings(), (sample, None))

    def test_past_year_is_replaced(self):
        save_settings(replace(SAMPLE, year=2020))
        self.assertEqual(load_settings()[0].year, date.today().year)

    def test_unreadable_file_is_kept(self):
        path = self.folder / "settings.json"
        for content in ("{broken", "[]", '{"bg_color": [1, 2]}', '{"birthdays": [{"month": 2, "day": 30}]}',
                        '{"format": "x"}', '{"month_font_size": "a"}'):
            path.write_text(content)
            settings, warning = load_settings()
            self.assertEqual(settings, CalendarSettings())
            self.assertIn("settings.json.bak", warning)
            self.assertEqual((self.folder / "settings.json.bak").read_text(), content)

    def test_leap_day_birthday(self):
        self.assertEqual(Birthday(2, 29).day_in(2027), 28)
        self.assertEqual(Birthday(2, 29).day_in(2028), 29)

    def test_holidays_use_choices_and_language(self):
        names = SAMPLE.holiday_names(2027)
        self.assertNotIn(6, names[1])
        self.assertEqual(names[5][2], ["Paștele"])
        self.assertIn(14, names[5])
        self.assertNotIn(29, names[2])  # Not a leap year


class IcsTest(TempDirTest):
    def test_round_trip(self):
        path = self.folder / "c.ics"
        export_ics(path, SAMPLE)
        self.assertTrue(all(len(line) <= 75 for line in path.read_bytes().split(b"\r\n")))
        birthdays, skipped = import_birthdays(path)
        self.assertEqual(birthdays[:2], SAMPLE.birthdays[:2])
        self.assertEqual(skipped, sum(map(len, SAMPLE.holiday_names(2027).values())))

    def test_event_alarm_does_not_replace_event_fields(self):
        path = self.folder / "c.ics"
        path.write_text("BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Ion\nDTSTART;VALUE=DATE:20200310\nRRULE:FREQ=YEARLY\n"
                        "BEGIN:VALARM\nSUMMARY:Alarm\nEND:VALARM\nEND:VEVENT\nEND:VCALENDAR\n")
        self.assertEqual(import_birthdays(path), ([Birthday(3, 10, "Ion")], 0))

    def test_other_files_are_rejected(self):
        path = self.folder / "c.ics"
        path.write_text("hello")
        self.assertRaises(ValueError, import_birthdays, path)


class RenderTest(TempDirTest):
    def test_all_formats_and_layouts(self):
        for layout in OFFICE_LAYOUTS:
            settings = replace(SAMPLE, format="all", office_layout=layout, output_dir=str(self.folder / "out"))
            paths = render.generate_pdfs(settings)
            self.assertEqual([p.name for p in paths],
                             ["calendar_2027_office.pdf", "calendar_2027_full.pdf", "calendar_2027_monthly.pdf"])
            self.assertEqual(sorted((self.folder / "out").iterdir()), sorted(paths))

    def test_photo_folder_errors(self):
        self.assertRaises(ValueError, render.list_photos, self.folder / "missing")
        self.assertRaises(ValueError, render.list_photos, self.folder)

    def test_month_column_continues_into_next_year(self):
        style = render.WidgetStyle({}, 11, 9, 7, 150, 18)
        with patch.object(render, "draw_calendar") as draw, patch.object(render, "pdf_page_image"):
            render.render_month_column(SAMPLE, style, date(2026, 11, 5), 4)
        self.assertEqual([call.args[2:4] for call in draw.call_args_list], [(2026, 11), (2026, 12), (2027, 1), (2027, 2)])

    def test_poppler_installed_with_winget_is_found(self):
        with patch.dict(os.environ, LOCALAPPDATA=str(self.folder)):
            self.assertIsNone(render.find_poppler())
            folder = (self.folder / "Microsoft/WinGet/Packages/oschwartz10612.Poppler_x"
                      / "poppler-25.07.0/Library/bin")
            folder.mkdir(parents=True)
            self.assertEqual(render.find_poppler(), str(folder))

    def test_page_image(self):
        render.create_full_year_pdf(self.folder / "c.pdf", SAMPLE)
        image = render.pdf_page_image(self.folder / "c.pdf", dpi=50)
        self.assertGreater(image.width, image.height)

    def test_command_line(self):
        self.assertEqual(gen_calendar.main(["--year", "2030", "--format", "full", "--output-dir", str(self.folder)]), 0)
        self.assertTrue((self.folder / "calendar_2030_full.pdf").exists())
        self.assertEqual(set(FORMATS), {"office", "full", "monthly", "both", "all"})


if __name__ == "__main__":
    unittest.main()

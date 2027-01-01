#!/usr/bin/env python3
"""Generate calendars from the command line, using the settings saved by the application."""
import argparse
import sys

from calendar_ics import export_ics, import_birthdays
from calendar_render import generate_pdfs
from calendar_settings import FORMATS, LANGUAGES, MAX_YEAR, MIN_YEAR, OFFICE_LAYOUTS, load_settings, save_settings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, help="calendar year (default: the saved one)")
    parser.add_argument("--format", choices=FORMATS)
    parser.add_argument("--layout", choices=OFFICE_LAYOUTS, dest="office_layout", help="layout of the office cards")
    parser.add_argument("--language", choices=LANGUAGES)
    parser.add_argument("--output-dir", help="folder for the PDF files")
    parser.add_argument("--photo-dir", help="folder with photos for the monthly format")
    parser.add_argument("--export-ics", metavar="FILE", help="write holidays and birthdays to FILE instead of PDFs")
    parser.add_argument("--import-ics", metavar="FILE", help="add the birthdays in FILE to the saved settings")
    args = parser.parse_args(argv)
    if args.year is not None and not MIN_YEAR <= args.year <= MAX_YEAR:
        parser.error(f"--year must be between {MIN_YEAR} and {MAX_YEAR}")

    settings, warning = load_settings()
    if warning:
        print(warning, file=sys.stderr)
    try:
        if args.import_ics:
            birthdays, skipped = import_birthdays(args.import_ics)
            new = [b for b in birthdays if b not in settings.birthdays]
            settings.birthdays += new
            if new:
                settings.show_birthdays = True
                save_settings(settings)
            print(f"Added {len(new)} birthdays, skipped {skipped} other events")
            return 0
        for name in ("year", "format", "office_layout", "language", "output_dir", "photo_dir"):
            if getattr(args, name) is not None:
                setattr(settings, name, getattr(args, name))
        if args.export_ics:
            print(f"Wrote {export_ics(args.export_ics, settings)} events to {args.export_ics}")
        else:
            for path in generate_pdfs(settings):
                print(path)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

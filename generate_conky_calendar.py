#!/usr/bin/env python3
"""Generate the calendar image shown by the Conky desktop widget."""
import argparse
import os
from datetime import date
from pathlib import Path

from PIL import Image, ImageChops
from reportlab.lib.units import cm

from calendar_render import WidgetStyle, render_month_column
from calendar_settings import load_settings

STYLE = WidgetStyle(
    colors={
        "bg_color": (255, 255, 255),  # Made transparent below
        "normal_text_color": (26, 26, 26),
        "weekend_bg_color": (235, 235, 235),
        "holiday_bg_color": (255, 224, 224),
        "week_num_text_color": (128, 128, 128),
        "week_num_bg_color": (245, 245, 245),
        "equinox_circle_color": (217, 64, 64),
        "moon_phase_color": (64, 64, 153),
        "birthday_square_color": (255, 140, 170),
    },
    month_font_size=11, day_font_size=9, moon_phase_size=7,
    month_height=5.2 * cm, row_pitch=0.62 * cm,
)


def generate_conky_calendar(output_path, today=None, num_months=6):
    settings, _ = load_settings()
    image = render_month_column(settings, STYLE, today or date.today(), num_months).convert("RGB")
    # Transparent wherever all three channels are close to white
    red, green, blue = image.split()
    darkest = ImageChops.darker(ImageChops.darker(red, green), blue)
    image.putalpha(darkest.point(lambda v: 0 if v > 248 else 255))
    # Replaced in one step, so that Conky never reads a half-written file
    output_path = Path(output_path)
    temporary = output_path.with_name(output_path.name + ".tmp")
    image.save(temporary, "PNG")
    os.replace(temporary, output_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=Path(__file__).resolve().parent / "conky_calendar.png")
    generate_conky_calendar(parser.parse_args().output)

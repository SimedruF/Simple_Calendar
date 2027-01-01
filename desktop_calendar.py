#!/usr/bin/env python3
"""Desktop Calendar Widget: a window with the next six months, updated every day."""
import time
from datetime import date

import dearpygui.dearpygui as dpg
from reportlab.lib.units import cm

from calendar_fonts import ui_font_path
from calendar_render import WidgetStyle, render_month_column, texture_data
from calendar_settings import load_settings

CHECK_INTERVAL = 30  # Seconds between checks for a new day

STYLE = WidgetStyle(
    colors={
        "bg_color": (250, 250, 250),
        "normal_text_color": (0, 0, 0),
        "weekend_bg_color": (237, 237, 237),
        "holiday_bg_color": (255, 217, 217),
        "week_num_text_color": (128, 128, 128),
        "week_num_bg_color": (250, 250, 250),
        "equinox_circle_color": (204, 51, 51),
        "moon_phase_color": (51, 51, 128),
        "birthday_square_color": (255, 140, 170),
    },
    month_font_size=12, day_font_size=10, moon_phase_size=8,
    month_height=5.5 * cm, row_pitch=0.7 * cm,
)


class CalendarWidget:
    def __init__(self):
        self.texture = None
        self.shown_day = None
        self.refresh_requested = False

    def update_image(self):
        """Draws the calendar for today, with the settings currently saved."""
        today = date.today()
        settings, warning = load_settings()
        if warning:
            print(warning)
        image = render_month_column(settings, STYLE, today)
        old_texture = self.texture
        with dpg.texture_registry():
            self.texture = dpg.add_static_texture(image.width, image.height, texture_data(image))
        if old_texture is not None:
            dpg.configure_item("calendar_image", texture_tag=self.texture, width=image.width, height=image.height)
            dpg.delete_item(old_texture)
        self.shown_day = today
        return image.size

    def request_refresh(self):
        # Drawing happens in the main loop, never at the same time as the daily update
        self.refresh_requested = True

    def run(self):
        dpg.create_context()
        font_path = ui_font_path()
        if font_path:
            with dpg.font_registry():
                dpg.bind_font(dpg.add_font(font_path, 16))

        width, height = self.update_image()
        window_width = width + 35  # Padding plus the vertical scrollbar
        window_height = height + 70
        dpg.create_viewport(title="Desktop Calendar", width=window_width, height=window_height,
                            clear_color=(248, 248, 248, 255))
        with dpg.window(tag="calendar_window"):
            with dpg.group(horizontal=True):
                dpg.add_checkbox(label="On Top", callback=lambda s, a: dpg.set_viewport_always_top(a))
                dpg.add_spacer(width=5)
                dpg.add_button(label="Refresh", width=70, callback=self.request_refresh)
                dpg.add_spacer(width=5)
                dpg.add_button(label="Close", width=60, callback=dpg.stop_dearpygui)
            dpg.add_separator()
            dpg.add_image(self.texture, width=width, height=height, tag="calendar_image")

        dpg.setup_dearpygui()
        dpg.show_viewport()
        dpg.set_primary_window("calendar_window", True)
        next_check = time.monotonic() + CHECK_INTERVAL
        while dpg.is_dearpygui_running():
            if time.monotonic() >= next_check:
                next_check = time.monotonic() + CHECK_INTERVAL
                if date.today() != self.shown_day:
                    self.refresh_requested = True
            if self.refresh_requested:
                self.refresh_requested = False
                self.update_image()
            dpg.render_dearpygui_frame()
        dpg.destroy_context()


if __name__ == "__main__":
    CalendarWidget().run()

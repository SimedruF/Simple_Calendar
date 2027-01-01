#!/bin/bash
# Starts the transparent desktop calendar
cd "$( dirname "${BASH_SOURCE[0]}" )" || exit 1
exec .venv/bin/python overlay_calendar.py

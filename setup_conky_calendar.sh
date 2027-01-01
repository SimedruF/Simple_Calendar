#!/bin/bash
# Installs and starts the Conky desktop calendar
set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/conky"
CONFIG="$CONFIG_DIR/conky_calendar.conf"
IMAGE="$CONFIG_DIR/conky_calendar.png"
UPDATE_SCRIPT="$CONFIG_DIR/update_calendar.sh"

if ! command -v conky &> /dev/null; then
    echo "Conky is not installed. Install it with: sudo apt install conky-all"
    exit 1
fi

mkdir -p "$CONFIG_DIR"
echo "Generating the calendar image..."
# Conky runs this script every 15 minutes to keep the image up to date. It is a
# separate file because Conky cuts off commands longer than about 250 characters.
{
    echo '#!/bin/bash'
    printf 'exec nice %q %q --output %q\n' \
        "$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/generate_conky_calendar.py" "$IMAGE"
} > "$UPDATE_SCRIPT"
bash "$UPDATE_SCRIPT"

# Must not start with a quote: Conky would remove the first and the last one
COMMAND="bash \"$UPDATE_SCRIPT\""
CONFIG_TEXT="$(cat "$SCRIPT_DIR/conky_calendar.conf")"
CONFIG_TEXT="${CONFIG_TEXT//@COMMAND@/"$COMMAND"}"
printf '%s\n' "${CONFIG_TEXT//@IMAGE@/"$IMAGE"}" > "$CONFIG"

# Replace a calendar that is already running; other Conky windows are left alone
pkill -f "^conky -c $CONFIG" || true
conky -c "$CONFIG" > /dev/null 2>&1 &

echo "The calendar is on your desktop and updates by itself."
echo ""
echo "To stop it:  pkill -f 'conky -c $CONFIG'"
echo "To start it at login, add this to your startup applications:"
echo "conky -c $CONFIG"

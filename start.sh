#!/usr/bin/env bash
# Start the Twilio Inactive Numbers app and expose it via ngrok

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Starting Flask app on port 5001..."
python3 "$SCRIPT_DIR/app.py" &
FLASK_PID=$!
echo "Flask PID: $FLASK_PID"

# Give Flask a moment to boot
sleep 1

echo "Starting ngrok tunnel → your-domain.ngrok.io..."
echo "Press Ctrl+C to stop both processes."

# Trap Ctrl+C to cleanly kill Flask
trap "echo 'Stopping...'; kill $FLASK_PID 2>/dev/null; exit 0" INT TERM

ngrok start twilio-usage-api

# If ngrok exits, also kill Flask
kill $FLASK_PID 2>/dev/null

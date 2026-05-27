#!/bin/bash
# Setup script for Instagram → Notion sync
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_NAME="com.instagram-notion-sync"
PLIST_SRC="$SCRIPT_DIR/$PLIST_NAME.plist.example"
PLIST_DST="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"

echo "=== Instagram → Notion Sync Setup ==="

# 1. Install Python dependencies
echo "Installing Python dependencies..."
pip3 install -r "$SCRIPT_DIR/requirements.txt"

# 2. Check .env exists
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    echo ""
    echo "ERROR: .env file not found!"
    echo "Copy .env.example to .env and fill in your credentials:"
    echo "  cp $SCRIPT_DIR/.env.example $SCRIPT_DIR/.env"
    exit 1
fi

# 3. Install launchd plist
echo "Installing launchd plist..."
cp "$PLIST_SRC" "$PLIST_DST"

# Unload if already loaded, then load
launchctl unload "$PLIST_DST" 2>/dev/null || true
launchctl load "$PLIST_DST"

echo ""
echo "Setup complete! The sync will run at 8am and 8pm daily."
echo "To run manually: python3 $SCRIPT_DIR/sync.py"
echo "To check logs:   tail -f $SCRIPT_DIR/logs/sync.log"
echo "To uninstall:    launchctl unload $PLIST_DST && rm $PLIST_DST"

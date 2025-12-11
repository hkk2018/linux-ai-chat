#!/bin/bash
#
# Install script for AI Chat (Linux context menu AI assistant)
#

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$HOME/.config/ai-context-menu"
CONFIG_FILE="$CONFIG_DIR/config"
BIN_DIR="$HOME/.local/bin"

echo "=== AI Chat Installer ==="
echo

# Create directories
mkdir -p "$CONFIG_DIR"
mkdir -p "$BIN_DIR"

# Copy main script to bin
cp "$SCRIPT_DIR/ai-chat.py" "$BIN_DIR/ai-chat"
chmod +x "$BIN_DIR/ai-chat"
echo "✓ Installed ai-chat to $BIN_DIR/ai-chat"

# Install Python dependencies
echo "Installing Python dependencies..."
pip install --user tiktoken markdown >/dev/null 2>&1
echo "✓ Installed tiktoken, markdown"

# Create config if not exists
if [[ ! -f "$CONFIG_FILE" ]]; then
    cat > "$CONFIG_FILE" << 'EOF'
# AI Context Menu Configuration
#
# Get your Groq API key from: https://console.groq.com/keys
#
GROQ_API_KEY="your-api-key-here"
EOF
    echo "✓ Created config file at $CONFIG_FILE"
    echo
    echo "⚠️  IMPORTANT: Please edit $CONFIG_FILE"
    echo "   and add your Groq API key!"
else
    echo "✓ Config file already exists at $CONFIG_FILE"
fi

# Check if ~/.local/bin is in PATH
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    echo
    echo "⚠️  $HOME/.local/bin is not in your PATH"
    echo "   Add this to your ~/.bashrc:"
    echo "   export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo
echo "=== Setting up GNOME Keyboard Shortcut ==="
echo

# Set up GNOME custom shortcut
SHORTCUT_PATH="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
EXISTING=$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings)

# Check if already installed
if echo "$EXISTING" | grep -q "ai-chat"; then
    echo "✓ Shortcut already configured"
else
    # Find next available slot
    SLOT="custom0"
    for i in {0..20}; do
        if ! echo "$EXISTING" | grep -q "custom$i"; then
            SLOT="custom$i"
            break
        fi
    done

    CUSTOM_PATH="$SHORTCUT_PATH/$SLOT/"

    # Add to list - handle empty list and existing list
    if [[ "$EXISTING" == "@as []" ]]; then
        NEW_LIST="['$CUSTOM_PATH']"
    else
        # Remove trailing ] and add new entry
        NEW_LIST="${EXISTING%]}, '$CUSTOM_PATH']"
    fi

    gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$NEW_LIST"

    # Configure the shortcut
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$CUSTOM_PATH name "AI Chat"
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$CUSTOM_PATH command "$BIN_DIR/ai-chat"
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$CUSTOM_PATH binding "<Ctrl><Shift>a"

    echo "✓ Keyboard shortcut set: Ctrl+Shift+A"
fi

echo
echo "=== Setting up Daemon Service ==="
echo

# Install systemd user service
SYSTEMD_USER_DIR="$HOME/.config/systemd/user"
mkdir -p "$SYSTEMD_USER_DIR"
cp "$SCRIPT_DIR/ai-chat.service" "$SYSTEMD_USER_DIR/"

# Reload and enable service
systemctl --user daemon-reload
systemctl --user enable ai-chat.service
systemctl --user restart ai-chat.service

echo "✓ Daemon service installed and started"
echo "  (Window will open instantly on Ctrl+Shift+A)"

echo
echo "=== Installation Complete ==="
echo
echo "Usage:"
echo "  1. Select any text (highlight it)"
echo "  2. Press Ctrl+Shift+A"
echo "  3. Chat with AI in the popup window"
echo
echo "Features:"
echo "  - ChatGPT-like interface with chat history"
echo "  - Follow-up questions supported"
echo "  - Shows remaining API quota"
echo "  - Instant startup (daemon preloads window)"
echo
echo "To change the shortcut:"
echo "  Settings → Keyboard → Keyboard Shortcuts → Custom Shortcuts"
echo
echo "Daemon commands:"
echo "  systemctl --user status ai-chat    # Check status"
echo "  systemctl --user restart ai-chat   # Restart daemon"
echo "  systemctl --user stop ai-chat      # Stop daemon"
echo

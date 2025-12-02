# Linux AI Chat

A lightweight AI assistant for Linux desktop. Select any text, press a hotkey, and get instant AI explanations.

## Features

- **ChatGPT-style Interface** - Clean Python + GTK chat window
- **Chat History** - Left sidebar with saved conversations
- **Follow-up Questions** - Multi-turn conversations with context
- **Model Display** - Shows which model is responding (e.g., Llama 3.3)
- **API Usage Display** - Status bar shows remaining API quota
- **Keyboard Shortcut** - Select text and press `Ctrl+Shift+A`

## Screenshots

*Coming soon*

## Requirements

- Linux with GNOME desktop environment
- Python 3 + GTK 3
- Required packages: `xclip`, `curl`

```bash
# Ubuntu/Debian
sudo apt install python3-gi gir1.2-gtk-3.0 xclip curl

# Fedora
sudo dnf install python3-gobject gtk3 xclip curl

# Arch
sudo pacman -S python-gobject gtk3 xclip curl
```

## Installation

```bash
# Clone the repository
git clone https://github.com/anthropics/linux-ai-chat.git
cd linux-ai-chat

# Run install script
./install.sh

# Configure API key
nano ~/.config/ai-context-menu/config
```

## Configuration

Edit `~/.config/ai-context-menu/config`:

```bash
GROQ_API_KEY="your-api-key-here"
```

Get a free Groq API key at: https://console.groq.com/keys

## Usage

1. **Select any text** (highlight with mouse)
2. **Press `Ctrl + Shift + A`**
3. **View AI explanation** in popup window
4. **Ask follow-up questions** in the input box

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+Shift+A` | Open AI Chat with selected text |
| `Enter` | Send message |
| `Esc` | Close window |

### Buttons

| Button | Action |
|--------|--------|
| + New Chat | Start a new conversation |
| Send | Send your question |
| Copy | Copy last AI response to clipboard |

## File Structure

```
linux-ai-chat/
├── ai-chat.py       # Main application (Python + GTK)
├── install.sh       # Installation script
├── LICENSE          # MIT License
└── README.md        # This file
```

## Data Storage

| Item | Location |
|------|----------|
| Config | `~/.config/ai-context-menu/config` |
| Chat History | `~/.config/ai-context-menu/history/` |
| Executable | `~/.local/bin/ai-chat` |

## API Limits (Groq Free Tier)

| Resource | Limit |
|----------|-------|
| Requests/min | 30 |
| Tokens/min | 14,400 |
| Requests/day | 14,400 |

## Customization

### Change Keyboard Shortcut

```
Settings → Keyboard → Keyboard Shortcuts → Custom Shortcuts
```

Find "AI Chat" and modify the binding.

### Change Model

Edit `~/.local/bin/ai-chat` and modify:

```python
self.model = "llama-3.3-70b-versatile"
self.model_display = "Llama 3.3"
```

Available Groq models:
- `llama-3.3-70b-versatile` - Most capable
- `llama-3.1-8b-instant` - Faster responses
- `mixtral-8x7b-32768` - Longer context

## Troubleshooting

### Window doesn't appear
```bash
# Test manually
~/.local/bin/ai-chat
```

### Shortcut not working
```bash
# Check shortcut configuration
gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings
```

### API errors
```bash
# Verify API key
cat ~/.config/ai-context-menu/config
```

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Acknowledgments

- [Groq](https://groq.com/) for providing fast, free LLM API
- GTK team for the excellent GUI toolkit

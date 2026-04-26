#!/usr/bin/env python3
"""
AI Chat - ChatGPT-like interface for Groq API
With chat history sidebar
"""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('WebKit2', '4.0')
from gi.repository import Gtk, Gdk, GLib, Pango, WebKit2
import subprocess
import json
import threading
import os
import time
import socket
import sys
from datetime import datetime
import tiktoken
import markdown

SOCKET_PATH = os.path.expanduser("~/.cache/ai-chat.sock")

CONFIG_FILE = os.path.expanduser("~/.config/ai-context-menu/config")
HISTORY_DIR = os.path.expanduser("~/.config/ai-context-menu/history")

# Available models on Groq (free tier)
MODELS = [
    ("openai/gpt-oss-120b", "GPT-OSS 120B"),
    ("moonshotai/kimi-k2-instruct", "Kimi K2"),
    ("qwen/qwen3-32b", "Qwen3 32B"),
    ("meta-llama/llama-4-scout-17b-16e-instruct", "Llama 4 Scout"),
    ("llama-3.3-70b-versatile", "Llama 3.3 70B"),
    ("llama-3.1-8b-instant", "Llama 3.1 8B"),
]

class AIChatWindow(Gtk.Window):
    def __init__(self, initial_text=""):
        super().__init__(title="AI Chat")
        self.set_default_size(950, 600)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_urgency_hint(True)

        # Ensure history directory exists
        os.makedirs(HISTORY_DIR, exist_ok=True)

        # Load API key (prompt user if missing)
        self.api_key = self.load_api_key()
        if not self.api_key:
            if not self.prompt_api_key(initial=True):
                GLib.idle_add(self.close)
                sys.exit(0)

        # Model name (default to first in list)
        self.model = MODELS[0][0]
        self.model_display = MODELS[0][1]

        # Token management
        self.token_limit = 16000
        self.encoder = tiktoken.get_encoding("cl100k_base")

        # Current chat
        self.current_chat_id = None
        self.chat_title = ""
        self.messages = []

        self.initial_text = initial_text
        self.setup_css()
        self.setup_ui()
        self.load_history_list()

        # If there's initial text, start new chat
        if initial_text.strip():
            self.start_new_chat(initial_text)

    def load_api_key(self):
        try:
            with open(CONFIG_FILE, 'r') as f:
                for line in f:
                    if line.startswith('GROQ_API_KEY='):
                        key = line.split('=', 1)[1].strip().strip('"\'')
                        if key and key != "your-api-key-here":
                            return key
        except:
            pass
        return None

    def save_api_key(self, key):
        """Replace GROQ_API_KEY line, preserving the rest of the config."""
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        try:
            with open(CONFIG_FILE, 'r') as f:
                lines = f.readlines()
        except FileNotFoundError:
            lines = [
                "# AI Context Menu Configuration\n",
                "#\n",
                "# Get your Groq API key from: https://console.groq.com/keys\n",
                "#\n",
            ]
        replaced = False
        for i, line in enumerate(lines):
            if line.startswith('GROQ_API_KEY='):
                lines[i] = f'GROQ_API_KEY="{key}"\n'
                replaced = True
                break
        if not replaced:
            if lines and not lines[-1].endswith('\n'):
                lines[-1] += '\n'
            lines.append(f'GROQ_API_KEY="{key}"\n')
        with open(CONFIG_FILE, 'w') as f:
            f.writelines(lines)
        os.chmod(CONFIG_FILE, 0o600)
        self.api_key = key

    def prompt_api_key(self, initial=False):
        """Show a dialog to enter/update the Groq API key. Returns True if saved."""
        dialog = Gtk.Dialog(
            title="Set Groq API Key" if initial else "Settings",
            transient_for=self if self.get_realized() else None,
            flags=0,
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Save", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_default_size(460, -1)

        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_margin_start(16)
        box.set_margin_end(16)
        box.set_margin_top(12)
        box.set_margin_bottom(12)

        label = Gtk.Label()
        label.set_markup(
            'Enter your Groq API key.\n'
            'Get one at: <a href="https://console.groq.com/keys">https://console.groq.com/keys</a>'
        )
        label.set_xalign(0)
        label.set_line_wrap(True)
        box.pack_start(label, False, False, 0)

        entry = Gtk.Entry()
        entry.set_placeholder_text("gsk_...")
        entry.set_visibility(False)
        entry.set_activates_default(True)
        if self.api_key:
            entry.set_text(self.api_key)
        box.pack_start(entry, False, False, 0)

        show_check = Gtk.CheckButton(label="Show key")
        show_check.connect("toggled", lambda btn: entry.set_visibility(btn.get_active()))
        box.pack_start(show_check, False, False, 0)

        error_label = Gtk.Label()
        error_label.set_xalign(0)
        error_label.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.9, 0.4, 0.4, 1.0))
        box.pack_start(error_label, False, False, 0)

        dialog.show_all()
        error_label.hide()

        saved = False
        while True:
            response = dialog.run()
            if response == Gtk.ResponseType.OK:
                key = entry.get_text().strip()
                if not key or key == "your-api-key-here":
                    error_label.set_text("Please enter a valid key.")
                    error_label.show()
                    continue
                self.save_api_key(key)
                saved = True
                break
            else:
                break
        dialog.destroy()
        return saved

    def setup_css(self):
        css = b"""
        .sidebar {
            background-color: #1a1a1a;
        }
        .sidebar-item {
            padding: 8px 12px;
            border-radius: 6px;
            margin: 2px 4px;
        }
        .sidebar-item:hover {
            background-color: #2d2d2d;
        }
        .sidebar-item:selected {
            background-color: #3d3d3d;
        }
        .new-chat-btn {
            background: #3d3d3d;
            color: #ffffff;
            border: 1px solid #555555;
            border-radius: 6px;
            padding: 8px;
            margin: 8px;
        }
        .new-chat-btn:hover {
            background: #4d4d4d;
        }
        .new-chat-btn label {
            color: #ffffff;
        }
        combobox button {
            background: #2d2d2d;
            color: #e0e0e0;
            border: 1px solid #555;
            border-radius: 4px;
            padding: 4px 8px;
        }
        combobox button:hover {
            background: #3d3d3d;
        }
        .input-entry {
            background-color: #2d2d2d;
            color: #e0e0e0;
            border: 1px solid #444;
            border-radius: 6px;
            padding: 10px;
            font-size: 13px;
            caret-color: #ffffff;
        }
        .input-entry:focus {
            border: 1px solid #4a9f7f;
            caret-color: #ffffff;
        }
        .input-entry selection {
            background-color: #4a9f7f;
            color: #ffffff;
        }
        .send-button {
            background-color: #4a9f7f;
            border-radius: 6px;
            padding: 8px 16px;
        }
        .send-button label {
            color: #ffffff;
        }
        .chat-view text selection {
            background-color: #4a9f7f;
            color: #ffffff;
        }
        textview text selection {
            background-color: #4a9f7f;
            color: #ffffff;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def setup_ui(self):
        # Main horizontal box (sidebar + chat)
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.add(hbox)

        # === LEFT SIDEBAR ===
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sidebar.set_size_request(200, -1)
        sidebar.get_style_context().add_class("sidebar")
        sidebar.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.1, 0.1, 0.1, 1.0))
        hbox.pack_start(sidebar, False, False, 0)

        # New chat button
        new_btn = Gtk.Button(label="+ New Chat")
        new_btn.get_style_context().add_class("new-chat-btn")
        new_btn.connect("clicked", self.on_new_chat)
        sidebar.pack_start(new_btn, False, False, 8)

        # History list
        scroll_sidebar = Gtk.ScrolledWindow()
        scroll_sidebar.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sidebar.pack_start(scroll_sidebar, True, True, 0)

        self.history_listbox = Gtk.ListBox()
        self.history_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.history_listbox.connect("row-selected", self.on_history_selected)
        self.history_listbox.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.1, 0.1, 0.1, 1.0))
        scroll_sidebar.add(self.history_listbox)

        # Model selector at bottom of sidebar
        model_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        model_box.set_margin_start(8)
        model_box.set_margin_end(8)
        model_box.set_margin_bottom(8)
        model_box.set_margin_top(4)

        model_label = Gtk.Label(label="Model")
        model_label.set_xalign(0)
        model_label.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.5, 0.5, 0.5, 1.0))
        model_box.pack_start(model_label, False, False, 0)

        self.model_combo = Gtk.ComboBoxText()
        for model_id, display_name in MODELS:
            self.model_combo.append(model_id, display_name)
        self.model_combo.set_active_id(self.model)
        self.model_combo.connect("changed", self.on_model_changed)
        model_box.pack_start(self.model_combo, False, False, 0)

        sidebar.pack_end(model_box, False, False, 0)

        # Settings button (above model selector)
        settings_btn = Gtk.Button(label="⚙  Settings")
        settings_btn.set_name("settings-button")
        settings_btn.set_margin_start(8)
        settings_btn.set_margin_end(8)
        settings_btn.set_margin_bottom(6)
        settings_btn.connect("clicked", self.on_settings)
        settings_css = Gtk.CssProvider()
        settings_css.load_from_data(b"""
        #settings-button {
            background-image: none;
            background-color: #2d2d2d;
            color: #e0e0e0;
            border: 1px solid #555555;
            border-radius: 6px;
            padding: 6px;
        }
        #settings-button:hover {
            background-color: #3d3d3d;
        }
        #settings-button label {
            color: #e0e0e0;
        }
        """)
        settings_btn.get_style_context().add_provider(settings_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        sidebar.pack_end(settings_btn, False, False, 0)

        # === RIGHT CHAT AREA ===
        chat_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        chat_vbox.set_margin_start(10)
        chat_vbox.set_margin_end(10)
        chat_vbox.set_margin_top(10)
        chat_vbox.set_margin_bottom(10)
        hbox.pack_start(chat_vbox, True, True, 0)

        # Chat display using WebKit for Markdown rendering
        self.webview = WebKit2.WebView()
        self.webview.set_vexpand(True)
        # Transparent background
        self.webview.set_background_color(Gdk.RGBA(0.118, 0.118, 0.118, 1.0))
        chat_vbox.pack_start(self.webview, True, True, 0)

        # Initialize chat content
        self.chat_html_content = []
        self.webview_initialized = False
        # Delay WebView initialization for faster window startup
        GLib.idle_add(self._init_webview)

        # Input area
        input_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chat_vbox.pack_start(input_box, False, False, 0)

        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("Ask a question...")
        self.entry.get_style_context().add_class("input-entry")
        self.entry.set_input_purpose(Gtk.InputPurpose.FREE_FORM)
        self.entry.set_input_hints(Gtk.InputHints.SPELLCHECK | Gtk.InputHints.NO_EMOJI)
        self.entry.connect("activate", self.on_send)
        input_box.pack_start(self.entry, True, True, 0)

        send_btn = Gtk.Button(label="Send")
        send_btn.set_name("send-button")
        send_btn.connect("clicked", self.on_send)
        # Apply CSS directly to this button with highest priority
        btn_css = Gtk.CssProvider()
        btn_css.load_from_data(b"""
        #send-button {
            background-image: none;
            background-color: #4a9f7f;
            color: #ffffff;
            border-radius: 6px;
            padding: 8px 16px;
            border: none;
        }
        #send-button:hover {
            background-color: #5ab08f;
        }
        #send-button label {
            color: #ffffff;
        }
        """)
        send_btn.get_style_context().add_provider(btn_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        input_box.pack_start(send_btn, False, False, 0)

        copy_btn = Gtk.Button(label="Copy")
        copy_btn.connect("clicked", self.on_copy_last)
        input_box.pack_start(copy_btn, False, False, 0)

        # Status bar
        self.status_label = Gtk.Label(label="")
        self.status_label.set_halign(Gtk.Align.END)
        self.status_label.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.5, 0.5, 0.5, 1.0))
        chat_vbox.pack_start(self.status_label, False, False, 0)

        self.connect("key-press-event", self.on_key_press)

    def load_history_list(self):
        """Load chat history list from files"""
        # Clear existing
        for child in self.history_listbox.get_children():
            self.history_listbox.remove(child)

        # Get all chat files
        chats = []
        if os.path.exists(HISTORY_DIR):
            for filename in os.listdir(HISTORY_DIR):
                if filename.endswith('.json'):
                    filepath = os.path.join(HISTORY_DIR, filename)
                    try:
                        with open(filepath, 'r') as f:
                            data = json.load(f)
                            chats.append({
                                'id': filename[:-5],  # Remove .json
                                'title': data.get('title', 'Untitled'),
                                'timestamp': data.get('timestamp', 0)
                            })
                    except:
                        pass

        # Sort by timestamp (newest first)
        chats.sort(key=lambda x: x['timestamp'], reverse=True)

        # Add to listbox
        for chat in chats:
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=chat['title'])
            label.set_xalign(0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.8, 0.8, 0.8, 1.0))
            label.set_margin_start(8)
            label.set_margin_end(8)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            row.add(label)
            row.chat_id = chat['id']
            self.history_listbox.add(row)

        self.history_listbox.show_all()

    def on_history_selected(self, listbox, row):
        """Load selected chat from history"""
        if row is None:
            return

        chat_id = row.chat_id
        self.load_chat(chat_id)

    def load_chat(self, chat_id):
        """Load a chat from file"""
        filepath = os.path.join(HISTORY_DIR, f"{chat_id}.json")
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)

            self.current_chat_id = chat_id
            self.chat_title = data.get('title', 'Untitled')
            self.messages = data.get('messages', [])

            # Refresh display
            self.refresh_chat_display()
        except Exception as e:
            print(f"Error loading chat: {e}")

    def refresh_chat_display(self):
        """Refresh the chat view with current messages"""
        self.chat_html_content = []

        for msg in self.messages:
            if msg['role'] == 'system':
                continue
            elif msg['role'] == 'user':
                self.append_message("You", msg['content'], "user", reload=True)
            elif msg['role'] == 'assistant':
                self.append_message(self.model_display, msg['content'], "assistant", reload=True)

        # Full reload since we're loading history
        self._reload_webview()

    def save_chat(self):
        """Save current chat to file"""
        if not self.current_chat_id:
            return

        filepath = os.path.join(HISTORY_DIR, f"{self.current_chat_id}.json")
        data = {
            'title': self.chat_title,
            'timestamp': time.time(),
            'messages': self.messages
        }

        with open(filepath, 'w') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def start_new_chat(self, initial_text=""):
        """Start a new chat"""
        self.current_chat_id = f"chat_{int(time.time())}"

        # Generate title from initial text
        if initial_text:
            # Truncate for title
            title_text = initial_text[:30].replace('\n', ' ')
            if len(initial_text) > 30:
                title_text += "..."
            self.chat_title = f"explain {title_text}"
        else:
            self.chat_title = f"Chat {datetime.now().strftime('%m/%d %H:%M')}"

        # Reset messages
        self.messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant. Explain things clearly and concisely. If it's code, explain what it does. If it's a concept, define and explain it. If it's in a foreign language, also provide a translation. Use Traditional Chinese (繁體中文) for your response."
            }
        ]

        # Clear display
        self.chat_html_content = []
        self._reload_webview()

        # If initial text, send it
        if initial_text.strip():
            GLib.idle_add(lambda: self.send_message(f"Explain this:\n\n{initial_text}"))

        # Refresh history list
        self.load_history_list()

    def on_model_changed(self, combo):
        """Handle model selection change"""
        model_id = combo.get_active_id()
        if model_id:
            self.model = model_id
            # Find display name from MODELS list
            for mid, display in MODELS:
                if mid == model_id:
                    self.model_display = display
                    break

    def on_settings(self, widget):
        self.prompt_api_key(initial=False)

    def on_new_chat(self, widget):
        """Handle new chat button click"""
        self.start_new_chat()

    def on_key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide()  # Hide instead of close for daemon mode
            return True
        return False

    def activate_with_text(self, text):
        """Show window and optionally start new chat with text"""
        if text.strip():
            self.start_new_chat(text)
        self.show_all()
        self.present()
        self.entry.grab_focus()

    def on_send(self, widget):
        text = self.entry.get_text().strip()
        if text:
            # If no current chat, start new one
            if not self.current_chat_id:
                self.current_chat_id = f"chat_{int(time.time())}"
                self.chat_title = f"Chat {datetime.now().strftime('%m/%d %H:%M')}"
                self.messages = [
                    {
                        "role": "system",
                        "content": "You are a helpful assistant. Explain things clearly and concisely. Use Traditional Chinese (繁體中文) for your response."
                    }
                ]

            self.entry.set_text("")
            self.send_message(text)

    def send_message(self, text):
        self.append_message("You", text, "user")
        self.messages.append({"role": "user", "content": text})

        # Auto compact if tokens exceed limit
        current_tokens = self.count_tokens()
        if current_tokens > self.token_limit:
            self.status_label.set_text("Auto compacting...")
            self.entry.set_sensitive(False)
            threading.Thread(target=self.do_compact_then_send, daemon=True).start()
            return

        self.append_loading()
        self.entry.set_sensitive(False)

        thread = threading.Thread(target=self.call_api)
        thread.daemon = True
        thread.start()

    def append_message(self, sender, text, tag_name, reload=False):
        """Add a message to the chat display"""
        color = "#00FF7F" if tag_name == "user" else "#00BFFF"
        # Convert markdown to HTML for assistant messages
        if tag_name == "assistant":
            html_content = markdown.markdown(text, extensions=['fenced_code', 'tables'])
        else:
            html_content = f"<pre style='white-space: pre-wrap; margin: 0;'>{self._escape_html(text)}</pre>"

        # Generate unique ID for this message
        msg_id = f"msg-{len(self.chat_html_content)}"

        msg_html = f"""
            <div class="message {tag_name}" id="{msg_id}">
                <div class="sender" style="color: {color};">{sender}:</div>
                <div class="content">{html_content}</div>
            </div>
        """
        self.chat_html_content.append(msg_html)

        # If reload mode (loading history), don't append individually
        if not reload:
            self._append_message_to_webview(msg_html, scroll_to_bottom=True)

    def append_loading(self):
        """Show loading indicator"""
        self._show_loading(True)

    def remove_loading(self):
        """Remove loading indicator"""
        self._show_loading(False)

    def _escape_html(self, text):
        """Escape HTML special characters"""
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def _get_chat_css(self):
        """Return CSS for chat styling"""
        return """
            body {
                background-color: #1e1e1e;
                color: #ffffff;
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
                font-size: 14px;
                line-height: 1.6;
                padding: 15px;
                margin: 0;
            }
            .message {
                margin-bottom: 20px;
            }
            .sender {
                font-weight: bold;
                margin-bottom: 5px;
            }
            .content {
                color: #e0e0e0;
            }
            .content p {
                margin: 0 0 10px 0;
            }
            .content pre {
                background-color: #2d2d2d;
                border-radius: 6px;
                padding: 12px;
                overflow-x: auto;
                white-space: pre-wrap;
                word-wrap: break-word;
            }
            .content code {
                background-color: #2d2d2d;
                padding: 2px 6px;
                border-radius: 4px;
                font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
                font-size: 13px;
            }
            .content pre code {
                background-color: transparent;
                padding: 0;
            }
            .content table {
                border-collapse: collapse;
                margin: 10px 0;
            }
            .content th, .content td {
                border: 1px solid #444;
                padding: 8px 12px;
            }
            .content th {
                background-color: #2d2d2d;
            }
            .content ul, .content ol {
                margin: 10px 0;
                padding-left: 25px;
            }
            .content blockquote {
                border-left: 3px solid #4a9f7f;
                margin: 10px 0;
                padding-left: 15px;
                color: #aaa;
            }
            #loading {
                color: #888;
                font-style: italic;
                display: none;
            }
            #loading.show {
                display: block;
            }
        """

    def _init_webview(self):
        """Initialize the WebView with base HTML structure"""
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <style>{self._get_chat_css()}</style>
        </head>
        <body>
            <div id="chat-container"></div>
            <div id="loading">Loading...</div>
        </body>
        </html>
        """
        self.webview.load_html(html, "file:///")
        self.webview_initialized = True

    def _reload_webview(self):
        """Full reload of WebView (used when loading chat history)"""
        messages_html = ''.join(self.chat_html_content)
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <style>{self._get_chat_css()}</style>
        </head>
        <body>
            <div id="chat-container">{messages_html}</div>
            <div id="loading">Loading...</div>
        </body>
        </html>
        """
        self.webview.load_html(html, "file:///")

    def _append_message_to_webview(self, msg_html, scroll_to_bottom=True):
        """Append a message to WebView using JavaScript (no reload)"""
        # Escape the HTML for JavaScript string
        escaped_html = msg_html.replace('\\', '\\\\').replace('`', '\\`').replace('$', '\\$')

        js = f"""
        (function() {{
            var container = document.getElementById('chat-container');
            if (container) {{
                var scrollY = window.scrollY || window.pageYOffset || 0;
                var innerH = window.innerHeight || document.documentElement.clientHeight;
                var bodyH = document.body.scrollHeight;
                var wasAtBottom = (scrollY + innerH) >= (bodyH - 80);
                container.insertAdjacentHTML('beforeend', `{escaped_html}`);
                if ({str(scroll_to_bottom).lower()} && wasAtBottom) {{
                    setTimeout(function() {{
                        var newMsg = container.lastElementChild;
                        if (newMsg) {{
                            var targetY = newMsg.offsetTop;
                            window.scrollTo(0, targetY);
                        }}
                    }}, 80);
                }}
            }}
        }})();
        """
        self.webview.run_javascript(js, None, None, None)

    def _show_loading(self, show=True):
        """Show or hide loading indicator"""
        action = "add" if show else "remove"
        js = f"""
        (function() {{
            var scrollY = window.scrollY || window.pageYOffset || 0;
            var innerH = window.innerHeight || document.documentElement.clientHeight;
            var bodyH = document.body.scrollHeight;
            var wasAtBottom = (scrollY + innerH) >= (bodyH - 80);
            document.getElementById('loading').classList.{action}('show');
            if ({'true' if show else 'false'} && wasAtBottom) {{
                setTimeout(function() {{
                    window.scrollTo(0, document.body.scrollHeight);
                }}, 80);
            }}
        }})();
        """
        self.webview.run_javascript(js, None, None, None)

    def call_api(self):
        try:
            payload = json.dumps({
                "model": self.model,
                "messages": self.messages,
                "temperature": 0.3,
                "max_tokens": 1024
            })

            result = subprocess.run(
                ["curl", "-s", "-i", "--max-time", "30",
                 "https://api.groq.com/openai/v1/chat/completions",
                 "-H", f"Authorization: Bearer {self.api_key}",
                 "-H", "Content-Type: application/json",
                 "-d", payload],
                capture_output=True,
                text=True
            )

            output = result.stdout
            body = ""
            headers = ""

            json_start = output.find('\n{')
            if json_start != -1:
                headers = output[:json_start]
                body = output[json_start+1:]
            else:
                for sep in ["\r\n\r\n", "\n\n"]:
                    if sep in output:
                        parts = output.split(sep, 1)
                        headers = parts[0]
                        body = parts[1] if len(parts) > 1 else ""
                        break
                else:
                    body = output

            rate_info = self.parse_rate_limits(headers)
            response = json.loads(body)

            if "error" in response:
                GLib.idle_add(self.show_response, f"Error: {response['error']['message']}", True, rate_info)
            elif "choices" in response and response["choices"]:
                content = response["choices"][0]["message"]["content"]
                self.messages.append({"role": "assistant", "content": content})
                GLib.idle_add(self.show_response, content, False, rate_info)
            else:
                GLib.idle_add(self.show_response, "Failed to get response", True, rate_info)

        except Exception as e:
            GLib.idle_add(self.show_response, f"Error: {str(e)}", True, None)

    def parse_rate_limits(self, headers):
        info = {}
        for line in headers.split("\n"):
            line = line.strip()
            if line.startswith("x-ratelimit-remaining-requests:"):
                info["req"] = line.split(":", 1)[1].strip()
            elif line.startswith("x-ratelimit-remaining-tokens:"):
                info["tokens"] = line.split(":", 1)[1].strip()
        return info if info else None

    def show_response(self, text, is_error, rate_info=None):
        self.remove_loading()

        if is_error:
            self.append_message("Error", text, "assistant")
        else:
            self.append_message(self.model_display, text, "assistant")

        if rate_info:
            req = rate_info.get("req", "?")
            tokens = rate_info.get("tokens", "?")
            try:
                tokens_int = int(tokens)
                if tokens_int >= 1000:
                    tokens = f"{tokens_int/1000:.1f}k"
            except:
                pass
            self.status_label.set_text(f"Remaining: {req} req | {tokens} tokens")

        # Save chat after each response
        self.save_chat()
        self.load_history_list()

        self.entry.set_sensitive(True)
        self.entry.grab_focus()

    def on_copy_last(self, widget):
        for msg in reversed(self.messages):
            if msg["role"] == "assistant":
                clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                clipboard.set_text(msg["content"], -1)
                break

    def count_tokens(self, messages=None):
        """Count tokens in messages using tiktoken"""
        if messages is None:
            messages = self.messages
        total = 0
        for msg in messages:
            total += len(self.encoder.encode(msg.get("content", "")))
        return total

    def do_compact_then_send(self):
        """Compact then continue sending the message"""
        try:
            # Save the last user message (the one we want to send)
            last_user_msg = self.messages[-1]

            # Compact all messages except the last user message
            self._perform_compact(self.messages[:-1])

            # Re-add the user message
            self.messages.append(last_user_msg)

            # Now call the API
            GLib.idle_add(self.append_loading)
            self.call_api()

        except Exception as e:
            GLib.idle_add(lambda: self.status_label.set_text(f"Compact failed: {str(e)}"))
            GLib.idle_add(lambda: self.entry.set_sensitive(True))

    def _perform_compact(self, messages_to_compact):
        """Perform the actual compacting"""
        # Build conversation text for summary
        conv_text = ""
        for msg in messages_to_compact[1:]:  # Skip system message
            role = "User" if msg["role"] == "user" else "Assistant"
            conv_text += f"{role}: {msg['content']}\n\n"

        # Ask AI to summarize
        summary_prompt = {
            "role": "user",
            "content": f"""Please summarize the following conversation into a concise summary that captures all key points, decisions, and context. Keep it under 500 words.

Conversation:
{conv_text}

Summary:"""
        }

        payload = json.dumps({
            "model": self.model,
            "messages": [messages_to_compact[0], summary_prompt],
            "temperature": 0.3,
            "max_tokens": 1024
        })

        result = subprocess.run(
            ["curl", "-s", "--max-time", "60",
             "https://api.groq.com/openai/v1/chat/completions",
             "-H", f"Authorization: Bearer {self.api_key}",
             "-H", "Content-Type: application/json",
             "-d", payload],
            capture_output=True,
            text=True
        )

        response = json.loads(result.stdout)
        summary = response["choices"][0]["message"]["content"]

        # Replace messages with system + summary
        old_tokens = self.count_tokens(messages_to_compact)
        self.messages = [
            messages_to_compact[0],  # Keep system message
            {
                "role": "assistant",
                "content": f"[Conversation Summary]\n{summary}"
            }
        ]
        new_tokens = self.count_tokens()

        # Update UI with compact info
        GLib.idle_add(lambda: self.refresh_chat_display())
        GLib.idle_add(lambda: self.status_label.set_text(f"Compacted: {old_tokens} → {new_tokens} tokens"))

    def show_error(self, message):
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=message
        )
        dialog.run()
        dialog.destroy()
        self.close()


def get_selected_text():
    try:
        result = subprocess.run(
            ["xclip", "-selection", "primary", "-o"],
            capture_output=True,
            text=True
        )
        return result.stdout
    except:
        return ""


def send_to_daemon(text):
    """Send activation message to running daemon"""
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(SOCKET_PATH)
        sock.send(text.encode('utf-8'))
        sock.close()
        return True
    except:
        return False


def start_socket_listener(win):
    """Listen for activation messages from other instances"""
    # Remove old socket if exists
    if os.path.exists(SOCKET_PATH):
        os.remove(SOCKET_PATH)

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(SOCKET_PATH)
    sock.listen(1)

    def listener():
        while True:
            try:
                conn, _ = sock.accept()
                data = conn.recv(4096).decode('utf-8')
                conn.close()
                # Activate window on main thread
                GLib.idle_add(win.activate_with_text, data)
            except:
                break

    thread = threading.Thread(target=listener, daemon=True)
    thread.start()


def main():
    # Check for --daemon flag
    daemon_mode = "--daemon" in sys.argv

    selected = get_selected_text()

    if daemon_mode:
        # Start as daemon - create window but keep hidden
        win = AIChatWindow(initial_text="")
        win.connect("delete-event", lambda w, e: w.hide() or True)  # Hide on close, don't quit
        start_socket_listener(win)
        # Don't show window, just run GTK main loop
        Gtk.main()
    else:
        # Normal mode - try to connect to daemon first
        if send_to_daemon(selected):
            # Daemon exists, message sent, exit
            sys.exit(0)

        # No daemon, start normally
        win = AIChatWindow(initial_text=selected)
        win.connect("destroy", Gtk.main_quit)
        win.show_all()
        win.present()
        Gtk.main()


if __name__ == "__main__":
    main()

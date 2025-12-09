#!/usr/bin/env python3
"""
AI Chat - ChatGPT-like interface for Groq API
With chat history sidebar
"""

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, Pango
import subprocess
import json
import threading
import os
import time
from datetime import datetime
import tiktoken

CONFIG_FILE = os.path.expanduser("~/.config/ai-context-menu/config")
HISTORY_DIR = os.path.expanduser("~/.config/ai-context-menu/history")

class AIChatWindow(Gtk.Window):
    def __init__(self, initial_text=""):
        super().__init__(title="AI Chat")
        self.set_default_size(950, 600)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_urgency_hint(True)

        # Ensure history directory exists
        os.makedirs(HISTORY_DIR, exist_ok=True)

        # Load API key
        self.api_key = self.load_api_key()
        if not self.api_key:
            self.show_error("GROQ_API_KEY not found in config")
            return

        # Model name
        self.model = "llama-3.3-70b-versatile"
        self.model_display = "Llama 3.3"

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
                        return line.split('=', 1)[1].strip().strip('"\'')
        except:
            pass
        return None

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

        # === RIGHT CHAT AREA ===
        chat_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        chat_vbox.set_margin_start(10)
        chat_vbox.set_margin_end(10)
        chat_vbox.set_margin_top(10)
        chat_vbox.set_margin_bottom(10)
        hbox.pack_start(chat_vbox, True, True, 0)

        # Chat display
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        chat_vbox.pack_start(scroll, True, True, 0)

        self.chat_view = Gtk.TextView()
        self.chat_view.set_name("chat-view")
        self.chat_view.set_editable(False)
        self.chat_view.set_cursor_visible(False)
        self.chat_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.chat_view.set_left_margin(15)
        self.chat_view.set_right_margin(15)
        self.chat_view.set_top_margin(15)
        self.chat_view.set_bottom_margin(15)
        # Apply CSS for background and selection colors
        chat_css = Gtk.CssProvider()
        chat_css.load_from_data(b"""
        #chat-view, #chat-view text {
            background-color: #1e1e1e;
            color: #ffffff;
        }
        #chat-view text selection {
            background-color: #4a9f7f;
            color: #ffffff;
        }
        #chat-view:selected, #chat-view text:selected {
            background-color: #4a9f7f;
            color: #ffffff;
        }
        """)
        self.chat_view.get_style_context().add_provider(chat_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        scroll.add(self.chat_view)

        self.chat_buffer = self.chat_view.get_buffer()
        self.chat_buffer.create_tag("user", foreground="#00FF7F", weight=Pango.Weight.BOLD)
        self.chat_buffer.create_tag("assistant", foreground="#00BFFF", weight=Pango.Weight.BOLD)
        self.chat_buffer.create_tag("content", foreground="#FFFFFF")
        self.chat_buffer.create_tag("loading", foreground="#AAAAAA", style=Pango.Style.ITALIC)

        self.scroll_window = scroll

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
        self.chat_buffer.set_text("")

        for msg in self.messages:
            if msg['role'] == 'system':
                continue
            elif msg['role'] == 'user':
                self.append_message("You", msg['content'], "user")
            elif msg['role'] == 'assistant':
                self.append_message(self.model_display, msg['content'], "assistant")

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
        self.chat_buffer.set_text("")

        # If initial text, send it
        if initial_text.strip():
            GLib.idle_add(lambda: self.send_message(f"Explain this:\n\n{initial_text}"))

        # Refresh history list
        self.load_history_list()

    def on_new_chat(self, widget):
        """Handle new chat button click"""
        self.start_new_chat()

    def on_key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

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

    def append_message(self, sender, text, tag_name):
        end_iter = self.chat_buffer.get_end_iter()

        if self.chat_buffer.get_char_count() > 0:
            self.chat_buffer.insert(end_iter, "\n\n")
            end_iter = self.chat_buffer.get_end_iter()

        self.chat_buffer.insert_with_tags_by_name(end_iter, f"{sender}:\n", tag_name)
        end_iter = self.chat_buffer.get_end_iter()
        self.chat_buffer.insert_with_tags_by_name(end_iter, text, "content")

        GLib.idle_add(self.scroll_to_bottom)

    def append_loading(self):
        end_iter = self.chat_buffer.get_end_iter()
        self.chat_buffer.insert(end_iter, "\n\n")
        end_iter = self.chat_buffer.get_end_iter()
        self.loading_mark = self.chat_buffer.create_mark("loading", end_iter, True)
        self.chat_buffer.insert_with_tags_by_name(end_iter, "Loading...", "loading")
        GLib.idle_add(self.scroll_to_bottom)

    def remove_loading(self):
        if hasattr(self, 'loading_mark'):
            start = self.chat_buffer.get_iter_at_mark(self.loading_mark)
            end = self.chat_buffer.get_end_iter()
            self.chat_buffer.delete(start, end)
            self.chat_buffer.delete_mark(self.loading_mark)

    def scroll_to_bottom(self):
        adj = self.scroll_window.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())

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

    def refresh_chat_display(self):
        """Refresh the chat display with current messages"""
        self.chat_buffer.set_text("")
        for msg in self.messages[1:]:  # Skip system
            if msg["role"] == "user":
                self.append_message("You", msg["content"], "user")
            elif msg["role"] == "assistant":
                self.append_message(self.model_display, msg["content"], "assistant")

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


def main():
    selected = get_selected_text()
    win = AIChatWindow(initial_text=selected)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    win.present()
    Gtk.main()


if __name__ == "__main__":
    main()

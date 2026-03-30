import os
import queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, font, scrolledtext

from interpreter import Interpreter, PunchRuntimeError
from lexer import Lexer, PunchSyntaxError
from parser import Parser


COLORS = {
    "bg": "#0B0F19",
    "bg_alt": "#11182A",
    "sidebar": "#0F1728",
    "panel": "#131D33",
    "panel_alt": "#16223B",
    "panel_soft": "#1A2945",
    "border": "#223252",
    "border_active": "#4DA3FF",
    "text": "#F5F7FB",
    "muted": "#8DA2C0",
    "accent": "#5B8CFF",
    "accent_hover": "#7C5CFF",
    "accent_soft": "#44D1C6",
    "success": "#4ADE80",
    "warning": "#FBBF24",
    "error": "#FB7185",
    "terminal": "#09111F",
    "terminal_text": "#D6E6FF",
}


def hex_to_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in range(0, 6, 2))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % rgb


def blend(color_a, color_b, amount):
    red_a, green_a, blue_a = hex_to_rgb(color_a)
    red_b, green_b, blue_b = hex_to_rgb(color_b)
    return rgb_to_hex(
        (
            round(red_a + (red_b - red_a) * amount),
            round(green_a + (green_b - green_a) * amount),
            round(blue_a + (blue_b - blue_a) * amount),
        )
    )


class GlowButton(tk.Canvas):
    def __init__(
        self,
        parent,
        text,
        command,
        width=132,
        height=42,
        bg_color=COLORS["panel_soft"],
        hover_color=COLORS["accent_hover"],
        outline=COLORS["border"],
        text_color=COLORS["text"],
        font_name=("Segoe UI Semibold", 10),
        radius=18,
        accent=False,
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            highlightthickness=0,
            bd=0,
            bg=parent.cget("bg"),
            cursor="hand2",
        )
        self.command = command
        self.width = width
        self.height = height
        self.radius = radius
        self.normal_fill = bg_color
        self.hover_fill = hover_color
        self.current_fill = bg_color
        self.outline = outline
        self.text_color = text_color
        self.accent = accent
        self.shape = self.create_polygon(
            self._rounded_points(3, 3, width - 3, height - 3, radius),
            smooth=True,
            splinesteps=24,
            fill=bg_color,
            outline=outline,
            width=1,
        )
        self.glow = None
        if accent:
            self.glow = self.create_polygon(
                self._rounded_points(1, 1, width - 1, height - 1, radius),
                smooth=True,
                splinesteps=24,
                fill="",
                outline=blend(COLORS["accent"], COLORS["accent_hover"], 0.3),
                width=2,
            )
            self.tag_lower(self.glow, self.shape)
        self.label = self.create_text(
            width / 2,
            height / 2,
            text=text,
            fill=text_color,
            font=font_name,
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.tag_bind(self.shape, "<Enter>", self._on_enter)
        self.tag_bind(self.label, "<Enter>", self._on_enter)
        self.tag_bind(self.shape, "<Leave>", self._on_leave)
        self.tag_bind(self.label, "<Leave>", self._on_leave)
        self.tag_bind(self.shape, "<Button-1>", self._on_click)
        self.tag_bind(self.label, "<Button-1>", self._on_click)
        self._animation = None

    def _rounded_points(self, x1, y1, x2, y2, radius):
        return [
            x1 + radius, y1,
            x2 - radius, y1,
            x2, y1,
            x2, y1 + radius,
            x2, y2 - radius,
            x2, y2,
            x2 - radius, y2,
            x1 + radius, y2,
            x1, y2,
            x1, y2 - radius,
            x1, y1 + radius,
            x1, y1,
        ]

    def _animate_to(self, target):
        if self._animation is not None:
            self.after_cancel(self._animation)
        steps = 6
        start = self.current_fill

        def step(index=1):
            amount = index / steps
            color = blend(start, target, amount)
            self.itemconfig(self.shape, fill=color, outline=blend(self.outline, target, 0.35))
            if self.glow is not None:
                self.itemconfig(self.glow, outline=blend(target, COLORS["accent_soft"], 0.4))
            self.current_fill = color
            if index < steps:
                self._animation = self.after(18, step, index + 1)

        step()

    def _on_enter(self, _event):
        self._animate_to(self.hover_fill)

    def _on_leave(self, _event):
        self._animate_to(self.normal_fill)

    def _on_click(self, _event):
        if self.command:
            self.command()

    def set_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        cursor = "hand2" if enabled else "arrow"
        self.configure(cursor=cursor)
        fill = self.normal_fill if enabled else blend(self.normal_fill, COLORS["bg"], 0.35)
        text = self.text_color if enabled else COLORS["muted"]
        self.itemconfig(self.shape, fill=fill, outline=blend(self.outline, fill, 0.5))
        self.itemconfig(self.label, fill=text)
        self.current_fill = fill
        for item in (self.shape, self.label, self.glow):
            if item is not None:
                self.itemconfigure(item, state=state)


class SidebarButton(tk.Frame):
    def __init__(self, parent, text, command):
        super().__init__(parent, bg=COLORS["sidebar"], highlightthickness=0)
        self.command = command
        self.active = False
        self.indicator = tk.Frame(self, width=4, bg=COLORS["sidebar"])
        self.indicator.pack(side="left", fill="y", padx=(0, 10))
        self.label = tk.Label(
            self,
            text=text,
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=("Segoe UI Semibold", 11),
            anchor="w",
            padx=4,
            pady=12,
            cursor="hand2",
        )
        self.label.pack(side="left", fill="x", expand=True)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.label.bind("<Enter>", self._on_enter)
        self.label.bind("<Leave>", self._on_leave)
        self.label.bind("<Button-1>", self._on_click)

    def _on_enter(self, _event):
        if not self.active:
            self.configure(bg=COLORS["bg_alt"])
            self.label.configure(bg=COLORS["bg_alt"], fg=COLORS["text"])

    def _on_leave(self, _event):
        if not self.active:
            self.configure(bg=COLORS["sidebar"])
            self.label.configure(bg=COLORS["sidebar"], fg=COLORS["muted"])

    def _on_click(self, _event):
        self.command()

    def set_active(self, active):
        self.active = active
        if active:
            self.configure(bg=COLORS["panel"])
            self.indicator.configure(bg=COLORS["accent"])
            self.label.configure(bg=COLORS["panel"], fg=COLORS["text"])
        else:
            self.configure(bg=COLORS["sidebar"])
            self.indicator.configure(bg=COLORS["sidebar"])
            self.label.configure(bg=COLORS["sidebar"], fg=COLORS["muted"])


class MiniEditorWindow:
    def __init__(self, app, initial_code=""):
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("Punch Editor")
        self.window.geometry("1000x700")
        self.window.minsize(860, 560)
        self.window.configure(bg=COLORS["bg"])
        self.window.resizable(True, True)

        self.queue = queue.Queue()
        self.running = False
        self.loading_tick = 0
        self.terminal_expanded = False
        self.output_history = []

        shell = tk.Frame(self.window, bg=COLORS["bg"], padx=18, pady=18)
        shell.pack(fill="both", expand=True)

        self.header = tk.Frame(shell, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"], padx=18, pady=16)
        self.header.pack(fill="x")

        left = tk.Frame(self.header, bg=COLORS["panel"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            text="Punch Editor",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI Semibold", 16),
        ).pack(anchor="w")
        tk.Label(
            left,
            text="Detached mini IDE with a draggable terminal split.",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(4, 0))

        right = tk.Frame(self.header, bg=COLORS["panel"])
        right.pack(side="right")
        self.status_chip = tk.Label(
            right,
            text="Ready",
            bg=blend(COLORS["accent_soft"], COLORS["panel"], 0.72),
            fg=COLORS["text"],
            font=("Segoe UI Semibold", 9),
            padx=14,
            pady=8,
        )
        self.status_chip.pack(side="right")

        self.action_bar = tk.Frame(shell, bg=COLORS["bg"], pady=14)
        self.action_bar.pack(fill="x")

        action_card = tk.Frame(self.action_bar, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"], padx=16, pady=14)
        action_card.pack(fill="x")

        actions_left = tk.Frame(action_card, bg=COLORS["panel"])
        actions_left.pack(side="left")
        self.run_button = GlowButton(
            actions_left,
            "Run",
            self.run_code,
            width=126,
            bg_color=blend(COLORS["accent"], COLORS["panel"], 0.2),
            hover_color=COLORS["accent_hover"],
            accent=True,
        )
        self.run_button.pack(side="left", padx=(0, 10))
        GlowButton(
            actions_left,
            "Clear",
            self.clear_terminal,
            width=110,
            hover_color=blend(COLORS["panel_soft"], COLORS["error"], 0.2),
        ).pack(side="left", padx=(0, 10))
        self.expand_button = GlowButton(
            actions_left,
            "Expand Terminal",
            self.toggle_terminal,
            width=176,
            hover_color=blend(COLORS["panel_soft"], COLORS["accent"], 0.28),
        )
        self.expand_button.pack(side="left")

        self.body = tk.Frame(shell, bg=COLORS["bg"])
        self.body.pack(fill="both", expand=True)

        self.paned = tk.PanedWindow(
            self.body,
            orient="vertical",
            sashwidth=10,
            bd=0,
            bg=COLORS["bg"],
            showhandle=False,
        )
        self.paned.pack(fill="both", expand=True)

        self.editor_card = tk.Frame(self.paned, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"], padx=16, pady=16)
        self.terminal_card = tk.Frame(self.paned, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"], padx=16, pady=16)
        self.paned.add(self.editor_card, stretch="always", minsize=280)
        self.paned.add(self.terminal_card, minsize=160)

        self._build_editor_panel(initial_code)
        self._build_terminal_panel()
        self.window.update_idletasks()
        self.paned.sash_place(0, 0, int(self.window.winfo_height() * 0.68))
        self.window.after(50, self._poll_queue)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

    def _build_editor_panel(self, initial_code):
        tk.Label(
            self.editor_card,
            text="Code Editor",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=self.app.heading_font,
        ).pack(anchor="w")
        tk.Label(
            self.editor_card,
            text="Monospace editing surface with horizontal and vertical scrolling.",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(4, 12))

        self.editor_shell = tk.Frame(
            self.editor_card,
            bg=COLORS["border"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=1,
            pady=1,
        )
        self.editor_shell.pack(fill="both", expand=True)
        editor_inner = tk.Frame(self.editor_shell, bg=COLORS["bg"])
        editor_inner.pack(fill="both", expand=True)

        x_scroll = tk.Scrollbar(editor_inner, orient="horizontal")
        x_scroll.pack(side="bottom", fill="x")
        y_scroll = tk.Scrollbar(editor_inner, orient="vertical")
        y_scroll.pack(side="right", fill="y")

        self.editor = tk.Text(
            editor_inner,
            bg=COLORS["bg"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent_soft"],
            selectbackground=blend(COLORS["accent"], COLORS["bg"], 0.45),
            relief="flat",
            wrap="none",
            undo=True,
            padx=20,
            pady=18,
            spacing1=2,
            spacing3=4,
            font=("Consolas", 12),
            xscrollcommand=x_scroll.set,
            yscrollcommand=y_scroll.set,
        )
        self.editor.pack(side="left", fill="both", expand=True)
        x_scroll.configure(command=self.editor.xview)
        y_scroll.configure(command=self.editor.yview)

        self.app._configure_editor_tags(self.editor)
        self.editor.insert("1.0", initial_code or self.app.editor.get("1.0", tk.END))
        self.app._apply_syntax_highlighting(self.editor, self.app.syntax_enabled.get())
        self.editor.bind("<KeyRelease>", self._highlight_editor)
        self.editor.bind("<FocusIn>", lambda _event: self.app._set_focus(self.editor_shell, True))
        self.editor.bind("<FocusOut>", lambda _event: self.app._set_focus(self.editor_shell, False))

    def _build_terminal_panel(self):
        header = tk.Frame(self.terminal_card, bg=COLORS["panel"])
        header.pack(fill="x")
        tk.Label(
            header,
            text="Terminal",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=self.app.heading_font,
        ).pack(side="left")
        tk.Label(
            header,
            text="Read-only runtime output with automatic scrolling.",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(10, 0))

        terminal_shell = tk.Frame(
            self.terminal_card,
            bg=COLORS["border"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=1,
            pady=1,
        )
        terminal_shell.pack(fill="both", expand=True, pady=(12, 0))
        terminal_inner = tk.Frame(terminal_shell, bg="#020617")
        terminal_inner.pack(fill="both", expand=True)

        y_scroll = tk.Scrollbar(terminal_inner, orient="vertical")
        y_scroll.pack(side="right", fill="y")

        self.terminal = tk.Text(
            terminal_inner,
            bg="#020617",
            fg="#B7F7C9",
            relief="flat",
            wrap="word",
            padx=18,
            pady=16,
            font=self.app.terminal_font,
            state="disabled",
            insertbackground=COLORS["text"],
            yscrollcommand=y_scroll.set,
        )
        self.terminal.pack(side="left", fill="both", expand=True)
        y_scroll.configure(command=self.terminal.yview)
        self.terminal.tag_config("info", foreground="#E2E8F0")
        self.terminal.tag_config("success", foreground=COLORS["success"])
        self.terminal.tag_config("error", foreground=COLORS["error"])
        self.terminal.tag_config("system", foreground=COLORS["accent_soft"])

    def _highlight_editor(self, _event=None):
        self.app._apply_syntax_highlighting(self.editor, self.app.syntax_enabled.get())

    def _append_output(self, text, kind="info"):
        self.output_history.append((text, kind))
        self.terminal.configure(state="normal")
        self.terminal.insert(tk.END, f"{text}\n", kind)
        self.terminal.see(tk.END)
        self.terminal.configure(state="disabled")

    def _set_status(self, message, kind="ready"):
        color_map = {
            "ready": blend(COLORS["accent_soft"], COLORS["panel"], 0.72),
            "running": blend(COLORS["warning"], COLORS["panel"], 0.62),
            "success": blend(COLORS["success"], COLORS["panel"], 0.68),
            "error": blend(COLORS["error"], COLORS["panel"], 0.66),
        }
        self.status_chip.configure(text=message, bg=color_map.get(kind, COLORS["panel_soft"]))

    def clear_terminal(self):
        self.output_history.clear()
        self.terminal.configure(state="normal")
        self.terminal.delete("1.0", tk.END)
        self.terminal.configure(state="disabled")
        self._set_status("Ready", "ready")

    def toggle_terminal(self):
        if self.terminal_expanded:
            self.paned.add(self.editor_card, before=self.terminal_card, stretch="always", minsize=280)
            self.expand_button.itemconfig(self.expand_button.label, text="Expand Terminal")
            self.window.update_idletasks()
            self.paned.sash_place(0, 0, int(self.window.winfo_height() * 0.68))
            self.terminal_expanded = False
            return

        self.paned.forget(self.editor_card)
        self.expand_button.itemconfig(self.expand_button.label, text="Show Editor")
        self.terminal_expanded = True

    def run_code(self):
        if self.running:
            return
        self.clear_terminal()
        code = self.editor.get("1.0", tk.END)
        self.running = True
        self.run_button.set_enabled(False)
        self._set_status("Running", "running")
        self._animate_loading()
        worker = threading.Thread(target=self._execute_code, args=(code,), daemon=True)
        worker.start()

    def _execute_code(self, code):
        try:
            self.app.execute_source(code, self._thread_output, self.app._working_directory())
            self.queue.put(("status", "Execution finished", "success"))
        except (PunchSyntaxError, PunchRuntimeError) as error:
            self.queue.put(("output", str(error), "error"))
            self.queue.put(("status", "Execution failed", "error"))
        except Exception as error:
            self.queue.put(("output", f"❌ Internal Error\n   {error}", "error"))
            self.queue.put(("status", "Execution failed", "error"))
        finally:
            self.queue.put(("done", None, None))

    def _thread_output(self, message, kind="info"):
        self.queue.put(("output", message, kind))

    def _poll_queue(self):
        if not self.window.winfo_exists():
            return
        try:
            while True:
                event_type, payload, kind = self.queue.get_nowait()
                if event_type == "output":
                    self._append_output(payload, kind)
                elif event_type == "status":
                    self._set_status(payload, kind)
                elif event_type == "done":
                    self.running = False
                    self.run_button.set_enabled(True)
        except queue.Empty:
            pass
        self.window.after(50, self._poll_queue)

    def _animate_loading(self):
        if not self.running or not self.window.winfo_exists():
            return
        dots = "." * ((self.loading_tick % 3) + 1)
        self._set_status(f"Running{dots}", "running")
        self.loading_tick += 1
        self.window.after(240, self._animate_loading)

    def close(self):
        if self in self.app.mini_windows:
            self.app.mini_windows.remove(self)
        self.window.destroy()


class PunchIDE:
    KEYWORDS = {"let", "if", "elif", "else", "while", "for", "in", "func", "return", "class", "try", "catch", "import", "true", "false", "null"}
    FUNCTIONS = {"print", "len", "range", "str", "int", "float", "bool"}

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Punch IDE")
        self.root.geometry("1480x920")
        self.root.minsize(1180, 760)
        self.root.configure(bg=COLORS["bg"])

        self.current_file = None
        self.recent_files = []
        self.output_history = []
        self.output_widgets = []
        self.queue = queue.Queue()
        self.running = False
        self.loading_tick = 0
        self.logo_image = None
        self.nav_buttons = {}
        self.pages = {}
        self.mini_windows = []
        self.syntax_enabled = tk.BooleanVar(value=True)
        self.clear_on_run = tk.BooleanVar(value=True)

        self.ui_font = font.Font(family="Segoe UI", size=10)
        self.title_font = font.Font(family="Segoe UI Semibold", size=22)
        self.heading_font = font.Font(family="Segoe UI Semibold", size=14)
        self.editor_font = font.Font(family="Cascadia Code", size=12)
        self.terminal_font = font.Font(family="Cascadia Code", size=11)

        self._build_background()
        self._build_shell()
        self._bind_shortcuts()
        self._show_editor_template()
        self.show_panel("Editor")
        self._poll_queue()

    def _build_background(self):
        self.background = tk.Canvas(self.root, bg=COLORS["bg"], highlightthickness=0, bd=0)
        self.background.place(relwidth=1, relheight=1)
        self.root.bind("<Configure>", self._draw_background)
        self._draw_background()

    def _draw_background(self, _event=None):
        width = self.root.winfo_width() or 1480
        height = self.root.winfo_height() or 920
        self.background.delete("all")
        self.background.create_rectangle(0, 0, width, height, fill=COLORS["bg"], outline="")
        self.background.create_oval(-160, -120, 420, 340, fill="#10274C", outline="", stipple="gray25")
        self.background.create_oval(width - 440, -120, width + 140, 320, fill="#2A1E54", outline="", stipple="gray25")
        self.background.create_oval(width - 520, height - 280, width + 120, height + 220, fill="#0E3958", outline="", stipple="gray25")

    def _build_shell(self):
        self.shell = tk.Frame(self.root, bg=COLORS["bg"], padx=28, pady=24)
        self.shell.place(relwidth=1, relheight=1)

        self.layout = tk.Frame(self.shell, bg=COLORS["bg"])
        self.layout.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(
            self.layout,
            bg=COLORS["sidebar"],
            width=260,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.sidebar.pack(side="left", fill="y", padx=(0, 18))
        self.sidebar.pack_propagate(False)

        self.content = tk.Frame(self.layout, bg=COLORS["bg"])
        self.content.pack(side="left", fill="both", expand=True)

        self._build_sidebar()
        self._build_content()
        self._build_status_bar()

    def _build_sidebar(self):
        header = tk.Frame(self.sidebar, bg=COLORS["sidebar"], padx=22, pady=24)
        header.pack(fill="x")

        logo_holder = tk.Frame(header, bg=COLORS["sidebar"])
        logo_holder.pack(anchor="w")
        self._load_logo(logo_holder)

        title_block = tk.Frame(header, bg=COLORS["sidebar"])
        title_block.pack(anchor="w", pady=(18, 0))
        tk.Label(
            title_block,
            text="Punch",
            bg=COLORS["sidebar"],
            fg=COLORS["text"],
            font=self.title_font,
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="Modern beginner-friendly language workspace",
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(4, 0))

        nav = tk.Frame(self.sidebar, bg=COLORS["sidebar"], padx=16, pady=10)
        nav.pack(fill="x")
        for name in ("Editor", "Output", "Documentation", "Settings"):
            button = SidebarButton(nav, name, lambda panel=name: self.show_panel(panel))
            button.pack(fill="x", pady=4)
            self.nav_buttons[name] = button

        recent_card = self._create_card(self.sidebar, COLORS["panel"], padx=14, pady=14)
        recent_card.pack(fill="both", expand=True, padx=16, pady=(16, 16))

        tk.Label(
            recent_card,
            text="Recent Files",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=self.heading_font,
        ).pack(anchor="w")
        tk.Label(
            recent_card,
            text="Quick access to your Punch projects",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(4, 12))

        self.recent_list = tk.Listbox(
            recent_card,
            bg=COLORS["terminal"],
            fg=COLORS["text"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            relief="flat",
            selectbackground=COLORS["accent"],
            selectforeground=COLORS["text"],
            activestyle="none",
            font=("Segoe UI", 10),
        )
        self.recent_list.pack(fill="both", expand=True)
        self.recent_list.bind("<Double-Button-1>", self.open_recent)

    def _build_content(self):
        header = self._create_card(self.content, COLORS["panel"], padx=24, pady=22)
        header.pack(fill="x")

        header_text = tk.Frame(header, bg=COLORS["panel"])
        header_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            header_text,
            text="Build, run, and learn Punch in one workspace",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI Semibold", 18),
        ).pack(anchor="w")
        tk.Label(
            header_text,
            text="SaaS-style desktop IDE with language docs, scoped execution, and modern dark panels.",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(6, 0))

        chip = tk.Label(
            header,
            text="Punch Runtime vNext",
            bg=blend(COLORS["accent"], COLORS["panel"], 0.7),
            fg=COLORS["text"],
            font=("Segoe UI Semibold", 9),
            padx=14,
            pady=8,
        )
        chip.pack(side="right")

        self.page_container = tk.Frame(self.content, bg=COLORS["bg"])
        self.page_container.pack(fill="both", expand=True, pady=(18, 0))

        self.pages["Editor"] = self._build_editor_page(self.page_container)
        self.pages["Output"] = self._build_output_page(self.page_container)
        self.pages["Documentation"] = self._build_docs_page(self.page_container)
        self.pages["Settings"] = self._build_settings_page(self.page_container)

    def _build_editor_page(self, parent):
        page = tk.Frame(parent, bg=COLORS["bg"])

        action_bar = self._create_card(page, COLORS["panel"], padx=18, pady=16)
        action_bar.pack(fill="x")

        file_group = tk.Frame(action_bar, bg=COLORS["panel"])
        file_group.pack(side="left")
        GlowButton(file_group, "New", self.new_file, width=110, hover_color=blend(COLORS["panel_soft"], COLORS["accent"], 0.2)).pack(side="left", padx=(0, 10))
        GlowButton(file_group, "Open", self.open_file, width=110, hover_color=blend(COLORS["panel_soft"], COLORS["accent"], 0.25)).pack(side="left", padx=(0, 10))
        GlowButton(file_group, "Save", self.save_file, width=110, hover_color=blend(COLORS["panel_soft"], COLORS["accent"], 0.25)).pack(side="left")
        GlowButton(file_group, "Mini IDE", self.open_mini_editor, width=132, hover_color=blend(COLORS["panel_soft"], COLORS["accent_hover"], 0.28)).pack(side="left", padx=(10, 0))

        run_group = tk.Frame(action_bar, bg=COLORS["panel"])
        run_group.pack(side="right")
        GlowButton(run_group, "Clear", self.clear_terminal, width=110, hover_color=blend(COLORS["panel_soft"], COLORS["error"], 0.2)).pack(side="right")
        self.run_button = GlowButton(run_group, "Run", self.run_code, width=126, bg_color=blend(COLORS["accent"], COLORS["panel"], 0.2), hover_color=COLORS["accent_hover"], accent=True)
        self.run_button.pack(side="right", padx=(0, 10))

        workspace = tk.PanedWindow(page, bg=COLORS["bg"], bd=0, sashwidth=8, showhandle=False, orient="vertical")
        workspace.pack(fill="both", expand=True, pady=(18, 0))

        editor_card = self._create_card(workspace, COLORS["panel"], padx=18, pady=18)
        output_card = self._create_card(workspace, COLORS["panel"], padx=18, pady=18)
        workspace.add(editor_card, stretch="always")
        workspace.add(output_card, minsize=220)

        tk.Label(editor_card, text="Code Editor", bg=COLORS["panel"], fg=COLORS["text"], font=self.heading_font).pack(anchor="w")
        tk.Label(editor_card, text="Write Punch with syntax-aware highlighting and clean spacing.", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 12))

        self.editor_shell = tk.Frame(editor_card, bg=COLORS["border"], highlightthickness=1, highlightbackground=COLORS["border"], padx=1, pady=1)
        self.editor_shell.pack(fill="both", expand=True)
        editor_inner = tk.Frame(self.editor_shell, bg=COLORS["terminal"])
        editor_inner.pack(fill="both", expand=True)

        self.editor = scrolledtext.ScrolledText(
            editor_inner,
            bg=COLORS["terminal"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent_soft"],
            selectbackground=blend(COLORS["accent"], COLORS["bg"], 0.45),
            relief="flat",
            wrap="none",
            undo=True,
            padx=20,
            pady=18,
            font=self.editor_font,
            spacing1=2,
            spacing3=4,
        )
        self.editor.pack(fill="both", expand=True)
        self.editor.bind("<KeyRelease>", self.highlight_syntax)
        self.editor.bind("<FocusIn>", lambda _event: self._set_focus(self.editor_shell, True))
        self.editor.bind("<FocusOut>", lambda _event: self._set_focus(self.editor_shell, False))

        self._configure_editor_tags()

        tk.Label(output_card, text="Output Console", bg=COLORS["panel"], fg=COLORS["text"], font=self.heading_font).pack(anchor="w")
        tk.Label(output_card, text="Terminal-style runtime stream with highlighted errors and status updates.", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 12))
        self._create_output_widget(output_card, height=14)
        return page

    def _build_output_page(self, parent):
        page = tk.Frame(parent, bg=COLORS["bg"])
        output_card = self._create_card(page, COLORS["panel"], padx=20, pady=20)
        output_card.pack(fill="both", expand=True)
        tk.Label(output_card, text="Full Output", bg=COLORS["panel"], fg=COLORS["text"], font=self.heading_font).pack(anchor="w")
        tk.Label(output_card, text="Inspect execution logs, runtime errors, and API responses in a dedicated view.", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 14))
        self._create_output_widget(output_card, height=28)
        return page

    def _build_docs_page(self, parent):
        page = tk.Frame(parent, bg=COLORS["bg"])
        docs_card = self._create_card(page, COLORS["panel"], padx=20, pady=20)
        docs_card.pack(fill="both", expand=True)
        tk.Label(docs_card, text="Documentation", bg=COLORS["panel"], fg=COLORS["text"], font=self.heading_font).pack(anchor="w")
        tk.Label(docs_card, text="Syntax, examples, imports, HTTP usage, and beginner-friendly guidance.", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 14))

        docs = scrolledtext.ScrolledText(
            docs_card,
            bg=COLORS["terminal"],
            fg=COLORS["text"],
            relief="flat",
            wrap="word",
            padx=22,
            pady=20,
            font=("Segoe UI", 10),
            insertbackground=COLORS["text"],
        )
        docs.pack(fill="both", expand=True)
        docs.insert("1.0", self._documentation_text())
        docs.tag_config("title", font=("Segoe UI Semibold", 18), foreground=COLORS["text"])
        docs.tag_config("heading", font=("Segoe UI Semibold", 13), foreground=COLORS["accent_soft"])
        docs.tag_config("code", font=("Cascadia Code", 10), foreground="#B8C9FF", lmargin1=16, lmargin2=16, spacing1=6, spacing3=6)
        docs.tag_config("body", font=("Segoe UI", 10), foreground=COLORS["text"], spacing3=5)
        self._style_docs(docs)
        docs.configure(state="disabled")
        return page

    def _build_settings_page(self, parent):
        page = tk.Frame(parent, bg=COLORS["bg"])
        settings_card = self._create_card(page, COLORS["panel"], padx=20, pady=20)
        settings_card.pack(fill="both", expand=True)
        tk.Label(settings_card, text="Settings", bg=COLORS["panel"], fg=COLORS["text"], font=self.heading_font).pack(anchor="w")
        tk.Label(settings_card, text="Workspace behavior and editor assistance for Punch.", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 18))

        self._build_toggle(settings_card, "Enable syntax highlighting", self.syntax_enabled).pack(fill="x", pady=(0, 12))
        self._build_toggle(settings_card, "Clear output before each run", self.clear_on_run).pack(fill="x")

        notes = self._create_card(settings_card, COLORS["panel_alt"], padx=16, pady=16)
        notes.pack(fill="x", pady=(18, 0))
        tk.Label(notes, text="Runtime notes", bg=COLORS["panel_alt"], fg=COLORS["text"], font=("Segoe UI Semibold", 11)).pack(anchor="w")
        tk.Label(
            notes,
            text="HTTP features use the Python requests package. Importing local modules looks for .punch files beside the current file first.",
            bg=COLORS["panel_alt"],
            fg=COLORS["muted"],
            justify="left",
            wraplength=760,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(8, 0))
        return page

    def _build_status_bar(self):
        self.status_bar = tk.Frame(self.content, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"], padx=18, pady=10)
        self.status_bar.pack(fill="x", pady=(16, 0))
        self.status_label = tk.Label(self.status_bar, text="Ready", bg=COLORS["panel"], fg=COLORS["accent_soft"], font=("Segoe UI Semibold", 10))
        self.status_label.pack(side="left")
        self.file_label = tk.Label(self.status_bar, text="No file selected", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9))
        self.file_label.pack(side="right")

    def _build_toggle(self, parent, text, variable):
        shell = self._create_card(parent, COLORS["panel_alt"], padx=16, pady=14)
        check = tk.Checkbutton(
            shell,
            text=text,
            variable=variable,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_alt"],
            activeforeground=COLORS["text"],
            selectcolor=COLORS["panel_alt"],
            relief="flat",
            font=("Segoe UI", 10),
            highlightthickness=0,
            anchor="w",
        )
        check.pack(anchor="w")
        return shell

    def _create_card(self, parent, background, padx=0, pady=0):
        return tk.Frame(parent, bg=background, highlightthickness=1, highlightbackground=COLORS["border"], padx=padx, pady=pady)

    def _create_output_widget(self, parent, height):
        shell = tk.Frame(parent, bg=COLORS["border"], highlightthickness=1, highlightbackground=COLORS["border"], padx=1, pady=1)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=COLORS["terminal"])
        inner.pack(fill="both", expand=True)
        widget = scrolledtext.ScrolledText(
            inner,
            bg=COLORS["terminal"],
            fg=COLORS["terminal_text"],
            relief="flat",
            wrap="word",
            height=height,
            padx=18,
            pady=16,
            font=self.terminal_font,
            state="disabled",
            insertbackground=COLORS["text"],
        )
        widget.pack(fill="both", expand=True)
        widget.tag_config("info", foreground=COLORS["terminal_text"])
        widget.tag_config("success", foreground=COLORS["success"])
        widget.tag_config("error", foreground=COLORS["error"])
        widget.tag_config("system", foreground=COLORS["accent_soft"])
        self.output_widgets.append(widget)
        if self.output_history:
            self._render_output_history(widget)
        return widget

    def _render_output_history(self, widget):
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        for text, kind in self.output_history:
            widget.insert(tk.END, f"{text}\n", kind)
        widget.see(tk.END)
        widget.configure(state="disabled")

    def _load_logo(self, parent):
        candidate_paths = [
            os.path.join(os.path.dirname(__file__), "logo.png"),
            os.path.join(os.path.dirname(os.path.dirname(__file__)), "logo.png"),
        ]
        logo_path = next((path for path in candidate_paths if os.path.exists(path)), None)
        if logo_path:
            try:
                self.logo_image = tk.PhotoImage(file=logo_path)
                sample_x = max(1, self.logo_image.width() // 48)
                sample_y = max(1, self.logo_image.height() // 48)
                self.logo_image = self.logo_image.subsample(sample_x, sample_y)
                tk.Label(parent, image=self.logo_image, bg=COLORS["sidebar"]).pack(anchor="w")
                return
            except tk.TclError:
                pass

        fallback = tk.Canvas(parent, width=56, height=56, bg=COLORS["sidebar"], highlightthickness=0, bd=0)
        fallback.pack(anchor="w")
        fallback.create_oval(4, 4, 52, 52, fill=blend(COLORS["accent"], COLORS["panel"], 0.35), outline=COLORS["accent_soft"], width=2)
        fallback.create_text(28, 29, text="P", fill=COLORS["text"], font=("Segoe UI Semibold", 22))

    def _bind_shortcuts(self):
        self.root.bind("<Control-n>", self.new_file)
        self.root.bind("<Control-o>", self.open_file)
        self.root.bind("<Control-s>", self.save_file)
        self.root.bind("<F5>", self.run_code)

    def _set_focus(self, widget, focused):
        border = COLORS["border_active"] if focused else COLORS["border"]
        widget.configure(highlightbackground=border)

    def show_panel(self, name):
        for panel_name, page in self.pages.items():
            page.pack_forget()
            self.nav_buttons[panel_name].set_active(panel_name == name)
        self.pages[name].pack(fill="both", expand=True)

    def set_status(self, message, kind="ready"):
        colors = {
            "ready": COLORS["accent_soft"],
            "running": COLORS["warning"],
            "error": COLORS["error"],
            "success": COLORS["success"],
        }
        self.status_label.configure(text=message, fg=colors.get(kind, COLORS["text"]))

    def _show_editor_template(self):
        template = (
            "import math\n"
            "\n"
            "let nums = [1, 2, 3]\n"
            "let profile = {\"name\": \"Punch\", \"tier\": \"premium\"}\n"
            "\n"
            "func greet(name) {\n"
            "    return \"Hello ${name}\"\n"
            "}\n"
            "\n"
            "if nums[0] < 5 {\n"
            "    print(greet(profile.name))\n"
            "    print(math.sqrt(81))\n"
            "}\n"
        )
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", template)
        self.highlight_syntax()
        self.refresh_title()

    def open_mini_editor(self):
        mini_window = MiniEditorWindow(self, self.editor.get("1.0", tk.END))
        self.mini_windows.append(mini_window)
        mini_window.window.transient(self.root)
        mini_window.window.focus_set()

    def new_file(self, event=None):
        self.current_file = None
        self._show_editor_template()
        self.set_status("Ready", "ready")
        return "break"

    def open_file(self, event=None):
        file_path = filedialog.askopenfilename(
            defaultextension=".punch",
            filetypes=[("Punch Files", "*.punch"), ("All Files", "*.*")],
        )
        if not file_path:
            return "break"
        with open(file_path, "r", encoding="utf-8") as handle:
            self.editor.delete("1.0", tk.END)
            self.editor.insert("1.0", handle.read())
        self.current_file = file_path
        self.add_recent(file_path)
        self.highlight_syntax()
        self.refresh_title()
        self.set_status("File loaded", "success")
        return "break"

    def save_file(self, event=None):
        if not self.current_file:
            return self.save_file_as(event)
        with open(self.current_file, "w", encoding="utf-8") as handle:
            handle.write(self.editor.get("1.0", tk.END).rstrip() + "\n")
        self.add_recent(self.current_file)
        self.refresh_title()
        self.set_status("File saved", "success")
        return "break"

    def save_file_as(self, event=None):
        file_path = filedialog.asksaveasfilename(
            defaultextension=".punch",
            filetypes=[("Punch Files", "*.punch"), ("All Files", "*.*")],
        )
        if not file_path:
            return "break"
        self.current_file = file_path
        return self.save_file(event)

    def add_recent(self, file_path):
        if file_path in self.recent_files:
            self.recent_files.remove(file_path)
        self.recent_files.insert(0, file_path)
        self.recent_files = self.recent_files[:10]
        self.refresh_recent_files()

    def refresh_recent_files(self):
        self.recent_list.delete(0, tk.END)
        for path in self.recent_files:
            self.recent_list.insert(tk.END, os.path.basename(path))

    def open_recent(self, _event=None):
        selection = self.recent_list.curselection()
        if not selection:
            return
        path = self.recent_files[selection[0]]
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as handle:
                self.editor.delete("1.0", tk.END)
                self.editor.insert("1.0", handle.read())
            self.current_file = path
            self.highlight_syntax()
            self.refresh_title()
            self.set_status("Recent file loaded", "success")

    def refresh_title(self):
        file_name = os.path.basename(self.current_file) if self.current_file else "Untitled.punch"
        self.root.title(f"Punch IDE - {file_name}")
        self.file_label.configure(text=self.current_file or "No file selected")

    def append_output(self, text, kind="info"):
        self.output_history.append((text, kind))
        for widget in self.output_widgets:
            widget.configure(state="normal")
            widget.insert(tk.END, f"{text}\n", kind)
            widget.see(tk.END)
            widget.configure(state="disabled")

    def clear_terminal(self):
        self.output_history.clear()
        for widget in self.output_widgets:
            widget.configure(state="normal")
            widget.delete("1.0", tk.END)
            widget.configure(state="disabled")
        self.set_status("Console cleared", "ready")

    def run_code(self, event=None):
        if self.running:
            return "break"

        code = self.editor.get("1.0", tk.END)
        if self.clear_on_run.get():
            self.clear_terminal()
        self.running = True
        self.run_button.set_enabled(False)
        self.set_status("Running", "running")
        self._animate_loading()
        worker = threading.Thread(target=self._execute_code, args=(code,), daemon=True)
        worker.start()
        return "break"

    def _execute_code(self, code):
        try:
            self.execute_source(code, self._thread_output, self._working_directory())
            self.queue.put(("status", "Execution finished", "success"))
        except (PunchSyntaxError, PunchRuntimeError) as error:
            self.queue.put(("output", str(error), "error"))
            self.queue.put(("status", "Execution failed", "error"))
        except Exception as error:
            self.queue.put(("output", f"❌ Internal Error\n   {error}", "error"))
            self.queue.put(("status", "Execution failed", "error"))
        finally:
            self.queue.put(("done", None, None))

    def _thread_output(self, message, kind="info"):
        self.queue.put(("output", message, kind))

    def _working_directory(self):
        if self.current_file:
            return os.path.dirname(self.current_file)
        return os.path.dirname(__file__)

    def execute_source(self, code, output_handler, working_directory):
        lexer = Lexer(code)
        tokens = lexer.tokenize()
        parser = Parser(tokens)
        ast = parser.parse()
        interpreter = Interpreter(
            output_handler=output_handler,
            current_dir=working_directory,
            module_search_paths=[os.path.dirname(__file__), working_directory],
        )
        interpreter.run(ast)

    def _poll_queue(self):
        try:
            while True:
                event_type, payload, kind = self.queue.get_nowait()
                if event_type == "output":
                    self.append_output(payload, kind)
                elif event_type == "status":
                    self.set_status(payload, kind)
                elif event_type == "done":
                    self.running = False
                    self.run_button.set_enabled(True)
        except queue.Empty:
            pass
        self.root.after(50, self._poll_queue)

    def _animate_loading(self):
        if not self.running:
            return
        dots = "." * ((self.loading_tick % 3) + 1)
        self.status_label.configure(text=f"Running{dots}", fg=COLORS["warning"])
        self.loading_tick += 1
        self.root.after(260, self._animate_loading)

    def _configure_editor_tags(self, widget=None):
        widget = widget or self.editor
        widget.tag_config("keyword", foreground="#7CB8FF")
        widget.tag_config("function", foreground="#A78BFA")
        widget.tag_config("string", foreground="#F9A8D4")
        widget.tag_config("number", foreground="#86EFAC")
        widget.tag_config("comment", foreground="#6B7E9E")
        widget.tag_config("operator", foreground="#93C5FD")
        widget.tag_config("bracket", foreground="#67E8F9")

    def _apply_syntax_highlighting(self, widget, enabled=True):
        tags = ("keyword", "function", "string", "number", "comment", "operator", "bracket")
        if not enabled:
            for tag in tags:
                widget.tag_remove(tag, "1.0", tk.END)
            return

        code = widget.get("1.0", tk.END)
        for tag in tags:
            widget.tag_remove(tag, "1.0", tk.END)

        patterns = [
            ("comment", r"#.*|//.*"),
            ("string", r'"[^"\\]*(?:\\.[^"\\]*)*"|\'[^\'\\]*(?:\\.[^\'\\]*)*\''),
            ("number", r"\b\d+(?:\.\d+)?\b"),
            ("operator", r"==|!=|<=|>=|\*\*|[+\-*/%=<>]"),
            ("bracket", r"[\[\]{}()]"),
        ]

        for tag, pattern in patterns:
            for match in re.finditer(pattern, code):
                widget.tag_add(tag, f"1.0+{match.start()}c", f"1.0+{match.end()}c")

        for match in re.finditer(r"\b[A-Za-z_][A-Za-z0-9_]*\b", code):
            word = match.group(0)
            tag = None
            if word in self.KEYWORDS:
                tag = "keyword"
            elif word in self.FUNCTIONS:
                tag = "function"
            if tag:
                widget.tag_add(tag, f"1.0+{match.start()}c", f"1.0+{match.end()}c")

    def highlight_syntax(self, event=None):
        self._apply_syntax_highlighting(self.editor, self.syntax_enabled.get())

    def _documentation_text(self):
        return (
            "Punch Documentation\n\n"
            "Getting Started\n"
            "Punch is designed to feel like Python with fewer sharp edges. Blocks use braces, variables are dynamic, and built-in modules cover common tasks.\n\n"
            "Variables and Control Flow\n"
            "let score = 10\n"
            "if score > 5 {\n"
            "    print(\"big\")\n"
            "} else {\n"
            "    print(\"small\")\n"
            "}\n\n"
            "Lists and Dictionaries\n"
            "let nums = [1, 2, 3]\n"
            "let user = {\"name\": \"Punch\", \"mode\": \"premium\"}\n"
            "print(nums[0])\n"
            "print(user.name)\n\n"
            "Functions and Classes\n"
            "func greet(name) {\n"
            "    return \"Hello ${name}\"\n"
            "}\n\n"
            "class Person {\n"
            "    func init(name) {\n"
            "        self.name = name\n"
            "    }\n"
            "\n"
            "    func speak() {\n"
            "        return \"Hi ${self.name}\"\n"
            "    }\n"
            "}\n\n"
            "Built-in Modules\n"
            "import math\n"
            "import time\n"
            "import file\n"
            "import system\n\n"
            "print(math.sqrt(144))\n"
            "print(time.timestamp())\n"
            "file.write(\"notes.txt\", \"hello\")\n"
            "print(file.read(\"notes.txt\"))\n"
            "print(system.run(\"echo hello\").stdout)\n\n"
            "HTTP API Support\n"
            "import http\n"
            "let res = http.get(\"https://api.example.com\")\n"
            "print(res.status)\n"
            "print(res.json)\n"
            "let created = http.post(\"https://api.example.com\", {\"name\": \"Punch\"})\n\n"
            "Modules\n"
            "import utils\n"
            "print(utils.greet(\"world\"))\n"
            "Punch looks for utils.punch next to the active file first.\n\n"
            "Errors\n"
            "Friendly syntax and runtime errors include line numbers and fix suggestions where possible.\n"
        )

    def _style_docs(self, widget):
        content = widget.get("1.0", tk.END)
        headings = [
            "Punch Documentation",
            "Getting Started",
            "Variables and Control Flow",
            "Lists and Dictionaries",
            "Functions and Classes",
            "Built-in Modules",
            "HTTP API Support",
            "Modules",
            "Errors",
        ]
        for heading in headings:
            start = widget.search(heading, "1.0", tk.END)
            if start:
                end = f"{start}+{len(heading)}c"
                widget.tag_add("title" if heading == "Punch Documentation" else "heading", start, end)

        for match in re.finditer(r"(?m)^(let|if|}|else|func|class|import|print|file\.write|return|self\.|    func|    print|    return).*$", content):
            widget.tag_add("code", f"1.0+{match.start()}c", f"1.0+{match.end()}c")

        widget.tag_add("body", "1.0", tk.END)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    PunchIDE().run()

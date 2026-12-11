"""
Graphical user interface for the Smart Campus AI Help Desk (Tkinter).

Screen layout
    Left   : request form (request-type chips, dropdowns, sliders, example scenarios)
    Right  : tabs
        Dashboard : animated module pipeline, result cards, clickable campus map
        Schedule  : CSP timetable (rooms x slots) with a slot-count selector
        History   : every request of this session (double-click to reload it)
        Tests     : runs test_smart_campus.py and shows pass/fail per test

All decisions are made by the AI modules through process_callback. This file only
draws widgets; the testable logic lives in gui_logic.py.
"""
import time
import tkinter as tk
from tkinter import ttk

import csp
import gui_logic as logic
import search

C = logic.COLORS
FONT_FAMILY = "Segoe UI"
STEP_MS = 260            # time each pipeline box stays "active"
ROUTE_STEP_MS = 170      # time between route segments being drawn
MAP_MARGIN = 62
LEVEL_COLORS = ["#82e657", "#cfe84a", "#ffc338", "#ff8a4c", "#ff5c72"]   # lime -> gold -> coral
NO_GROUP_TEXT = "(none)"


def make_font(size, weight="normal"):
    """Returns a Tk font tuple using the GUI font family."""
    return (FONT_FAMILY, size, weight)


def pretty(text):
    """Turns Main_Gate or Full_Service_Request into 'Main Gate' / 'Full Service Request'."""
    return str(text).replace("_", " ")


def rounded_rectangle(canvas, x1, y1, x2, y2, radius, **options):
    """Draws a rounded rectangle on a canvas using a smoothed polygon."""
    points = [
        x1 + radius, y1, x1 + radius, y1, x2 - radius, y1, x2 - radius, y1,
        x2, y1, x2, y1 + radius, x2, y1 + radius, x2, y2 - radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x2 - radius, y2,
        x1 + radius, y2, x1 + radius, y2, x1, y2, x1, y2 - radius,
        x1, y2 - radius, x1, y1 + radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **options)


# ---------------------------------------------------------------------------
# Small reusable widgets
# ---------------------------------------------------------------------------
class FlatButton(tk.Label):
    """
    A flat coloured button with hover and press effects.
    (A Label is used because native buttons ignore colours on some systems.)
    """

    def __init__(self, parent, text, command, bg, hover_bg, fg="#ffffff",
                 font=None, padx=16, pady=9):
        """Creates the button and wires up the hover / click events."""
        super().__init__(parent, text=text, bg=bg, fg=fg, padx=padx, pady=pady,
                         font=font or make_font(10, "bold"), cursor="hand2")
        self.command = command
        self.normal_bg = bg
        self.hover_bg = hover_bg
        self.enabled = True
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<ButtonRelease-1>", self.on_release)

    def on_enter(self, event=None):
        """Lightens the button while the mouse is over it."""
        if self.enabled:
            self.configure(bg=self.hover_bg)

    def on_leave(self, event=None):
        """Restores the normal colour when the mouse leaves."""
        self.configure(bg=self.normal_bg)

    def on_release(self, event=None):
        """Runs the command when the button is clicked (not when the mouse was dragged away)."""
        inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        if self.enabled and inside and self.command is not None:
            self.command()

    def set_colors(self, bg, hover_bg, fg="#ffffff"):
        """Changes the button colours (used for selected / unselected chips)."""
        self.normal_bg = bg
        self.hover_bg = hover_bg
        self.configure(bg=bg, fg=fg)


class ResultCard(tk.Frame):
    """
    One result box (Priority, Eligibility, Room and Slot, Route, Explanation)
    with a coloured strip on the left that shows its state.
    """

    STATE_COLORS = {
        "idle": C["border"], "pending": C["accent"], "na": C["border"],
        "ok": C["ok"], "bad": C["bad"], "warn": C["warn"],
    }

    def __init__(self, parent, title, value_size=15, value_weight="bold"):
        """Builds the card with a title, a big value line and a detail line."""
        super().__init__(parent, bg=C["card"], highlightbackground=C["border"],
                         highlightthickness=1)
        self.strip = tk.Frame(self, width=5, bg=C["border"])
        self.strip.pack(side="left", fill="y")
        body = tk.Frame(self, bg=C["card"])
        body.pack(side="left", fill="both", expand=True, padx=12, pady=8)
        self.title_label = tk.Label(body, text=title.upper(), bg=C["card"], fg=C["muted"],
                                    font=make_font(8, "bold"), anchor="w")
        self.title_label.pack(fill="x")
        self.value_label = tk.Label(body, text="-", bg=C["card"], fg=C["muted"],
                                    font=make_font(value_size, value_weight), anchor="w",
                                    justify="left")
        self.value_label.pack(fill="x")
        self.detail_label = tk.Label(body, text="", bg=C["card"], fg=C["muted"],
                                     font=make_font(9), anchor="w", justify="left")
        self.detail_label.pack(fill="x")
        body.bind("<Configure>", self.on_resize)

    def on_resize(self, event):
        """Keeps long text wrapped inside the card when the window is resized."""
        wrap = max(event.width - 8, 80)
        self.value_label.configure(wraplength=wrap)
        self.detail_label.configure(wraplength=wrap)

    def set(self, state, value, detail="", color=None):
        """
        Shows a state: idle, pending, na (not used), ok, bad or warn.
        'color' overrides the colour of the value text (used for priorities).
        """
        strip_color = color or self.STATE_COLORS.get(state, C["border"])
        if state in ("idle", "na"):
            value_color = C["muted"]
        elif state == "pending":
            value_color = C["accent_hover"]
        else:
            value_color = color or self.STATE_COLORS[state]
        self.strip.configure(bg=strip_color)
        self.value_label.configure(text=value, fg=value_color)
        self.detail_label.configure(text=detail)


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class SmartCampusApp:
    """The whole window: builds every widget and reacts to the user."""

    def __init__(self, window, process_callback):
        """Creates the window, styles, form and tabs, then loads a first example."""
        self.window = window
        self.process_callback = process_callback

        self.field_vars = {}
        self.field_widgets = {}
        self.field_labels = {}
        self.field_values_labels = {}
        self.history_requests = {}
        self.history_counter = 0

        self.animation_job = None
        self.route_job = None
        self.node_states = {}
        self.final_states = {}
        self.animation_queue = []
        self.active_node = None
        self.pending_detail = None
        self.pending_raw = None

        self.current_path = []
        self.route_progress = 0
        self.hover_location = None
        self.pick_source_next = True

        self.schedule_slots = 4
        self.schedule_result = None
        self.requested_group = None
        self.selected_group = None
        self.schedule_cells = []

        self.configure_window()
        self.configure_styles()
        self.build_header()
        self.build_status_bar()
        self.build_body()
        self.window.bind("<Return>", lambda event: self.submit())
        self.window.bind("<Control-l>", lambda event: self.clear_form())

        self.select_request_type("Full_Service_Request")
        self.load_scenario(0)
        self.reset_dashboard()
        self.refresh_schedule()
        self.set_status("Ready. Fill in the form and press Submit (or pick an example).", C["muted"])

    # ----- window and styles ------------------------------------------------
    def configure_window(self):
        """Sets the window title, size (fitted to the screen) and background."""
        self.window.title("Smart Campus AI Help Desk")
        width = min(1380, self.window.winfo_screenwidth() - 40)
        height = min(880, self.window.winfo_screenheight() - 90)
        self.window.geometry(str(width) + "x" + str(height) + "+20+20")
        self.window.minsize(1080, 640)
        self.window.configure(bg=C["bg"])
        self.window.lift()
        self.window.attributes("-topmost", True)
        self.window.after(400, lambda: self.window.attributes("-topmost", False))

    def configure_styles(self):
        """Configures the dark ttk theme for combo boxes, tabs, tables and scrollbars."""
        style = ttk.Style()
        style.theme_use("clam")
        self.window.option_add("*TCombobox*Listbox.background", C["card"])
        self.window.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.window.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
        self.window.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

        style.configure("TCombobox", fieldbackground=C["card"], background=C["card_hover"],
                        foreground=C["text"], arrowcolor=C["text"], bordercolor=C["border"],
                        lightcolor=C["border"], darkcolor=C["border"], padding=5,
                        selectbackground=C["card"], selectforeground=C["text"])
        style.map("TCombobox",
                  fieldbackground=[("disabled", C["panel"]), ("readonly", C["card"])],
                  foreground=[("disabled", C["border"])],
                  arrowcolor=[("disabled", C["border"])],
                  bordercolor=[("focus", C["accent"])],
                  selectbackground=[("readonly", C["card"])],
                  selectforeground=[("readonly", C["text"])])
        style.configure("Error.TCombobox", fieldbackground=C["bad_bg"], bordercolor=C["bad"],
                        lightcolor=C["bad"], darkcolor=C["bad"], foreground=C["text"])
        style.map("Error.TCombobox", fieldbackground=[("readonly", C["bad_bg"])],
                  selectbackground=[("readonly", C["bad_bg"])])

        style.configure("TNotebook", background=C["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=C["panel"], foreground=C["muted"],
                        padding=(22, 10), font=make_font(10, "bold"), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", C["accent"]), ("active", C["card_hover"])],
                  foreground=[("selected", "#ffffff"), ("active", C["text"])])

        style.configure("Treeview", background=C["card"], fieldbackground=C["card"],
                        foreground=C["text"], rowheight=28, borderwidth=0, font=make_font(10))
        style.configure("Treeview.Heading", background=C["panel"], foreground=C["text"],
                        font=make_font(10, "bold"), relief="flat", padding=6)
        style.map("Treeview", background=[("selected", C["accent"])],
                  foreground=[("selected", "#ffffff")])
        style.map("Treeview.Heading", background=[("active", C["card_hover"])])
        style.configure("Vertical.TScrollbar", background=C["card_hover"],
                        troughcolor=C["panel"], bordercolor=C["panel"],
                        arrowcolor=C["muted"], lightcolor=C["card_hover"],
                        darkcolor=C["card_hover"])

    # ----- header, status bar, body ------------------------------------------
    def build_header(self):
        """Builds the title bar with the ANN accuracy badge."""
        header = tk.Frame(self.window, bg=C["panel"])
        header.pack(fill="x")
        strip = tk.Frame(header, bg=C["panel"])
        strip.pack(fill="x")
        for strip_color in (C["accent"], C["warn"], C["ok"]):      # violet, gold, lime
            tk.Frame(strip, bg=strip_color, height=4).pack(side="left", fill="x", expand=True)
        inner = tk.Frame(header, bg=C["panel"])
        inner.pack(fill="x", padx=18, pady=10)
        title_box = tk.Frame(inner, bg=C["panel"])
        title_box.pack(side="left")
        tk.Label(title_box, text="Smart Campus AI Help Desk", bg=C["panel"], fg=C["text"],
                 font=make_font(18, "bold")).pack(anchor="w")
        tk.Label(title_box,
                 text="Input  >  Router  >  ANN  >  Logic / KB  >  CSP  >  Search  >  Response",
                 bg=C["panel"], fg=C["muted"], font=make_font(9)).pack(anchor="w")

        accuracy = logic.load_model_info()
        if accuracy:
            badge_text = ("ANN test accuracy   MLP " + format(accuracy["mlp_test"], ".0%") +
                          "   |   Perceptron " + format(accuracy["perceptron_test"], ".0%"))
        else:
            badge_text = "ANN weights not found yet (they are trained on first use)"
        tk.Label(inner, text=badge_text, bg=C["card"], fg=C["info"], padx=14, pady=7,
                 font=make_font(9, "bold")).pack(side="right")

    def build_status_bar(self):
        """Builds the bottom bar that shows the latest message."""
        bar = tk.Frame(self.window, bg=C["panel"])
        bar.pack(side="bottom", fill="x")
        self.status_dot = tk.Label(bar, text="●", bg=C["panel"], fg=C["muted"],
                                   font=make_font(10))
        self.status_dot.pack(side="left", padx=(14, 4), pady=6)
        self.status_label = tk.Label(bar, text="", bg=C["panel"], fg=C["muted"],
                                     font=make_font(9), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        tk.Label(bar, text="Enter = Submit    Ctrl+L = Clear", bg=C["panel"], fg=C["border"],
                 font=make_font(9)).pack(side="right", padx=14)

    def set_status(self, message, color):
        """Shows a message in the status bar with a coloured dot."""
        self.status_label.configure(text=message, fg=color)
        self.status_dot.configure(fg=color)

    def build_body(self):
        """Builds the left form panel and the right notebook."""
        body = tk.Frame(self.window, bg=C["bg"])
        body.pack(fill="both", expand=True)
        left = tk.Frame(body, bg=C["panel"], width=410)
        left.pack(side="left", fill="y", padx=(10, 6), pady=10)
        left.pack_propagate(False)
        self.build_form(left)

        right = tk.Frame(body, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill="both", expand=True)
        self.dashboard_tab = tk.Frame(self.notebook, bg=C["bg"])
        self.schedule_tab = tk.Frame(self.notebook, bg=C["bg"])
        self.history_tab = tk.Frame(self.notebook, bg=C["bg"])
        self.tests_tab = tk.Frame(self.notebook, bg=C["bg"])
        self.notebook.add(self.dashboard_tab, text="Dashboard")
        self.notebook.add(self.schedule_tab, text="Schedule")
        self.notebook.add(self.history_tab, text="History")
        self.notebook.add(self.tests_tab, text="Tests")
        self.build_dashboard(self.dashboard_tab)
        self.build_schedule_tab(self.schedule_tab)
        self.build_history_tab(self.history_tab)
        self.build_tests_tab(self.tests_tab)

    # ----- request form ------------------------------------------------------
    def build_form(self, parent):
        """Builds the request form: type chips, dropdowns, sliders and buttons."""
        pad = tk.Frame(parent, bg=C["panel"])
        pad.pack(fill="both", expand=True, padx=16, pady=12)

        # The footer is packed first so Submit / Clear stay visible on small screens.
        footer = tk.Frame(pad, bg=C["panel"])
        footer.pack(side="bottom", fill="x")
        self.error_holder = tk.Frame(footer, bg=C["panel"])
        self.error_holder.pack(fill="x")
        self.error_label = tk.Label(self.error_holder, text="", bg=C["bad_bg"], fg=C["bad_text"],
                                    font=make_font(9, "bold"), anchor="w", justify="left",
                                    wraplength=360, padx=10, pady=6)
        buttons = tk.Frame(footer, bg=C["panel"])
        buttons.pack(fill="x", pady=(0, 10), side="bottom")
        self.submit_button = FlatButton(buttons, "Submit request", self.submit,
                                        C["accent"], C["accent_hover"],
                                        font=make_font(11, "bold"), pady=11)
        self.submit_button.pack(side="left", fill="x", expand=True)
        FlatButton(buttons, "Clear", self.clear_form, C["card"], C["card_hover"],
                   fg=C["text"], pady=11).pack(side="left", padx=(8, 0))
        example_box = tk.Frame(footer, bg=C["panel"])
        example_box.pack(fill="x", side="bottom", pady=(8, 10))
        tk.Label(example_box, text="Load an example (runs immediately)", bg=C["panel"],
                 fg=C["muted"], font=make_font(9, "bold")).pack(anchor="w")
        self.example_var = tk.StringVar(value="")
        example_names = [scenario["name"] for scenario in logic.SCENARIOS]
        self.example_box = ttk.Combobox(example_box, values=example_names, state="readonly",
                                        textvariable=self.example_var, font=make_font(10))
        self.example_box.pack(fill="x", pady=(2, 0))
        self.example_box.bind("<<ComboboxSelected>>", self.on_example_selected)

        tk.Label(pad, text="NEW REQUEST", bg=C["panel"], fg=C["muted"],
                 font=make_font(9, "bold")).pack(anchor="w")
        self.type_chips = {}
        for request_type in logic.REQUEST_TYPE_INFO:
            chip = FlatButton(pad, pretty(request_type),
                              lambda value=request_type: self.select_request_type(value),
                              C["card"], C["card_hover"], fg=C["text"],
                              font=make_font(10, "bold"), padx=12, pady=4)
            chip.configure(anchor="w")
            chip.pack(fill="x", pady=2)
            self.type_chips[request_type] = chip
        self.type_info_label = tk.Label(pad, text="", bg=C["panel"], fg=C["info"],
                                        font=make_font(9), anchor="w", justify="left",
                                        wraplength=370)
        self.type_info_label.pack(fill="x", pady=(4, 8))
        self.request_type = "Full_Service_Request"

        grid = tk.Frame(pad, bg=C["panel"])
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="cols")
        grid.columnconfigure(1, weight=1, uniform="cols")
        self.add_combo(grid, "user_name", 0, 0, logic.KNOWN_USERS, editable=True)
        self.add_combo(grid, "role", 0, 1, ["Student", "Instructor", "Staff"])
        self.add_combo(grid, "course", 1, 0, logic.KNOWN_COURSES, editable=True)
        self.add_combo(grid, "group", 1, 1, [NO_GROUP_TEXT] + csp.GROUPS)
        places = list(search.COORDINATES)
        self.add_combo(grid, "source", 2, 0, places)
        self.add_combo(grid, "destination", 2, 1, places)
        self.field_widgets["source"].bind("<<ComboboxSelected>>", self.on_place_selected, add="+")
        self.field_widgets["destination"].bind("<<ComboboxSelected>>", self.on_place_selected, add="+")

        sliders = tk.Frame(pad, bg=C["panel"])
        sliders.pack(fill="x", pady=(4, 0))
        for name in ("severity", "time_sensitivity", "crowd_level"):
            self.add_slider(sliders, name)

    def add_combo(self, parent, name, row, column, values, editable=False):
        """Adds a labelled drop-down list (editable or read-only) to the form grid."""
        cell = tk.Frame(parent, bg=C["panel"])
        cell.grid(row=row, column=column, sticky="ew", padx=(0, 8) if column == 0 else (0, 0),
                  pady=(0, 8))
        label = tk.Label(cell, text=logic.FIELD_LABELS[name], bg=C["panel"], fg=C["muted"],
                         font=make_font(9, "bold"), anchor="w")
        label.pack(fill="x")
        variable = tk.StringVar(value="")
        combo = ttk.Combobox(cell, values=values, textvariable=variable, width=14,
                             state="normal" if editable else "readonly", font=make_font(10))
        combo.pack(fill="x", pady=(2, 0))
        combo.bind("<<ComboboxSelected>>", lambda event, field=name: self.clear_field_error(field), add="+")
        combo.bind("<KeyRelease>", lambda event, field=name: self.clear_field_error(field))
        self.field_vars[name] = variable
        self.field_widgets[name] = combo
        self.field_labels[name] = label

    def add_slider(self, parent, name):
        """Adds a 1-5 slider with a coloured value badge to the form."""
        row = tk.Frame(parent, bg=C["panel"])
        row.pack(fill="x", pady=1)
        label = tk.Label(row, text=logic.FIELD_LABELS[name], bg=C["panel"], fg=C["muted"],
                         font=make_font(9, "bold"), width=15, anchor="w")
        label.pack(side="left")
        variable = tk.IntVar(value=3)
        value_label = tk.Label(row, text="3", bg=C["panel"], fg=LEVEL_COLORS[2], width=2,
                               font=make_font(12, "bold"))
        value_label.pack(side="right")
        self.field_vars[name] = variable
        self.field_labels[name] = label
        self.field_values_labels[name] = value_label
        scale = tk.Scale(row, from_=1, to=5, orient="horizontal", variable=variable,
                         showvalue=False, resolution=1, bg=C["panel"], troughcolor=C["card"],
                         highlightthickness=0, bd=0, sliderlength=20, activebackground=C["accent"],
                         command=lambda value, field=name: self.on_slider_moved(field))
        scale.pack(side="left", fill="x", expand=True)
        self.field_widgets[name] = scale

    def on_slider_moved(self, name):
        """Updates the number badge (and its colour) when a slider moves."""
        value = self.field_vars[name].get()
        self.field_values_labels[name].configure(text=str(value), fg=LEVEL_COLORS[value - 1])

    def select_request_type(self, request_type):
        """
        Selects a request type chip, shows its description and dims the form
        fields that this request type does not use.
        """
        self.request_type = request_type
        for name, chip in self.type_chips.items():
            if name == request_type:
                chip.set_colors(C["accent"], C["accent_hover"], "#ffffff")
            else:
                chip.set_colors(C["card"], C["card_hover"], C["text"])
        self.type_info_label.configure(text=logic.REQUEST_TYPE_INFO[request_type])
        active = logic.get_active_fields(request_type)
        for name, widget in self.field_widgets.items():
            is_active = name in active
            self.field_labels[name].configure(fg=C["muted"] if is_active else C["border"])
            if isinstance(widget, tk.Scale):
                widget.configure(state="normal" if is_active else "disabled")
            elif is_active:
                widget.state(["!disabled"])
            else:
                widget.state(["disabled"])
        self.hide_error()

    def get_field(self, name):
        """Returns the current text of a form field ('(none)' group becomes empty)."""
        value = str(self.field_vars[name].get())
        if name == "group" and value == NO_GROUP_TEXT:
            return ""
        return value

    def set_field(self, name, value):
        """Sets a form field (empty group is shown as '(none)')."""
        if name == "group" and value == "":
            value = NO_GROUP_TEXT
        if name in ("severity", "time_sensitivity", "crowd_level"):
            self.field_vars[name].set(int(value))
            self.on_slider_moved(name)
        else:
            self.field_vars[name].set(value)

    def get_raw_request(self):
        """Collects every form field into the raw request dictionary."""
        raw_request = {"request_type": self.request_type}
        for name in self.field_vars:
            raw_request[name] = self.get_field(name)
        return raw_request

    def load_values(self, values):
        """Fills the whole form from a dictionary of field values."""
        self.select_request_type(values.get("request_type", self.request_type))
        for name in self.field_vars:
            if name in values:
                self.set_field(name, values[name])
        self.draw_map()

    def load_scenario(self, index):
        """Loads one of the built-in example scenarios into the form."""
        self.load_values(logic.SCENARIOS[index]["values"])

    def on_example_selected(self, event=None):
        """Loads the example chosen in the drop-down and runs it right away."""
        names = [scenario["name"] for scenario in logic.SCENARIOS]
        chosen = self.example_var.get()
        if chosen in names:
            self.load_scenario(names.index(chosen))
            self.submit()

    def on_place_selected(self, event=None):
        """Redraws the map when a source or destination is picked in the form."""
        self.draw_map()

    def clear_form(self):
        """Empties the form, the error message and the dashboard."""
        self.load_values({"user_name": "", "role": "", "course": "", "group": "G1",
                          "source": "", "destination": "", "severity": "3",
                          "time_sensitivity": "3", "crowd_level": "3"})
        self.example_var.set("")
        self.clear_all_field_errors()
        self.hide_error()
        self.cancel_animation()
        self.requested_group = None
        self.reset_dashboard()
        self.refresh_schedule()
        self.set_status("Form cleared.", C["muted"])

    def show_error(self, message, field=None):
        """Shows a red message in the form and highlights the faulty field."""
        self.error_label.configure(text=message)
        self.error_label.pack(fill="x", pady=(0, 8))
        self.clear_all_field_errors()
        if field in self.field_widgets and not isinstance(self.field_widgets[field], tk.Scale):
            self.field_widgets[field].configure(style="Error.TCombobox")

    def hide_error(self):
        """Hides the red message box."""
        self.error_label.pack_forget()

    def clear_field_error(self, name):
        """Removes the red highlight from one field once the user edits it."""
        widget = self.field_widgets.get(name)
        if widget is not None and not isinstance(widget, tk.Scale):
            widget.configure(style="TCombobox")

    def clear_all_field_errors(self):
        """Removes the red highlight from every field."""
        for name in self.field_widgets:
            self.clear_field_error(name)

    # ----- dashboard ---------------------------------------------------------
    def build_dashboard(self, tab):
        """Builds the pipeline strip, the result cards and the campus map."""
        self.pipeline_canvas = tk.Canvas(tab, height=108, bg=C["panel"], highlightthickness=0)
        self.pipeline_canvas.pack(fill="x", pady=(10, 8))
        self.pipeline_canvas.bind("<Configure>", lambda event: self.draw_pipeline())

        lower = tk.Frame(tab, bg=C["bg"])
        lower.pack(fill="both", expand=True)
        cards = tk.Frame(lower, bg=C["bg"], width=390)
        cards.pack(side="left", fill="y", padx=(0, 10))
        cards.pack_propagate(False)

        top_row = tk.Frame(cards, bg=C["bg"])
        top_row.pack(fill="x")
        self.priority_card = ResultCard(top_row, "ANN priority", value_size=18)
        self.priority_card.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.assignment_card = ResultCard(top_row, "CSP room and slot", value_size=13)
        self.assignment_card.pack(side="left", fill="both", expand=True)
        self.eligibility_card = ResultCard(cards, "Logic / KB decision", value_size=18)
        self.eligibility_card.pack(fill="x", pady=6)
        self.route_card = ResultCard(cards, "Search route", value_size=11)
        self.route_card.pack(fill="x")
        self.explanation_card = ResultCard(cards, "Explanation", value_size=10, value_weight="normal")
        self.explanation_card.pack(fill="both", expand=True, pady=(6, 0))

        map_frame = tk.Frame(lower, bg=C["card"], highlightbackground=C["border"],
                             highlightthickness=1)
        map_frame.pack(side="left", fill="both", expand=True)
        self.map_canvas = tk.Canvas(map_frame, bg=C["card"], highlightthickness=0)
        self.map_canvas.pack(fill="both", expand=True)
        self.map_canvas.bind("<Configure>", lambda event: self.draw_map())
        self.map_canvas.bind("<Motion>", self.on_map_motion)
        self.map_canvas.bind("<Leave>", self.on_map_leave)
        self.map_canvas.bind("<Button-1>", self.on_map_click)

    def reset_dashboard(self):
        """Puts every dashboard widget back into its empty state."""
        self.node_states = {name: "pending" for name, _ in logic.PIPELINE_NODES}
        self.current_path = []
        self.route_progress = 0
        self.priority_card.set("idle", "-", "Waiting for a request")
        self.eligibility_card.set("idle", "-", "Waiting for a request")
        self.assignment_card.set("idle", "-", "Waiting for a request")
        self.route_card.set("idle", "-", "Waiting for a request")
        self.explanation_card.set("idle", "Submit a request to see the result.",
                                  "Pick an example on the left to try the system quickly.")
        self.draw_pipeline()
        self.draw_map()

    # ----- pipeline strip ----------------------------------------------------
    def draw_pipeline(self):
        """Draws the seven module boxes and arrows in their current states."""
        canvas = self.pipeline_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 700)
        count = len(logic.PIPELINE_NODES)
        gap = 22
        margin = 14
        box_width = (width - 2 * margin - gap * (count - 1)) / count
        top, bottom = 16, 72
        captions = {"pending": "waiting", "active": "running...", "done": "done",
                    "skipped": "not used", "failed": "stopped here"}
        previous_state = None
        for index, (name, label) in enumerate(logic.PIPELINE_NODES):
            state = self.node_states.get(name, "pending")
            left = margin + index * (box_width + gap)
            right = left + box_width
            if index > 0:
                arrow_color = C["ok"] if (state == "done" and previous_state == "done") else C["border"]
                canvas.create_line(left - gap + 3, (top + bottom) / 2, left - 3, (top + bottom) / 2,
                                   fill=arrow_color, width=2, arrow=tk.LAST)
            fill = logic.NODE_STATE_COLORS[state]
            outline = C["accent_hover"] if state == "active" else (
                C["border"] if state in ("skipped", "pending") else fill)
            box_options = {"fill": fill, "outline": outline, "width": 2}
            if state == "skipped":
                box_options["dash"] = (4, 3)
            rounded_rectangle(canvas, left, top, right, bottom, 12, **box_options)
            text_color = C["muted"] if state in ("skipped", "pending") else "#ffffff"
            canvas.create_text((left + right) / 2, (top + bottom) / 2, text=label,
                               fill=text_color, font=make_font(9, "bold"), justify="center")
            caption_color = {"done": C["ok"], "failed": C["bad"], "active": C["accent_hover"]}.get(
                state, C["muted"])
            canvas.create_text((left + right) / 2, bottom + 16, text=captions[state],
                               fill=caption_color, font=make_font(8))
            previous_state = state

    def cancel_animation(self):
        """Stops any running pipeline or route animation."""
        if self.animation_job is not None:
            self.window.after_cancel(self.animation_job)
            self.animation_job = None
        if self.route_job is not None:
            self.window.after_cancel(self.route_job)
            self.route_job = None

    def start_animation(self, detail, raw_request):
        """
        Starts the step-by-step pipeline animation. Each module's result card is
        revealed at the moment its box finishes.
        """
        self.cancel_animation()
        pipeline = detail["pipeline"]
        self.final_states = logic.get_node_states(pipeline, detail["executed"], detail["failed_at"])
        order = logic.get_animation_order(detail["executed"])
        self.node_states = {}
        for name, _ in logic.PIPELINE_NODES:
            self.node_states[name] = "skipped" if self.final_states[name] == "skipped" else "pending"
        self.animation_queue = list(order)
        self.active_node = None
        self.pending_detail = detail
        self.pending_raw = raw_request

        module_cards = {"ann": self.priority_card, "logic": self.eligibility_card,
                        "csp": self.assignment_card, "search": self.route_card}
        for module, card in module_cards.items():
            if module in pipeline:
                card.set("pending", "...", "Waiting for this module")
            else:
                card.set("na", "Not used", "This request type does not need this module")
        self.explanation_card.set("pending", "...", "")
        self.set_status("Router selected: " + "  >  ".join(pipeline), C["info"])
        self.step_animation()

    def step_animation(self):
        """Finishes the active box, reveals its result and lights up the next box."""
        self.animation_job = None
        if self.active_node is not None:
            self.node_states[self.active_node] = self.final_states[self.active_node]
            self.reveal_result(self.active_node)
            self.active_node = None
        if self.animation_queue:
            self.active_node = self.animation_queue.pop(0)
            self.node_states[self.active_node] = "active"
            self.draw_pipeline()
            self.animation_job = self.window.after(STEP_MS, self.step_animation)
        else:
            self.draw_pipeline()
            self.finish_request()

    def reveal_result(self, node):
        """Shows the result card that belongs to a pipeline box that just finished."""
        detail = self.pending_detail
        results = detail["results"]
        if node == "ann":
            priority = results["priority"]
            self.priority_card.set("ok", priority, "Predicted by the MLP. It only ranks urgency.",
                                   color=logic.PRIORITY_COLORS.get(priority))
        elif node == "logic":
            if results["allowed"]:
                self.eligibility_card.set("ok", "Allowed", results["reason"])
            else:
                self.eligibility_card.set("bad", "Rejected", results["reason"])
                self.mark_stopped_modules("Stopped: the request was rejected by Logic / KB")
        elif node == "csp":
            assignment = results.get("assignment")
            group = detail["request"]["group"]
            if assignment:
                room, slot = assignment
                self.assignment_card.set("ok", pretty(room) + "\nSlot " + str(slot),
                                         "Group " + group + ", no conflicts")
                self.requested_group = group
                self.refresh_schedule()
            else:
                self.assignment_card.set("bad", "No slot", results.get("error", ""))
                self.mark_stopped_modules("Stopped: no room and slot available")
        elif node == "search":
            path, cost = results["route"]
            self.route_card.set("ok", "  >  ".join(pretty(place) for place in path),
                                "Total cost " + str(cost) + " (weighted map, A* search)")
            self.animate_route(path)
        elif node == "response":
            self.explanation_card.set("ok", detail["answer"]["Explanation"], "")

    def mark_stopped_modules(self, message):
        """Greys out the cards of modules that never ran because the pipeline stopped."""
        pipeline = self.pending_detail["pipeline"]
        executed = self.pending_detail["executed"]
        cards = {"csp": self.assignment_card, "search": self.route_card}
        for module, card in cards.items():
            if module in pipeline and module not in executed:
                card.set("na", "Not run", message)

    def finish_request(self):
        """Writes the history row and the final status message."""
        detail = self.pending_detail
        outcome = logic.summarize_outcome(detail)
        self.add_history_row(self.pending_raw, detail, outcome)
        color = {"Completed": C["ok"], "Rejected": C["bad"], "No slot": C["warn"]}[outcome]
        self.set_status("Request " + outcome.lower() + " (" + str(len(detail["executed"])) +
                        " module(s) ran).", color)

    # ----- campus map --------------------------------------------------------
    def draw_map(self):
        """Draws the campus graph: roads, weights, places, the route and selections."""
        canvas = self.map_canvas
        canvas.delete("all")
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 50 or height < 50:
            return
        visible_path = self.current_path[:self.route_progress + 1] if self.current_path else []

        for place_a, place_b, cost in search.ROADS:
            x1, y1 = logic.scale_point(search.COORDINATES[place_a], width, height, MAP_MARGIN)
            x2, y2 = logic.scale_point(search.COORDINATES[place_b], width, height, MAP_MARGIN)
            on_route = logic.is_edge_on_route(place_a, place_b, visible_path)
            line_color = C["route"] if on_route else C["border"]
            line_width = 6 if on_route else 2
            bend = logic.find_edge_bend(place_a, place_b, width, height, MAP_MARGIN)
            if bend is None:
                canvas.create_line(x1, y1, x2, y2, fill=line_color, width=line_width, capstyle="round")
                label_x, label_y = (x1 + x2) / 2, (y1 + y2) / 2 - 8
            else:
                canvas.create_line(x1, y1, bend[0], bend[1], x2, y2, fill=line_color,
                                   width=line_width, capstyle="round", smooth=True)
                label_x, label_y = bend[0], bend[1] - 4
            canvas.create_text(label_x, label_y, text=str(cost),
                               fill=C["route"] if on_route else C["muted"],
                               font=make_font(8, "bold"))

        source = self.get_field("source")
        destination = self.get_field("destination")
        for place, point in search.COORDINATES.items():
            x, y = logic.scale_point(point, width, height, MAP_MARGIN)
            on_route = place in visible_path
            fill = C["route"] if on_route else C["card_hover"]
            outline = C["border"]
            if place == self.hover_location:
                outline = C["accent_hover"]
            if place == source:
                outline = C["ok"]
            if place == destination:
                outline = C["bad"]
            radius = 15 if (place in (source, destination) or on_route) else 12
            canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=fill,
                               outline=outline, width=3)
            canvas.create_text(x, y + radius + 11, text=pretty(place),
                               fill=C["text"] if (on_route or place == self.hover_location) else C["muted"],
                               font=make_font(9, "bold" if on_route else "normal"))
            if place == source:
                canvas.create_text(x, y, text="A", fill=C["bg"] if on_route else C["ok"],
                                   font=make_font(9, "bold"))
            if place == destination:
                canvas.create_text(x, y, text="B", fill=C["bg"] if on_route else C["bad"],
                                   font=make_font(9, "bold"))

        next_target = "SOURCE" if self.pick_source_next else "DESTINATION"
        canvas.create_text(14, 14, anchor="nw", fill=C["muted"], font=make_font(9),
                           text="Campus map. Click a place to set the " + next_target + ".")
        canvas.create_text(14, height - 14, anchor="sw", fill=C["muted"], font=make_font(8),
                           text="Numbers are road costs. Green A = source, red B = destination, yellow = route.")

    def on_map_motion(self, event):
        """Highlights the place under the mouse and shows a hand cursor over places."""
        location = logic.find_location_at(event.x, event.y, self.map_canvas.winfo_width(),
                                          self.map_canvas.winfo_height(), MAP_MARGIN)
        if location != self.hover_location:
            self.hover_location = location
            self.map_canvas.configure(cursor="hand2" if location else "")
            self.draw_map()

    def on_map_leave(self, event):
        """Removes the hover highlight when the mouse leaves the map."""
        if self.hover_location is not None:
            self.hover_location = None
            self.draw_map()

    def on_map_click(self, event):
        """Sets the clicked place as source, then destination, alternating."""
        location = logic.find_location_at(event.x, event.y, self.map_canvas.winfo_width(),
                                          self.map_canvas.winfo_height(), MAP_MARGIN)
        if location is None:
            return
        if self.pick_source_next:
            self.set_field("source", location)
            self.clear_field_error("source")
            self.set_status("Source set to " + pretty(location) + ". Now click a destination.", C["info"])
        else:
            self.set_field("destination", location)
            self.clear_field_error("destination")
            self.set_status("Destination set to " + pretty(location) + ". Press Submit to find the route.",
                            C["info"])
        self.pick_source_next = not self.pick_source_next
        self.draw_map()

    def animate_route(self, path):
        """Draws the route one road segment at a time."""
        self.current_path = list(path)
        self.route_progress = 0
        self.draw_map()
        if len(path) > 1:
            self.route_job = self.window.after(ROUTE_STEP_MS, self.step_route)

    def step_route(self):
        """Adds the next road segment to the drawn route."""
        self.route_job = None
        self.route_progress += 1
        self.draw_map()
        if self.route_progress < len(self.current_path) - 1:
            self.route_job = self.window.after(ROUTE_STEP_MS, self.step_route)

    # ----- schedule tab ------------------------------------------------------
    def build_schedule_tab(self, tab):
        """Builds the CSP timetable with a slot-count selector and constraint list."""
        top = tk.Frame(tab, bg=C["bg"])
        top.pack(fill="x", pady=(12, 6), padx=4)
        tk.Label(top, text="Time slots available:", bg=C["bg"], fg=C["muted"],
                 font=make_font(10, "bold")).pack(side="left", padx=(0, 10))
        self.slot_chips = {}
        for count in (1, 2, 3, 4):
            chip = FlatButton(top, str(count), lambda value=count: self.set_slot_count(value),
                              C["card"], C["card_hover"], fg=C["text"], padx=16, pady=6)
            chip.pack(side="left", padx=3)
            self.slot_chips[count] = chip
        self.schedule_status = tk.Label(top, text="", bg=C["bg"], font=make_font(10, "bold"))
        self.schedule_status.pack(side="left", padx=16)

        middle = tk.Frame(tab, bg=C["bg"])
        middle.pack(fill="both", expand=True)
        side = tk.Frame(middle, bg=C["card"], width=300, highlightbackground=C["border"],
                        highlightthickness=1)
        side.pack(side="right", fill="y", padx=(10, 0))
        side.pack_propagate(False)
        tk.Label(side, text="CONSTRAINTS", bg=C["card"], fg=C["muted"],
                 font=make_font(9, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(side, text="\n".join("• " + line for line in logic.describe_constraints()),
                 bg=C["card"], fg=C["text"], font=make_font(9), justify="left", anchor="w",
                 wraplength=270).pack(anchor="w", padx=12)
        self.group_info = tk.Label(side, text="Click a group in the timetable to see its constraints.",
                                   bg=C["card"], fg=C["info"], font=make_font(9, "bold"),
                                   justify="left", anchor="w", wraplength=270)
        self.group_info.pack(anchor="w", padx=12, pady=14)

        self.schedule_canvas = tk.Canvas(middle, bg=C["card"], highlightthickness=1,
                                         highlightbackground=C["border"])
        self.schedule_canvas.pack(side="left", fill="both", expand=True)
        self.schedule_canvas.bind("<Configure>", lambda event: self.draw_schedule())
        self.schedule_canvas.bind("<Button-1>", self.on_schedule_click)

    def set_slot_count(self, count):
        """Re-solves the CSP with the chosen number of time slots."""
        self.schedule_slots = count
        self.refresh_schedule()

    def refresh_schedule(self):
        """Solves the CSP for the current slot count and redraws the timetable."""
        self.schedule_result = logic.solve_with_slot_count(self.schedule_slots)
        for count, chip in self.slot_chips.items():
            if count == self.schedule_slots:
                chip.set_colors(C["accent"], C["accent_hover"], "#ffffff")
            else:
                chip.set_colors(C["card"], C["card_hover"], C["text"])
        if self.schedule_result is None:
            self.schedule_status.configure(
                text="No conflict-free schedule exists with " + str(self.schedule_slots) +
                     " slot(s).", fg=C["bad"])
        else:
            self.schedule_status.configure(text="Conflict-free schedule found.", fg=C["ok"])
        self.draw_schedule()

    def draw_schedule(self):
        """Draws the room x slot timetable with one coloured tile per group."""
        canvas = self.schedule_canvas
        canvas.delete("all")
        self.schedule_cells = []
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 100 or height < 100:
            return
        rooms = csp.ROOMS
        left_edge, top_edge, gap = 150, 56, 8
        cell_width = (width - left_edge - 20) / self.schedule_slots
        cell_height = min((height - top_edge - 20) / len(rooms), 120)

        for slot_index in range(self.schedule_slots):
            canvas.create_text(left_edge + slot_index * cell_width + cell_width / 2, top_edge / 2 + 6,
                               text="Slot " + str(slot_index + 1), fill=C["muted"],
                               font=make_font(11, "bold"))
        grid = logic.build_schedule_grid(self.schedule_result)
        for room_index, room in enumerate(rooms):
            top = top_edge + room_index * cell_height
            canvas.create_text(left_edge - 14, top + cell_height / 2, text=pretty(room), anchor="e",
                               fill=C["text"], font=make_font(10, "bold"))
            for slot_index in range(self.schedule_slots):
                left = left_edge + slot_index * cell_width
                group = grid.get((room, slot_index + 1))
                x1, y1 = left + gap / 2, top + gap / 2
                x2, y2 = left + cell_width - gap / 2, top + cell_height - gap / 2
                if group is None:
                    rounded_rectangle(canvas, x1, y1, x2, y2, 10, fill=C["panel"], outline=C["border"],
                                      width=1)
                    continue
                outline = C["border"]
                outline_width = 1
                if group == self.selected_group:
                    outline, outline_width = C["accent_hover"], 4
                if group == self.requested_group:
                    outline, outline_width = C["text"], 4
                rounded_rectangle(canvas, x1, y1, x2, y2, 10, fill=logic.GROUP_COLORS[group],
                                  outline=outline, width=outline_width)
                tile_text = logic.readable_text_color(logic.GROUP_COLORS[group])
                canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2 - 6, text=group, fill=tile_text,
                                   font=make_font(18, "bold"))
                if group == self.requested_group:
                    canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2 + 20, text="your request",
                                       fill=tile_text, font=make_font(8, "bold"))
                self.schedule_cells.append((x1, y1, x2, y2, group))
        if self.schedule_result is None:
            canvas.create_text(width / 2, height / 2, fill=C["bad"], justify="center",
                               font=make_font(14, "bold"),
                               text="No solution: 6 groups with these constraints\nneed at least 3 time slots.")

    def on_schedule_click(self, event):
        """Selects the clicked group tile and lists its constraints."""
        for x1, y1, x2, y2, group in self.schedule_cells:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self.selected_group = group
                lines = logic.constraints_for_group(group)
                self.group_info.configure(text=group + ":\n" + "\n".join("• " + line for line in lines))
                self.draw_schedule()
                return

    # ----- history tab -------------------------------------------------------
    def build_history_tab(self, tab):
        """Builds the request history table."""
        top = tk.Frame(tab, bg=C["bg"])
        top.pack(fill="x", pady=(12, 6), padx=4)
        tk.Label(top, text="Every request of this session. Double-click a row to load it into the form.",
                 bg=C["bg"], fg=C["muted"], font=make_font(10)).pack(side="left")
        FlatButton(top, "Clear history", self.clear_history, C["card"], C["card_hover"],
                   fg=C["text"], pady=6).pack(side="right")
        holder = tk.Frame(tab, bg=C["card"])
        holder.pack(fill="both", expand=True)
        columns = ("time", "user", "role", "type", "priority", "outcome")
        self.history_tree = ttk.Treeview(holder, columns=columns, show="headings", selectmode="browse")
        widths = {"time": 80, "user": 110, "role": 100, "type": 220, "priority": 90, "outcome": 100}
        for column in columns:
            self.history_tree.heading(column, text=column.capitalize())
            self.history_tree.column(column, width=widths[column], anchor="w")
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.history_tree.tag_configure("Completed", foreground=C["ok"])
        self.history_tree.tag_configure("Rejected", foreground=C["bad"])
        self.history_tree.tag_configure("No slot", foreground=C["warn"])
        self.history_tree.bind("<Double-1>", self.on_history_double_click)

    def add_history_row(self, raw_request, detail, outcome):
        """Adds the newest request at the top of the history table."""
        self.history_counter += 1
        row_id = "request" + str(self.history_counter)
        self.history_requests[row_id] = dict(raw_request)
        request = detail["request"]
        self.history_tree.insert(
            "", 0, iid=row_id, tags=(outcome,),
            values=(time.strftime("%H:%M:%S"), request["user_name"] or "-", request["role"],
                    pretty(request["request_type"]), detail["results"].get("priority", "-"), outcome))
        self.notebook.tab(self.history_tab, text="History (" + str(self.history_counter) + ")")

    def on_history_double_click(self, event):
        """Loads the double-clicked history request back into the form."""
        row_id = self.history_tree.identify_row(event.y)
        if row_id in self.history_requests:
            self.load_values(self.history_requests[row_id])
            self.set_status("Request loaded from history. Press Submit to run it again.", C["info"])
            self.notebook.select(self.dashboard_tab)

    def clear_history(self):
        """Deletes every row of the history table."""
        self.history_tree.delete(*self.history_tree.get_children())
        self.history_requests = {}
        self.history_counter = 0
        self.notebook.tab(self.history_tab, text="History")

    # ----- tests tab ---------------------------------------------------------
    def build_tests_tab(self, tab):
        """Builds the unit-test runner: a button, a summary banner and a result tree."""
        top = tk.Frame(tab, bg=C["bg"])
        top.pack(fill="x", pady=(12, 6), padx=4)
        FlatButton(top, "Run all tests", self.run_tests, C["accent"], C["accent_hover"]).pack(side="left")
        FlatButton(top, "Expand all", lambda: self.expand_tests(True), C["card"], C["card_hover"],
                   fg=C["text"]).pack(side="left", padx=(8, 0))
        FlatButton(top, "Collapse all", lambda: self.expand_tests(False), C["card"], C["card_hover"],
                   fg=C["text"]).pack(side="left", padx=(8, 0))
        self.test_summary = tk.Label(tab, text="Press 'Run all tests' to run test_smart_campus.py.",
                                     bg=C["card"], fg=C["muted"], font=make_font(11, "bold"),
                                     anchor="w", padx=14, pady=10)
        self.test_summary.pack(fill="x", pady=(0, 6))
        holder = tk.Frame(tab, bg=C["card"])
        holder.pack(fill="both", expand=True)
        self.test_tree = ttk.Treeview(holder, columns=("status", "detail"), selectmode="browse")
        self.test_tree.heading("#0", text="Test")
        self.test_tree.heading("status", text="Result")
        self.test_tree.heading("detail", text="Details")
        self.test_tree.column("#0", width=420, anchor="w")
        self.test_tree.column("status", width=120, anchor="w", stretch=False)
        self.test_tree.column("detail", width=300, anchor="w")
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=self.test_tree.yview)
        self.test_tree.configure(yscrollcommand=scrollbar.set)
        self.test_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.test_tree.tag_configure("passed", foreground=C["ok"])
        self.test_tree.tag_configure("failed", foreground=C["bad"])
        self.test_tree.tag_configure("error", foreground=C["bad"])
        self.test_tree.tag_configure("skipped", foreground=C["warn"])
        self.test_tree.tag_configure("group", foreground=C["text"])

    def run_tests(self):
        """Runs the unit tests and fills the result tree, grouped by test class."""
        self.test_summary.configure(text="Running tests...", fg=C["muted"])
        self.window.update_idletasks()
        report = logic.run_test_suite()
        self.test_tree.delete(*self.test_tree.get_children())

        groups = {}
        for name, status, detail in report["rows"]:
            class_name, _, test_name = name.rpartition(".")
            groups.setdefault(class_name or name, []).append((test_name or name, status, detail))
        for class_name, items in groups.items():
            passed = sum(1 for item in items if item[1] == "passed")
            all_passed = passed == len(items)
            parent = self.test_tree.insert(
                "", "end", text=class_name.replace("Test", "Test: ", 1),
                values=(str(passed) + " / " + str(len(items)) + " passed", ""),
                tags=("passed" if all_passed else "failed",), open=not all_passed)
            for test_name, status, detail in items:
                symbol = "✔ " if status == "passed" else "✘ "
                readable = test_name[5:] if test_name.startswith("test_") else test_name
                self.test_tree.insert(parent, "end", text="   " + readable.replace("_", " "),
                                      values=(symbol + status, detail[:120]), tags=(status,))
        if report["failed"] == 0:
            self.test_summary.configure(
                text="✔  All " + str(report["total"]) + " tests passed in " +
                     str(report["seconds"]) + " s", fg=C["ok"])
        else:
            self.test_summary.configure(
                text="✘  " + str(report["failed"]) + " of " + str(report["total"]) +
                     " tests failed", fg=C["bad"])
        self.set_status("Tests finished: " + str(report["passed"]) + " passed, " +
                        str(report["failed"]) + " failed.",
                        C["ok"] if report["failed"] == 0 else C["bad"])

    def expand_tests(self, expanded):
        """Opens or closes every test-class group in the result tree."""
        for item in self.test_tree.get_children():
            self.test_tree.item(item, open=expanded)

    # ----- submitting a request ----------------------------------------------
    def submit(self):
        """
        Sends the form to the AI pipeline. Invalid input is shown as a red message
        with the faulty field highlighted; valid input starts the animation.
        """
        raw_request = self.get_raw_request()
        self.cancel_animation()
        self.hide_error()
        self.clear_all_field_errors()
        self.current_path = []
        self.route_progress = 0
        try:
            detail = self.process_callback(raw_request)
        except ValueError as error:
            self.show_input_error(str(error), logic.field_from_error(error))
            return
        except Exception as error:
            self.show_input_error("Unexpected error: " + str(error), None)
            return
        if "answer" not in detail:
            detail = {"answer": detail, "request": raw_request, "pipeline": [], "executed": [],
                      "failed_at": None, "results": {}}
        self.start_animation(detail, raw_request)

    def show_input_error(self, message, field):
        """Shows an input error: red form message, red field, failed first pipeline box."""
        self.show_error(message, field)
        self.node_states = {name: "pending" for name, _ in logic.PIPELINE_NODES}
        self.node_states.update(logic.get_node_states([], [], None, input_failed=True))
        self.draw_pipeline()
        for card in (self.priority_card, self.eligibility_card, self.assignment_card, self.route_card):
            card.set("idle", "-", "No result: the request was not accepted")
        self.explanation_card.set("bad", "Input rejected by preprocessing", message)
        self.set_status("Invalid input: " + message, C["bad"])


def start_ui(process_callback):
    """
    Opens the Smart Campus window and runs it until it is closed.
    process_callback(raw_request) must return the detailed result dictionary of
    main.process_request_detailed (or raise ValueError for invalid input).
    """
    window = tk.Tk()
    SmartCampusApp(window, process_callback)
    window.mainloop()


if __name__ == "__main__":
    import main
    start_ui(main.process_request_detailed)

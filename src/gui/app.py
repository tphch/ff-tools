"""Tkinter GUI for running Em Fantasy exports without the CLI."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List

from src.config import SEASON_YEAR
from src.gui.actions import AVAILABLE_ACTIONS

FIELD_DEFINITIONS = {
    "week": {"label": "Week", "type": "entry"},
    "start_week": {"label": "Start Week", "type": "entry"},
    "end_week": {"label": "End Week", "type": "entry"},
    "weeks_range": {"label": "Weeks Range (e.g. 1-5)", "type": "entry"},
    "include_playoffs": {"label": "Include Playoffs", "type": "check", "default": True},
    "include_h2h": {"label": "Include H2H", "type": "check", "default": False},
    "output_dir": {"label": "Output Directory", "type": "directory"},
    "top_n": {"label": "Top N", "type": "entry", "default": "10"},
    "season": {"label": "Season Override", "type": "entry", "default": str(SEASON_YEAR)},
    "limit": {"label": "Per-Player News Limit", "type": "entry", "default": "3"},
}

COMMAND_FIELDS = {
    "Season Standings": ["output_dir"],
    "Weekly Matchups": ["start_week", "end_week", "weeks_range", "include_playoffs", "output_dir"],
    "Week Preview Dump": ["week", "output_dir"],
    "Condensed Dump": ["week", "include_h2h", "output_dir"],
    "Dump All": ["start_week", "end_week", "weeks_range", "include_playoffs", "top_n", "output_dir"],
    "SDIO Starter News": ["week", "season", "limit", "output_dir"],
}

FIELD_ALIASES = {"weeks_range": "weeks"}
FIELD_INT_NAMES = {"week", "start_week", "end_week", "top_n", "limit"}
FIELD_BOOL_NAMES = {"include_playoffs", "include_h2h"}


class ExportApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Em Fantasy Tools")
        self.root.geometry("540x520")

        self.command_var = tk.StringVar(value=list(AVAILABLE_ACTIONS.keys())[0])
        self.field_vars: Dict[str, tk.Variable] = {}

        self._build_layout()
        self._update_fields()

    # UI construction -------------------------------------------------
    def _build_layout(self) -> None:
        header = ttk.Label(self.root, text="Select export command", font=("TkDefaultFont", 12, "bold"))
        header.pack(pady=(12, 4))

        command_combo = ttk.Combobox(
            self.root,
            values=list(AVAILABLE_ACTIONS.keys()),
            textvariable=self.command_var,
            state="readonly",
        )
        command_combo.pack(pady=(0, 12))
        command_combo.bind("<<ComboboxSelected>>", lambda _event: self._update_fields())

        self.fields_frame = ttk.Frame(self.root)
        self.fields_frame.pack(fill="x", padx=16)

        self._create_field_widgets()

        button_frame = ttk.Frame(self.root)
        button_frame.pack(fill="x", padx=16, pady=16)

        run_btn = ttk.Button(button_frame, text="Run Export", command=self._run_command)
        run_btn.pack(side="left")

        quit_btn = ttk.Button(button_frame, text="Quit", command=self.root.destroy)
        quit_btn.pack(side="right")

        output_label = ttk.Label(self.root, text="Output Log", font=("TkDefaultFont", 11, "bold"))
        output_label.pack(anchor="w", padx=16)

        self.output_text = tk.Text(self.root, height=12, wrap="word")
        self.output_text.pack(fill="both", expand=True, padx=16, pady=(4, 16))

    def _create_field_widgets(self) -> None:
        for child in self.fields_frame.winfo_children():
            child.destroy()
        self.field_widgets: Dict[str, Dict[str, tk.Widget]] = {}

        row = 0
        for name, config in FIELD_DEFINITIONS.items():
            label = ttk.Label(self.fields_frame, text=config["label"])
            label.grid(row=row, column=0, sticky="w", pady=3)

            if config["type"] == "entry":
                var = tk.StringVar(value=config.get("default", ""))
                entry = ttk.Entry(self.fields_frame, textvariable=var)
                entry.grid(row=row, column=1, sticky="ew", pady=3)
                self.field_vars[name] = var
                self.field_widgets[name] = {"label": label, "widget": entry}
            elif config["type"] == "check":
                var = tk.BooleanVar(value=config.get("default", False))
                chk = ttk.Checkbutton(self.fields_frame, variable=var)
                chk.grid(row=row, column=1, sticky="w", pady=3)
                self.field_vars[name] = var
                self.field_widgets[name] = {"label": label, "widget": chk}
            elif config["type"] == "directory":
                var = tk.StringVar(value="")
                frame = ttk.Frame(self.fields_frame)
                frame.grid(row=row, column=1, sticky="ew", pady=3)
                entry = ttk.Entry(frame, textvariable=var)
                entry.pack(side="left", fill="x", expand=True)
                browse = ttk.Button(frame, text="Browse", command=lambda v=var: self._choose_directory(v))
                browse.pack(side="left", padx=(4, 0))
                self.field_vars[name] = var
                self.field_widgets[name] = {"label": label, "widget": frame}
            else:
                self.field_widgets[name] = {"label": label, "widget": label}

            row += 1

        self.fields_frame.columnconfigure(1, weight=1)

    # Field visibility ------------------------------------------------
    def _update_fields(self) -> None:
        active = set(COMMAND_FIELDS[self.command_var.get()])
        for name, widgets in self.field_widgets.items():
            widget = widgets["widget"]
            label = widgets["label"]
            should_show = name in active
            if should_show:
                label.grid()
                widget.grid()
            else:
                label.grid_remove()
                widget.grid_remove()

    # Event handlers --------------------------------------------------
    def _choose_directory(self, var: tk.StringVar) -> None:
        selected = filedialog.askdirectory()
        if selected:
            var.set(selected)

    def _run_command(self) -> None:
        command_name = self.command_var.get()
        action = AVAILABLE_ACTIONS[command_name]
        fields = COMMAND_FIELDS[command_name]

        kwargs = {}
        try:
            for field in fields:
                alias = FIELD_ALIASES.get(field, field)
                var = self.field_vars[field]
                value = var.get()

                if field in FIELD_BOOL_NAMES:
                    kwargs[alias] = bool(value)
                elif field in FIELD_INT_NAMES:
                    if str(value).strip() == "":
                        kwargs[alias] = None
                    else:
                        kwargs[alias] = int(value)
                else:
                    kwargs[alias] = value.strip() or None

            messages = action(**kwargs)
            self._append_output(messages)
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
        except Exception as exc:  # pragma: no cover - user feedback path
            messagebox.showerror("Error", str(exc))

    def _append_output(self, messages: List[str]) -> None:
        self.output_text.insert("end", "\n".join(messages) + "\n")
        self.output_text.see("end")


def main() -> None:
    root = tk.Tk()
    ExportApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

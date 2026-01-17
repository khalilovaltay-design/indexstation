from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import pandas as pd


CANON_COLS = {
    "product": "Product",
    "bonus for doctors": "Bonus for Doctors",
    "bonus for marketing": "Bonus for Marketing",
}

EXTRA_COLS = ["Bonus for Doctors", "Bonus for Marketing"]


def _canonize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize column names (case-insensitive) to canonical names."""
    rename_map = {}
    for c in df.columns:
        key = str(c).strip().lower()
        if key in CANON_COLS:
            rename_map[c] = CANON_COLS[key]
    if rename_map:
        df = df.rename(columns=rename_map)
    return df


def _ensure_product_and_bonus_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure Product exists; ensure Bonus columns exist and are placed right after Product.
    If Product does not exist, first column is renamed to Product (best-effort).
    """
    df = _canonize_columns(df)

    # Ensure Product exists
    if "Product" not in df.columns:
        if len(df.columns) > 0:
            df = df.rename(columns={df.columns[0]: "Product"})
        else:
            df["Product"] = ""

    # Ensure bonus columns exist
    for col in EXTRA_COLS:
        if col not in df.columns:
            df[col] = ""

    # Reorder: put bonus cols right after Product (as requested)
    cols = list(df.columns)

    # remove bonus cols first, then insert after Product
    for col in EXTRA_COLS:
        if col in cols:
            cols.remove(col)

    product_idx = cols.index("Product") if "Product" in cols else 0
    cols[product_idx + 1:product_idx + 1] = EXTRA_COLS

    return df[cols]


class ProductBaseWindow(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("Product Base")
        self.geometry("1100x600")

        # Persistent storage (autosave + manual save)
        self.data_dir = Path.home() / ".product_base"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.data_file = self.data_dir / "product_base_data.xlsx"

        self.columns: list[str] = ["Product"] + EXTRA_COLS
        self._edit_entry: ttk.Entry | None = None

        self._build_ui()
        self._bind_shortcuts()

        # Load persisted data if exists
        self.load_from_disk()

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        toolbar = ttk.Frame(self, padding=8)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        ttk.Button(toolbar, text="Import Excel", command=self.import_excel).pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="Export Excel", command=self.export_excel).pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="Save", command=self.save_to_disk).pack(side=tk.LEFT, padx=4)

        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        ttk.Button(toolbar, text="Add row", command=self.add_row).pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="Delete row", command=self.delete_selected_rows).pack(side=tk.LEFT, padx=4)

        hint = ttk.Label(
            toolbar,
            text="Edit: double click | Ctrl+A: select all | Delete: delete selected",
        )
        hint.pack(side=tk.RIGHT)

        table_frame = ttk.Frame(self, padding=8)
        table_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(
            table_frame,
            columns=self.columns,
            show="headings",
            selectmode="extended",
        )
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)

        self._configure_tree_columns()

        # Enable editing on double click
        self.tree.bind("<Double-1>", self._begin_edit)

    def _configure_tree_columns(self) -> None:
        for col in self.columns:
            self.tree.heading(col, text=col)
            # Basic sizing; adjust as you like
            self.tree.column(col, width=180, stretch=True, anchor=tk.W)

    def _rebuild_tree_with_columns(self, new_columns: list[str]) -> None:
        # Destroy edit box if active
        if self._edit_entry is not None:
            self._edit_entry.destroy()
            self._edit_entry = None

        # Clear existing
        for item in self.tree.get_children():
            self.tree.delete(item)

        # Reconfigure columns
        self.columns = new_columns
        self.tree.configure(columns=self.columns)

        # Rebuild headings and widths
        self._configure_tree_columns()

    # ---------------- Data <-> Tree ----------------
    def _df_from_tree(self) -> pd.DataFrame:
        rows = []
        for iid in self.tree.get_children():
            vals = self.tree.item(iid, "values")
            row = {self.columns[i]: (vals[i] if i < len(vals) else "") for i in range(len(self.columns))}
            rows.append(row)
        df = pd.DataFrame(rows, columns=self.columns)
        df = _ensure_product_and_bonus_columns(df)
        return df

    def _load_df_to_tree(self, df: pd.DataFrame) -> None:
        df = _ensure_product_and_bonus_columns(df)

        # Keep all columns from df (including any extra columns you might have)
        cols = list(df.columns)
        self._rebuild_tree_with_columns(cols)

        # Fill tree
        for _, r in df.iterrows():
            values = [("" if pd.isna(r[c]) else str(r[c])) for c in self.columns]
            self.tree.insert("", tk.END, values=values)

    # ---------------- Persistence ----------------
    def load_from_disk(self) -> None:
        if not self.data_file.exists():
            # Start empty
            return
        try:
            df = pd.read_excel(self.data_file, engine="openpyxl")
            self._load_df_to_tree(df)
        except Exception as e:
            messagebox.showerror("Load error", f"Saved file could not be loaded:\n{self.data_file}\n\n{e}")

    def save_to_disk(self) -> None:
        try:
            df = self._df_from_tree()
            df.to_excel(self.data_file, index=False, engine="openpyxl")
        except Exception as e:
            messagebox.showerror("Save error", f"Could not save to:\n{self.data_file}\n\n{e}")

    def _autosave(self) -> None:
        # autosave after any edit/add/delete/import
        self.save_to_disk()

    # ---------------- Actions ----------------
    def add_row(self) -> None:
        self.tree.insert("", tk.END, values=["" for _ in self.columns])
        self._autosave()

    def delete_selected_rows(self, event=None) -> str | None:
        selected = self.tree.selection()
        if not selected:
            return "break" if event is not None else None

        for iid in selected:
            self.tree.delete(iid)

        self._autosave()
        return "break" if event is not None else None

    def select_all(self, event=None) -> str:
        self.tree.selection_set(self.tree.get_children())
        return "break"

    def import_excel(self) -> None:
        path = filedialog.askopenfilename(
            title="Import Excel",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")],
        )
        if not path:
            return

        try:
            df = pd.read_excel(path, engine="openpyxl")
            df = _ensure_product_and_bonus_columns(df)
            self._load_df_to_tree(df)
            self._autosave()  # imported data is persisted
        except Exception as e:
            messagebox.showerror("Import error", f"Could not import:\n{path}\n\n{e}")

    def export_excel(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export Excel",
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
        )
        if not path:
            return

        try:
            df = self._df_from_tree()
            df.to_excel(path, index=False, engine="openpyxl")
        except Exception as e:
            messagebox.showerror("Export error", f"Could not export:\n{path}\n\n{e}")

    # ---------------- Editing ----------------
    def _begin_edit(self, event) -> None:
        # prevent starting a second editor
        if self._edit_entry is not None:
            return

        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return

        row_id = self.tree.identify_row(event.y)
        col_id = self.tree.identify_column(event.x)  # like '#1'
        if not row_id or not col_id:
            return

        col_index = int(col_id[1:]) - 1
        if col_index < 0 or col_index >= len(self.columns):
            return

        column_name = self.columns[col_index]

        bbox = self.tree.bbox(row_id, col_id)
        if not bbox:
            return
        x, y, w, h = bbox

        old_value = self.tree.set(row_id, column_name)

        entry = ttk.Entry(self.tree)
        entry.insert(0, old_value)
        entry.select_range(0, tk.END)
        entry.place(x=x, y=y, width=w, height=h)
        entry.focus_set()

        def commit(_evt=None):
            if self._edit_entry is None:
                return
            new_value = self._edit_entry.get()
            self.tree.set(row_id, column_name, new_value)
            self._edit_entry.destroy()
            self._edit_entry = None
            self._autosave()

        def cancel(_evt=None):
            if self._edit_entry is None:
                return
            self._edit_entry.destroy()
            self._edit_entry = None

        entry.bind("<Return>", commit)
        entry.bind("<FocusOut>", commit)
        entry.bind("<Escape>", cancel)

        self._edit_entry = entry

    # ---------------- Shortcuts ----------------
    def _bind_shortcuts(self) -> None:
        # Bind to the tree so it works as requested
        self.tree.bind("<Control-a>", self.select_all)
        self.tree.bind("<Control-A>", self.select_all)

        self.tree.bind("<Delete>", self.delete_selected_rows)

        # Optional: Ctrl+S save
        self.bind_all("<Control-s>", lambda e: (self.save_to_disk(), "break")[1])
        self.bind_all("<Control-S>", lambda e: (self.save_to_disk(), "break")[1])


if __name__ == "__main__":
    app = ProductBaseWindow()
    app.mainloop()

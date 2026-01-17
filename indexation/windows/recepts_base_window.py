from __future__ import annotations
# =========================================================
# INDEXATION — RECEPTS BASE (FINAL / DYNAMIC PRODUCTS)
# =========================================================

from datetime import datetime
from typing import List, Tuple

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QMessageBox, QLabel, QFileDialog,
    QDateEdit, QAbstractItemView
)
from PySide6.QtCore import QDate, Qt
from openpyxl import load_workbook, Workbook

from core.db import get_db, ensure_columns, list_active_products


class ReceptsBaseWindow(QMainWindow):
    """
    Recepts columns come from Products Base (brands).
    SAVE:
      - writes active recepts_base
      - writes snapshot to recepts_history (doctor fields copied)
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Recepts Base — INDEXATION")
        self.resize(1850, 780)

        self.products: List[Tuple[str, str]] = []  # (display_name, col_key)
        self.product_cols: List[str] = []          # col_key list
        self.headers: List[str] = []               # UI headers

        self._build_ui()
        self.reload_products_and_rebuild()
        self._load_active()
        self._recalc_all()

    # ---------------- UI ----------------
    def _build_ui(self):
        cw = QWidget(self)
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)

        top = QHBoxLayout()
        top.addWidget(QLabel("DATE:"))
        self.date_picker = QDateEdit(QDate.currentDate())
        self.date_picker.setCalendarPopup(True)
        self.date_picker.dateChanged.connect(self._apply_date)
        top.addWidget(self.date_picker)

        btn_reload = QPushButton("🔄 Reload Products")
        btn_reload.clicked.connect(self.reload_products_and_rebuild)
        top.addWidget(btn_reload)

        top.addStretch()
        layout.addLayout(top)

        self.table = QTableWidget()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)

        btns = QHBoxLayout()
        self._btn(btns, "➕ Add Row", self._add_row)
        self._btn(btns, "🗑 Delete Row", self._delete_rows)
        self._btn(btns, "📥 Import Excel", self._import_excel)
        self._btn(btns, "📤 Export Excel", self._export_excel)
        self._btn(btns, "💾 SAVE", self._save)
        layout.addLayout(btns)

    def _btn(self, layout, text, slot):
        b = QPushButton(text)
        b.clicked.connect(slot)
        layout.addWidget(b)

    # ---------------- Products -> Columns ----------------
    def reload_products_and_rebuild(self):
        with get_db() as db:
            self.products = list_active_products(db)
            self.product_cols = [col_key for (_name, col_key) in self.products]

            # ensure columns exist in recepts tables
            ensure_columns(db, "recepts_base", self.product_cols, "REAL")
            ensure_columns(db, "recepts_history", self.product_cols, "REAL")

        # build headers (display names)
        product_headers = [name for (name, _col) in self.products]
        self.headers = ["Doctor ID", "Doctor"] + product_headers + ["Summary", "Date", "Timestamp"]

        self.table.blockSignals(True)
        self.table.setColumnCount(len(self.headers))
        self.table.setHorizontalHeaderLabels(self.headers)
        self.table.blockSignals(False)

        # reload active data into the new structure
        self._load_active()
        self._recalc_all()

    # ---------------- Load Active ----------------
    def _load_active(self):
        self.table.blockSignals(True)
        self.table.setRowCount(0)

        with get_db() as db:
            rows = db.execute("SELECT * FROM recepts_base").fetchall()

        date_str = self.date_picker.date().toString("yyyy-MM-dd")

        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)

            doctor_id = row["doctor_id"]
            doctor = row["doctor"] or ""

            self._set_cell(r, 0, str(doctor_id), editable=False)
            self._set_cell(r, 1, str(doctor), editable=False)

            # products
            for i, (_disp, col_key) in enumerate(self.products):
                v = row[col_key] if col_key in row.keys() else 0
                self._set_cell(r, 2 + i, "" if v is None else str(v), editable=True)

            # summary/date/ts
            summ = row["summary"] if "summary" in row.keys() else 0
            self._set_cell(r, 2 + len(self.products), "" if summ is None else str(summ), editable=False)

            d = row["date"] if "date" in row.keys() else date_str
            ts = row["ts"] if "ts" in row.keys() else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._set_cell(r, 3 + len(self.products), str(d), editable=False)
            self._set_cell(r, 4 + len(self.products), str(ts), editable=False)

        self.table.blockSignals(False)
        self._apply_date()

    # ---------------- Row ops ----------------
    def _add_row(self):
        """
        Recepts row needs Doctor ID. Here we add empty row and user fills Doctor ID manually.
        If you want, later we can add Doctor picker drop-down.
        """
        r = self.table.rowCount()
        self.table.insertRow(r)

        self._set_cell(r, 0, "", editable=True)   # allow entering doctor_id
        self._set_cell(r, 1, "", editable=False)  # auto-fill on save

        for i in range(len(self.products)):
            self._set_cell(r, 2 + i, "0", editable=True)

        self._set_cell(r, 2 + len(self.products), "0", editable=False)

        date_str = self.date_picker.date().toString("yyyy-MM-dd")
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._set_cell(r, 3 + len(self.products), date_str, editable=False)
        self._set_cell(r, 4 + len(self.products), ts, editable=False)

    def _delete_rows(self):
        rows = sorted({i.row() for i in self.table.selectedItems()}, reverse=True)
        if not rows:
            return
        if QMessageBox.question(self, "Confirm", "Delete selected rows?") != QMessageBox.Yes:
            return
        for r in rows:
            self.table.removeRow(r)

    # ---------------- Date apply ----------------
    def _apply_date(self):
        date_str = self.date_picker.date().toString("yyyy-MM-dd")
        for r in range(self.table.rowCount()):
            self._set_cell(r, 3 + len(self.products), date_str, editable=False)

    # ---------------- Summary calc ----------------
    def _recalc_all(self):
        for r in range(self.table.rowCount()):
            self._recalc_row(r)

    def _recalc_row(self, r: int):
        total = 0.0
        for i in range(len(self.products)):
            try:
                total += float(self._cell(r, 2 + i) or 0)
            except Exception:
                pass
        self._set_cell(r, 2 + len(self.products), f"{total:.2f}", editable=False)

    def _on_item_changed(self, item):
        # if changed in product area
        if 2 <= item.column() < 2 + len(self.products):
            self._recalc_row(item.row())

    # ---------------- Save -> Active + History Snapshot ----------------
    def _save(self):
        date_str = self.date_picker.date().toString("yyyy-MM-dd")

        with get_db() as db:
            try:
                db.execute("BEGIN")

                # ensure columns exist (if products changed)
                ensure_columns(db, "recepts_base", self.product_cols, "REAL")
                ensure_columns(db, "recepts_history", self.product_cols, "REAL")

                # clear active table (this is your "current screen state")
                db.execute("DELETE FROM recepts_base")

                for r in range(self.table.rowCount()):
                    doctor_id = (self._cell(r, 0) or "").strip()
                    if not doctor_id:
                        continue

                    # fetch doctor snapshot
                    drow = db.execute("""
                        SELECT id, doctor, object, spec, kat, city, region, coefficient, status
                        FROM doctors_base
                        WHERE id = ?
                    """, (doctor_id,)).fetchone()

                    if not drow:
                        raise RuntimeError(f"Doctor ID not found in Doctors Base: {doctor_id}")

                    doctor_name = drow["doctor"] or ""

                    # collect product values
                    prod_vals = {}
                    for i, (_disp, col_key) in enumerate(self.products):
                        try:
                            prod_vals[col_key] = float((self._cell(r, 2 + i) or "0").replace(",", "."))
                        except Exception:
                            prod_vals[col_key] = 0.0

                    summary = sum(prod_vals.values())
                    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    # ----- insert into recepts_base (active) -----
                    cols_base = ["doctor_id", "doctor", "date", "ts", "summary"] + list(prod_vals.keys())
                    vals_base = [doctor_id, doctor_name, date_str, ts, summary] + [prod_vals[k] for k in prod_vals.keys()]
                    placeholders = ",".join(["?"] * len(cols_base))

                    db.execute(
                        f"INSERT INTO recepts_base ({','.join(cols_base)}) VALUES ({placeholders})",
                        vals_base
                    )

                    # ----- insert into recepts_history (snapshot) -----
                    cols_hist = [
                        "doctor_id", "doctor", "object", "spec", "kat", "city", "region",
                        "coefficient", "status", "summary", "date", "ts"
                    ] + list(prod_vals.keys())

                    vals_hist = [
                        doctor_id,
                        drow["doctor"], drow["object"], drow["spec"], drow["kat"],
                        drow["city"], drow["region"],
                        drow["coefficient"], drow["status"],
                        summary, date_str, ts
                    ] + [prod_vals[k] for k in prod_vals.keys()]

                    placeholders2 = ",".join(["?"] * len(cols_hist))
                    db.execute(
                        f"INSERT INTO recepts_history ({','.join(cols_hist)}) VALUES ({placeholders2})",
                        vals_hist
                    )

                db.commit()

            except Exception as e:
                db.rollback()
                QMessageBox.critical(self, "Save Error", str(e))
                return

        QMessageBox.information(self, "Saved", "Saved + History snapshot created.")
        self.reload_products_and_rebuild()

    # ---------------- Excel ----------------
    def _export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Recepts", "", "Excel (*.xlsx)")
        if not path:
            return

        wb = Workbook()
        ws = wb.active
        ws.append(self.headers)

        for r in range(self.table.rowCount()):
            row_vals = []
            for c in range(self.table.columnCount()):
                it = self.table.item(r, c)
                row_vals.append(it.text() if it else "")
            ws.append(row_vals)

        wb.save(path)

    def _import_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Recepts", "", "Excel (*.xlsx)")
        if not path:
            return

        wb = load_workbook(path)
        ws = wb.active

        # expecting headers same as self.headers
        file_headers = [str(x).strip() if x is not None else "" for x in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
        if file_headers[:2] != ["Doctor ID", "Doctor"]:
            QMessageBox.critical(self, "Import Error", "Template mismatch: first columns must be Doctor ID, Doctor")
            return

        # rebuild based on current products (brand list)
        self.reload_products_and_rebuild()

        # load rows
        self.table.setRowCount(0)
        date_str = self.date_picker.date().toString("yyyy-MM-dd")

        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row or not any(row):
                continue
            r = self.table.rowCount()
            self.table.insertRow(r)

            doctor_id = "" if row[0] is None else str(row[0]).strip()
            doctor = "" if row[1] is None else str(row[1]).strip()

            # set doc id editable, doctor read-only (will be overwritten on save)
            self._set_cell(r, 0, doctor_id, editable=True)
            self._set_cell(r, 1, doctor, editable=False)

            # product cells map by header name (brand display name)
            header_to_index = {h: i for i, h in enumerate(file_headers)}
            for i, (disp, _col) in enumerate(self.products):
                idx = header_to_index.get(disp)
                v = 0
                if idx is not None and idx < len(row) and row[idx] is not None:
                    v = row[idx]
                self._set_cell(r, 2 + i, "" if v is None else str(v), editable=True)

            self._recalc_row(r)
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._set_cell(r, 3 + len(self.products), date_str, editable=False)
            self._set_cell(r, 4 + len(self.products), ts, editable=False)

        self._apply_date()
        self._recalc_all()

    # ---------------- Helpers ----------------
    def _cell(self, r: int, c: int) -> str:
        it = self.table.item(r, c)
        return it.text().strip() if it else ""

    def _set_cell(self, r: int, c: int, val: str, editable: bool):
        it = QTableWidgetItem("" if val is None else str(val))
        if not editable:
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(r, c, it)

    def closeEvent(self, event):
        event.ignore()
        self.hide()

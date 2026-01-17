from __future__ import annotations
# =========================================================
# INDEXATION — TOTAL RECEPTS BY REGIONS (FINAL / FIXED)
# City -> Region -> Products -> SUMM -> YYYY_MM
# =========================================================

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QLabel, QPushButton, QLineEdit,
    QFileDialog, QDateEdit, QAbstractItemView
)
from PySide6.QtCore import QDate
from openpyxl import Workbook

from core.db import get_db


class TotalReceptsRegionsWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Total Recepts — Regions (INDEXATION)")
        self.resize(1700, 800)

        self.headers = []
        self._build_ui()
        self._load_data()

    def _build_ui(self):
        cw = QWidget(self)
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)

        top = QHBoxLayout()

        top.addWidget(QLabel("MONTH:"))
        self.month_picker = QDateEdit(QDate.currentDate())
        self.month_picker.setDisplayFormat("yyyy-MM")
        self.month_picker.setCalendarPopup(True)
        self.month_picker.dateChanged.connect(self._load_data)
        top.addWidget(self.month_picker)

        top.addWidget(QLabel("FIND:"))
        self.find_edit = QLineEdit()
        self.find_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.find_edit)

        self.sum_label = QLabel("TOTAL MONTH SUM: 0")
        self.sum_label.setStyleSheet("font-weight:bold")
        top.addWidget(self.sum_label)

        layout.addLayout(top)

        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table)

        btns = QHBoxLayout()
        btn_export = QPushButton("📤 Export Excel")
        btn_export.clicked.connect(self._export_excel)
        btns.addWidget(btn_export)
        layout.addLayout(btns)

    def _load_data(self):
        month = self.month_picker.date().toString("yyyy-MM")

        with get_db() as db:
            cols = db.execute("PRAGMA table_info(recepts_history)").fetchall()
            product_cols = [c["name"] for c in cols if c["name"].lower().startswith("product")]

            self.headers = ["City", "Region"] + product_cols + ["SUMM", "YYYY_MM"]
            self.table.setColumnCount(len(self.headers))
            self.table.setHorizontalHeaderLabels(self.headers)

            if product_cols:
                prod_select = ", " + ", ".join([f"SUM(h.{p}) AS {p}" for p in product_cols])
            else:
                prod_select = ""

            query = f"""
                SELECT
                    d.city AS City,
                    d.region AS Region
                    {prod_select},
                    SUM(h.summary) AS SUMM,
                    substr(h.date,1,7) AS YYYY_MM
                FROM recepts_history h
                LEFT JOIN doctors_base d ON d.id = h.doctor_id
                WHERE substr(h.date,1,7) = ?
                GROUP BY d.city, d.region
                ORDER BY d.city, d.region
            """

            rows = db.execute(query, (month,)).fetchall()

        self.table.setRowCount(0)
        total = 0.0

        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            for c, key in enumerate(self.headers):
                val = row[key] if key in row.keys() else ""
                self.table.setItem(r, c, QTableWidgetItem("" if val is None else str(val)))
            try:
                total += float(row["SUMM"] or 0)
            except Exception:
                pass

        self.sum_label.setText(f"TOTAL MONTH SUM ({month}): {total:.2f}")

    def _apply_filter(self, text: str):
        text = text.lower()
        summ_col = self.headers.index("SUMM")
        visible_sum = 0.0

        for r in range(self.table.rowCount()):
            match = any(
                text in (self.table.item(r, c).text().lower() if self.table.item(r, c) else "")
                for c in range(self.table.columnCount())
            )
            self.table.setRowHidden(r, not match)
            if match:
                try:
                    visible_sum += float(self.table.item(r, summ_col).text() or 0)
                except Exception:
                    pass

        month = self.month_picker.date().toString("yyyy-MM")
        self.sum_label.setText(f"TOTAL MONTH SUM ({month}): {visible_sum:.2f}")

    def _export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Total Recepts — Regions", "", "Excel (*.xlsx)")
        if not path:
            return

        wb = Workbook()
        ws = wb.active
        ws.title = "Total Regions"
        ws.append(self.headers)

        summ_col = self.headers.index("SUMM")
        total = 0.0

        for r in range(self.table.rowCount()):
            if self.table.isRowHidden(r):
                continue
            row_vals = []
            for c in range(self.table.columnCount()):
                it = self.table.item(r, c)
                row_vals.append(it.text() if it else "")
            ws.append(row_vals)
            try:
                total += float(self.table.item(r, summ_col).text() or 0)
            except Exception:
                pass

        month = self.month_picker.date().toString("yyyy-MM")
        ws.append([])
        ws.append([f"TOTAL MONTH SUM ({month})", total])
        wb.save(path)

    def closeEvent(self, event):
        event.ignore()
        self.hide()

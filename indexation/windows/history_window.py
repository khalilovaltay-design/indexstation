from __future__ import annotations
# =========================================================
# INDEXATION — HISTORY BASE (FINAL / SNAPSHOT READ-ONLY)
# =========================================================

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QLineEdit,
    QMessageBox, QFileDialog,
    QAbstractItemView
)
from openpyxl import Workbook

from core.db import get_db


class HistoryWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("History Base — INDEXATION (Snapshot)")
        self.resize(1850, 800)
        self.headers = []
        self._build_ui()
        self._load_data()

    def _build_ui(self):
        cw = QWidget(self)
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)

        top = QHBoxLayout()
        top.addWidget(QLabel("FIND:"))
        self.find_edit = QLineEdit()
        self.find_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.find_edit)

        self.sum_label = QLabel("SUM: 0")
        self.sum_label.setStyleSheet("font-weight:bold")
        top.addWidget(self.sum_label)
        layout.addLayout(top)

        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table)

        btns = QHBoxLayout()
        b_exp = QPushButton("📤 Export Excel (Audit)")
        b_exp.clicked.connect(self._export_excel)
        btns.addWidget(b_exp)

        b_del = QPushButton("🗑 Delete Row (History only)")
        b_del.clicked.connect(self._delete_rows)
        btns.addWidget(b_del)

        layout.addLayout(btns)

    def _load_data(self):
        with get_db() as db:
            cols = db.execute("PRAGMA table_info(recepts_history)").fetchall()
            product_cols = [c["name"] for c in cols if c["name"].lower().startswith("product_")]

            self.headers = [
                "doctor_id", "doctor", "object", "spec", "kat",
                "city", "region", "coefficient", "status"
            ] + product_cols + ["summary", "date", "ts"]

            self.table.setColumnCount(len(self.headers))
            self.table.setHorizontalHeaderLabels(self.headers)

            select_cols = ", ".join(self.headers)
            rows = db.execute(f"SELECT {select_cols} FROM recepts_history ORDER BY ts DESC").fetchall()

        self.table.setRowCount(0)
        total = 0.0
        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            for c, key in enumerate(self.headers):
                v = row[key] if key in row.keys() else ""
                self.table.setItem(r, c, QTableWidgetItem("" if v is None else str(v)))
            try:
                total += float(row["summary"] or 0)
            except Exception:
                pass

        self.sum_label.setText(f"SUM: {total:.2f}")

    def _apply_filter(self, text: str):
        t = (text or "").lower()
        sum_col = self.headers.index("summary")
        visible_sum = 0.0
        for r in range(self.table.rowCount()):
            visible = any(
                t in (self.table.item(r, c).text().lower() if self.table.item(r, c) else "")
                for c in range(self.table.columnCount())
            )
            self.table.setRowHidden(r, not visible)
            if visible:
                try:
                    visible_sum += float(self.table.item(r, sum_col).text() or 0)
                except Exception:
                    pass
        self.sum_label.setText(f"SUM: {visible_sum:.2f}")

    def _delete_rows(self):
        rows = sorted({i.row() for i in self.table.selectedItems()}, reverse=True)
        if not rows:
            return
        if QMessageBox.question(self, "Confirm", "Delete selected history rows?") != QMessageBox.Yes:
            return

        ts_col = self.headers.index("ts")
        with get_db() as db:
            try:
                db.execute("BEGIN")
                for r in rows:
                    ts = self.table.item(r, ts_col).text()
                    db.execute("DELETE FROM recepts_history WHERE ts = ?", (ts,))
                db.commit()
            except Exception as e:
                db.rollback()
                QMessageBox.critical(self, "Error", str(e))
                return

        self._load_data()

    def _export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export History", "", "Excel (*.xlsx)")
        if not path:
            return
        wb = Workbook()
        ws = wb.active
        ws.append(self.headers)

        sum_col = self.headers.index("summary")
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
                total += float(self.table.item(r, sum_col).text() or 0)
            except Exception:
                pass

        ws.append([])
        ws.append(["TOTAL", total])
        wb.save(path)

    def closeEvent(self, event):
        event.ignore()
        self.hide()

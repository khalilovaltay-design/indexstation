from __future__ import annotations
# =========================================================
# INDEXATION — PRODUCTS BASE (FINAL)
# =========================================================

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QMessageBox, QLabel, QLineEdit,
    QAbstractItemView
)
from PySide6.QtCore import Qt

from core.db import get_db, make_unique_product_col_key


class ProductsBaseWindow(QMainWindow):
    HEADERS = ["ID", "Brand (Display Name)", "DB Column Key", "Active (1/0)", "Sort Order"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Products Base — INDEXATION")
        self.resize(1100, 650)

        self._build_ui()
        self._load()

    def _build_ui(self):
        cw = QWidget(self)
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)

        top = QHBoxLayout()
        top.addWidget(QLabel("FIND:"))
        self.find_edit = QLineEdit()
        self.find_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.find_edit)
        layout.addLayout(top)

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.AllEditTriggers)
        layout.addWidget(self.table)

        btns = QHBoxLayout()

        b_add = QPushButton("➕ Add Row")
        b_add.clicked.connect(self._add_row)
        btns.addWidget(b_add)

        b_del = QPushButton("🗑 Delete Row")
        b_del.clicked.connect(self._delete_rows)
        btns.addWidget(b_del)

        b_save = QPushButton("💾 SAVE")
        b_save.clicked.connect(self._save)
        btns.addWidget(b_save)

        layout.addLayout(btns)

    def _load(self):
        self.table.blockSignals(True)
        self.table.setRowCount(0)

        with get_db() as db:
            rows = db.execute("""
                SELECT id, display_name, col_key, is_active, sort_order
                FROM products_base
                ORDER BY sort_order ASC, display_name ASC
            """).fetchall()

        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = [row["id"], row["display_name"], row["col_key"], row["is_active"], row["sort_order"]]
            for c, v in enumerate(vals):
                it = QTableWidgetItem("" if v is None else str(v))
                if c in (0, 2):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(r, c, it)

        self.table.blockSignals(False)

    def _add_row(self):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, self._ro_item(""))
        self.table.setItem(r, 1, QTableWidgetItem(""))
        self.table.setItem(r, 2, self._ro_item(""))
        self.table.setItem(r, 3, QTableWidgetItem("1"))
        self.table.setItem(r, 4, QTableWidgetItem("0"))

    def _delete_rows(self):
        rows = sorted({i.row() for i in self.table.selectedItems()}, reverse=True)
        if not rows:
            return
        if QMessageBox.question(self, "Confirm", "Delete selected products?") != QMessageBox.Yes:
            return

        with get_db() as db:
            try:
                db.execute("BEGIN")
                for r in rows:
                    pid = (self._cell(r, 0) or "").strip()
                    if pid:
                        db.execute("DELETE FROM products_base WHERE id = ?", (pid,))
                db.commit()
            except Exception as e:
                db.rollback()
                QMessageBox.critical(self, "Error", str(e))
                return

        self._load()

    def _save(self):
        with get_db() as db:
            try:
                db.execute("BEGIN")
                for r in range(self.table.rowCount()):
                    pid = (self._cell(r, 0) or "").strip()
                    name = (self._cell(r, 1) or "").strip()
                    active = (self._cell(r, 3) or "1").strip()
                    order = (self._cell(r, 4) or "0").strip()

                    if not name:
                        continue

                    active_i = 1 if active in ("1", "true", "True", "yes", "YES") else 0
                    try:
                        order_i = int(order)
                    except Exception:
                        order_i = 0

                    if pid:
                        db.execute("""
                            UPDATE products_base
                            SET display_name=?, is_active=?, sort_order=?
                            WHERE id=?
                        """, (name, active_i, order_i, pid))
                    else:
                        col_key = make_unique_product_col_key(db, name)
                        db.execute("""
                            INSERT INTO products_base (display_name, col_key, is_active, sort_order)
                            VALUES (?,?,?,?)
                        """, (name, col_key, active_i, order_i))
                db.commit()
            except Exception as e:
                db.rollback()
                QMessageBox.critical(self, "Error", str(e))
                return

        QMessageBox.information(self, "Saved", "Products saved successfully.")
        self._load()

    def _apply_filter(self, text: str):
        t = (text or "").lower()
        for r in range(self.table.rowCount()):
            visible = any(
                t in (self._cell(r, c) or "").lower()
                for c in range(self.table.columnCount())
            )
            self.table.setRowHidden(r, not visible)

    def _cell(self, r: int, c: int) -> str:
        it = self.table.item(r, c)
        return it.text() if it else ""

    def _ro_item(self, s: str) -> QTableWidgetItem:
        it = QTableWidgetItem(s)
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        return it

    def closeEvent(self, event):
        event.ignore()
        self.hide()

from core.db import (
    get_db,
    build_doctor_id,
    reset_doctor_codes,
    display_doctor_id,
)
from __future__ import annotations
# =========================================================
# FINAL INDEX — DOCTORS BASE (B VARIANT + A IMPORT THREAD)
# - DB keeps FULL ID: 0000101001
# - UI shows SHORT ID: 0101001
# - Import Excel runs in background (QThread) => NO beachball
# - Progress dialog + Cancel
# - Import: APPEND, and DOES NOT set IDs (IDs generated only on SAVE)
# =========================================================

from typing import Dict, List, Tuple

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QMessageBox, QLabel, QLineEdit,
    QFileDialog, QAbstractItemView, QProgressDialog
)
from PySide6.QtCore import Qt, QTimer, QObject, QThread, Signal, Slot
from openpyxl import load_workbook, Workbook




# =========================================================
# Worker (runs in background thread)
# =========================================================
class ExcelImportWorker(QObject):
    chunk_ready = Signal(object)         # list[list[str]]
    progress = Signal(int, int, int)     # scanned_rows, total_est, imported_rows
    finished = Signal(int)              # imported_rows
    canceled = Signal(int)              # imported_rows
    error = Signal(str)

    def __init__(self, path: str, columns: int, chunk_size: int = 200):
        super().__init__()
        self.path = path
        self.columns = columns
        self.chunk_size = max(50, int(chunk_size))
        self._cancel = False

    @Slot()
    def request_cancel(self):
        self._cancel = True

    @Slot()
    def run(self):
        try:
            wb = load_workbook(self.path, read_only=True, data_only=True)
            ws = wb.active

            total_est = max(int(ws.max_row or 0) - 1, 0)  # rough estimate
            scanned = 0
            imported = 0

            chunk: List[List[str]] = []

            for row in ws.iter_rows(min_row=2, values_only=True):
                if self._cancel:
                    break

                scanned += 1

                if not row or not any(row):
                    if scanned % 200 == 0:
                        self.progress.emit(scanned, total_est, imported)
                    continue

                vals = [("" if v is None else str(v)).strip() for v in row[:self.columns]]
                chunk.append(vals)

                if len(chunk) >= self.chunk_size:
                    self.chunk_ready.emit(chunk)
                    imported += len(chunk)
                    chunk = []

                if scanned % 200 == 0:
                    self.progress.emit(scanned, total_est, imported)

            if chunk:
                self.chunk_ready.emit(chunk)
                imported += len(chunk)

            self.progress.emit(scanned, total_est, imported)

            if self._cancel:
                self.canceled.emit(imported)
            else:
                self.finished.emit(imported)

        except Exception as e:
            self.error.emit(str(e))


# =========================================================
# Main Window
# =========================================================
class DoctorsBaseWindow(QMainWindow):
    HEADERS = [
        "ID", "Doctor", "Object", "Spec", "Kat",
        "City", "Region", "Coefficient", "Tel", "Birthday", "Status"
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Doctors Base — Final index (B + Thread Import)")
        self.resize(1700, 800)

        self._in_dup = False

        # import thread objects
        self._import_thread: QThread | None = None
        self._import_worker: ExcelImportWorker | None = None
        self._import_progress: QProgressDialog | None = None
        self._imported_count: int = 0

        # controls list to disable during import
        self._controls: List[QWidget] = []

        self._build_ui()
        self._load_from_db()
        self._check_duplicates()

    # ---------------- UI ----------------
    def _build_ui(self):
        cw = QWidget(self)
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)

        self.alert = QLabel("")
        self.alert.setStyleSheet("color:red;font-weight:bold")
        layout.addWidget(self.alert)

        find = QHBoxLayout()
        find.addWidget(QLabel("FIND:"))
        self.find_edit = QLineEdit()
        self.find_edit.textChanged.connect(self._apply_filter)
        find.addWidget(self.find_edit)
        layout.addLayout(find)
        self._controls.append(self.find_edit)

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)
        self._controls.append(self.table)

        btns = QHBoxLayout()

        self.btn_add = self._btn(btns, "➕ Add Row", self._add_row)
        self.btn_delete = self._btn(btns, "🗑 Delete Row (Immediate)", self._delete_rows_immediate)
        self.btn_clear = self._btn(btns, "🧨 Clear All (Restart 0)", self._clear_all_restart)

        self.btn_import = self._btn(btns, "📥 Import Excel (Append — Thread)", self._import_excel_append_no_ids_threaded)
        self.btn_export = self._btn(btns, "📤 Export Excel (FULL IDs)", self._export_excel_full_ids)
        self.btn_save = self._btn(btns, "💾 SAVE (Generate IDs + Replace DB)", self._save_generate_ids_replace_db)

        layout.addLayout(btns)

        self._controls.extend([self.btn_add, self.btn_delete, self.btn_clear, self.btn_import, self.btn_export, self.btn_save])

    def _btn(self, layout, text, slot):
        b = QPushButton(text)
        b.clicked.connect(slot)
        layout.addWidget(b)
        return b

    def _set_controls_enabled(self, enabled: bool):
        for w in self._controls:
            try:
                w.setEnabled(enabled)
            except Exception:
                pass

    # ---------------- LOAD ----------------
    def _load_from_db(self):
        self.table.blockSignals(True)
        self.table.setRowCount(0)

        with get_db() as db:
            rows = db.execute("""
                SELECT id, doctor, object, spec, kat, city, region,
                       coefficient, tel, birthday, status
                FROM doctors_base
                ORDER BY id
            """).fetchall()

        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)

            full_id = (row["id"] or "").strip()
            disp_id = display_doctor_id(full_id)

            id_item = QTableWidgetItem(disp_id)
            id_item.setFlags(id_item.flags() & ~Qt.ItemIsEditable)
            id_item.setToolTip(full_id)
            id_item.setData(Qt.UserRole, full_id)
            self.table.setItem(r, 0, id_item)

            vals = [
                row["doctor"], row["object"], row["spec"], row["kat"],
                row["city"], row["region"], row["coefficient"],
                row["tel"], row["birthday"], row["status"]
            ]
            for c, v in enumerate(vals, start=1):
                it = QTableWidgetItem("" if v is None else str(v))
                self.table.setItem(r, c, it)

        self.table.blockSignals(False)

    # ---------------- ADD ROW ----------------
    def _add_row(self):
        r = self.table.rowCount()
        self.table.insertRow(r)

        id_item = QTableWidgetItem("")  # empty until SAVE generates
        id_item.setFlags(id_item.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(r, 0, id_item)

        # defaults
        self._set_cell(r, 7, "1.0")
        self._set_cell(r, 10, "active")

        self._check_duplicates()

    # ---------------- DELETE IMMEDIATE ----------------
    def _delete_rows_immediate(self):
        rows = sorted({i.row() for i in self.table.selectedItems()}, reverse=True)
        if not rows:
            return
        if QMessageBox.question(self, "Confirm", "Delete selected rows NOW?") != QMessageBox.Yes:
            return

        full_ids = []
        for r in rows:
            it = self.table.item(r, 0)
            full = it.data(Qt.UserRole) if it else None
            if full:
                full_ids.append(str(full))

        if full_ids:
            with get_db() as db:
                try:
                    db.execute("BEGIN")
                    for fid in full_ids:
                        db.execute("DELETE FROM doctors_base WHERE id=?", (fid,))
                    db.commit()
                except Exception as e:
                    db.rollback()
                    QMessageBox.critical(self, "Delete error", str(e))
                    return

        for r in rows:
            self.table.removeRow(r)

        self._check_duplicates()

    # ---------------- CLEAR ALL RESET 0 ----------------
    def _clear_all_restart(self):
        if QMessageBox.question(
            self,
            "Confirm",
            "Restart Doctors codes from 0?\n(Deletes doctors + resets city/region sequences)"
        ) != QMessageBox.Yes:
            return

        with get_db() as db:
            try:
                db.execute("BEGIN")
                reset_doctor_codes(db)
                db.commit()
            except Exception as e:
                db.rollback()
                QMessageBox.critical(self, "Error", str(e))
                return

        self.table.setRowCount(0)
        self.alert.setText("")

    # =========================================================
    # IMPORT (THREAD) — APPEND, IGNORE ID COLUMN
    # =========================================================
    def _import_excel_append_no_ids_threaded(self):
        if self._import_thread and self._import_thread.isRunning():
            QMessageBox.information(self, "Import", "Import is already running.")
            return

        path, _ = QFileDialog.getOpenFileName(self, "Import Doctors Excel", "", "Excel (*.xlsx)")
        if not path:
            return

        self._imported_count = 0
        self._set_controls_enabled(False)

        # Progress dialog (cancelable)
        self._import_progress = QProgressDialog("Reading Excel…", "Cancel", 0, 0, self)
        self._import_progress.setWindowTitle("Importing…")
        self._import_progress.setWindowModality(Qt.WindowModal)
        self._import_progress.setMinimumDuration(0)
        self._import_progress.setAutoClose(False)
        self._import_progress.setAutoReset(False)
        self._import_progress.show()

        # Worker + Thread
        self._import_thread = QThread(self)
        self._import_worker = ExcelImportWorker(path=path, columns=len(self.HEADERS), chunk_size=200)
        self._import_worker.moveToThread(self._import_thread)

        # wiring
        self._import_thread.started.connect(self._import_worker.run)
        self._import_progress.canceled.connect(self._cancel_import)

        self._import_worker.chunk_ready.connect(self._on_import_chunk)
        self._import_worker.progress.connect(self._on_import_progress)
        self._import_worker.finished.connect(self._on_import_finished)
        self._import_worker.canceled.connect(self._on_import_canceled)
        self._import_worker.error.connect(self._on_import_error)

        # ensure thread stops
        self._import_worker.finished.connect(self._import_thread.quit)
        self._import_worker.canceled.connect(self._import_thread.quit)
        self._import_worker.error.connect(self._import_thread.quit)
        self._import_thread.finished.connect(self._cleanup_import)

        self._import_thread.start()

    def _cancel_import(self):
        if self._import_worker:
            self._import_worker.request_cancel()
        if self._import_progress:
            self._import_progress.setLabelText("Canceling… please wait")

    @Slot(object)
    def _on_import_chunk(self, chunk_obj):
        """
        UI thread: append chunk to table.
        chunk_obj = list[list[str]]
        """
        chunk: List[List[str]] = chunk_obj or []
        if not chunk:
            return

        self.table.blockSignals(True)
        self.table.setUpdatesEnabled(False)
        try:
            for vals in chunk:
                r = self.table.rowCount()
                self.table.insertRow(r)

                # ID always empty on import
                id_item = QTableWidgetItem("")
                id_item.setFlags(id_item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(r, 0, id_item)

                # Fill columns 1..end from Excel
                for c in range(1, len(self.HEADERS)):
                    v = vals[c] if c < len(vals) else ""
                    # defaults
                    if c == 7 and not str(v).strip():
                        v = "1.0"
                    if c == 10 and not str(v).strip():
                        v = "active"
                    self.table.setItem(r, c, QTableWidgetItem("" if v is None else str(v)))

            self._imported_count += len(chunk)

        finally:
            self.table.setUpdatesEnabled(True)
            self.table.blockSignals(False)

    @Slot(int, int, int)
    def _on_import_progress(self, scanned: int, total_est: int, imported_so_far: int):
        if not self._import_progress:
            return

        # switch from "busy" to numeric progress when we have estimate
        if total_est and self._import_progress.maximum() == 0:
            self._import_progress.setRange(0, total_est)

        if self._import_progress.maximum() > 0:
            self._import_progress.setValue(min(scanned, self._import_progress.maximum()))

        self._import_progress.setLabelText(
            f"Reading Excel… scanned: {scanned}/{total_est if total_est else '?'} | imported: {self._imported_count}"
        )

    @Slot(int)
    def _on_import_finished(self, imported: int):
        # finalize
        if self._import_progress:
            self._import_progress.setValue(self._import_progress.maximum() if self._import_progress.maximum() else 0)
            self._import_progress.close()

        self._set_controls_enabled(True)
        self._check_duplicates()
        QMessageBox.information(self, "Import", f"Import finished.\nImported rows: {imported}")

    @Slot(int)
    def _on_import_canceled(self, imported: int):
        if self._import_progress:
            self._import_progress.close()

        self._set_controls_enabled(True)
        self._check_duplicates()
        QMessageBox.information(self, "Import", f"Import canceled.\nImported rows: {imported}")

    @Slot(str)
    def _on_import_error(self, msg: str):
        if self._import_progress:
            self._import_progress.close()

        self._set_controls_enabled(True)
        QMessageBox.critical(self, "Import error", msg)

    def _cleanup_import(self):
        # called when thread finishes
        if self._import_worker:
            try:
                self._import_worker.deleteLater()
            except Exception:
                pass
        if self._import_thread:
            try:
                self._import_thread.deleteLater()
            except Exception:
                pass

        self._import_worker = None
        self._import_thread = None
        self._import_progress = None

    # ---------------- SAVE: GENERATE FULL IDs + REPLACE DB ----------------
    def _save_generate_ids_replace_db(self):
        with get_db() as db:
            try:
                db.execute("BEGIN")

                used_full_ids = set()

                # generate full IDs for empty rows
                for r in range(self.table.rowCount()):
                    full_id = self._get_full_id(r)
                    if not full_id:
                        city = self._cell(r, 5)
                        region = self._cell(r, 6)
                        full_id = build_doctor_id(db, city, region)
                        self._set_id_full(r, str(full_id))

                    if full_id in used_full_ids:
                        city = self._cell(r, 5)
                        region = self._cell(r, 6)
                        full_id = build_doctor_id(db, city, region)
                        self._set_id_full(r, str(full_id))

                    used_full_ids.add(full_id)

                # replace DB
                db.execute("DELETE FROM doctors_base")

                for r in range(self.table.rowCount()):
                    fid = self._get_full_id(r)
                    vals = (
                        fid,
                        self._cell(r, 1),
                        self._cell(r, 2),
                        self._cell(r, 3),
                        self._cell(r, 4),
                        self._cell(r, 5),
                        self._cell(r, 6),
                        self._to_float(self._cell(r, 7), 1.0),
                        self._cell(r, 8),
                        self._cell(r, 9),
                        self._cell(r, 10) or "active",
                    )
                    db.execute("""
                        INSERT INTO doctors_base
                        (id, doctor, object, spec, kat, city, region, coefficient, tel, birthday, status)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    """, vals)

                db.commit()

            except Exception as e:
                db.rollback()
                QMessageBox.critical(self, "Save Error", str(e))
                return

        self._check_duplicates()
        QMessageBox.information(
            self,
            "Saved",
            "Saved.\nDB keeps FULL IDs (0000101001)\nUI shows SHORT IDs (0101001)."
        )

    # ---------------- EXPORT (FULL ID) ----------------
    def _export_excel_full_ids(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Doctors Excel", "", "Excel (*.xlsx)")
        if not path:
            return

        wb = Workbook()
        ws = wb.active
        ws.append(self.HEADERS)

        for r in range(self.table.rowCount()):
            row_vals = []
            row_vals.append(self._get_full_id(r))  # FULL ID
            for c in range(1, self.table.columnCount()):
                row_vals.append(self._cell(r, c))
            ws.append(row_vals)

        wb.save(path)
        QMessageBox.information(self, "Export", "Exported (FULL IDs).")

    # ---------------- DUPLICATE CHECK ----------------
    def _on_item_changed(self, _):
        if self._in_dup:
            return
        self._check_duplicates()

    def _check_duplicates(self):
        self._in_dup = True
        try:
            self.table.blockSignals(True)
            self._clear_colors()

            seen_id: Dict[str, int] = {}
            seen_combo: Dict[Tuple[str, str, str], int] = {}
            alerts: List[str] = []

            for r in range(self.table.rowCount()):
                id_disp = self._cell(r, 0)
                combo = (self._cell(r, 1), self._cell(r, 2), self._cell(r, 5))

                if id_disp:
                    if id_disp in seen_id:
                        self._mark_red(r); self._mark_red(seen_id[id_disp])
                        alerts.append(f"Duplicate ID (display): {id_disp}")
                    else:
                        seen_id[id_disp] = r

                if all(combo):
                    if combo in seen_combo:
                        self._mark_red(r); self._mark_red(seen_combo[combo])
                        alerts.append(f"Duplicate Doctor/Object/City: {combo}")
                    else:
                        seen_combo[combo] = r

            self.alert.setText("\n".join(sorted(set(alerts))))
        finally:
            self.table.blockSignals(False)
            self._in_dup = False

    def _clear_colors(self):
        for r in range(self.table.rowCount()):
            for c in range(self.table.columnCount()):
                it = self.table.item(r, c)
                if it:
                    it.setBackground(Qt.white)

    def _mark_red(self, row: int):
        for c in range(self.table.columnCount()):
            it = self.table.item(row, c)
            if it:
                it.setBackground(Qt.red)

    # ---------------- FILTER ----------------
    def _apply_filter(self, text: str):
        t = (text or "").lower()
        for r in range(self.table.rowCount()):
            visible = any(
                t in (self._cell(r, c) or "").lower()
                for c in range(self.table.columnCount())
            )
            self.table.setRowHidden(r, not visible)

    # ---------------- HELPERS ----------------
    def _cell(self, r: int, c: int) -> str:
        it = self.table.item(r, c)
        return it.text().strip() if it else ""

    def _set_cell(self, r: int, c: int, v: str):
        it = self.table.item(r, c)
        if not it:
            it = QTableWidgetItem("")
            self.table.setItem(r, c, it)
        it.setText("" if v is None else str(v))

    def _to_float(self, s: str, default: float) -> float:
        try:
            return float((s or "").replace(",", ".").strip())
        except Exception:
            return default

    def _set_id_full(self, row: int, full_id: str):
        disp = display_doctor_id(full_id)
        it = self.table.item(row, 0)
        if not it:
            it = QTableWidgetItem("")
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, it)
        it.setText(disp)
        it.setToolTip(full_id)
        it.setData(Qt.UserRole, full_id)

    def _get_full_id(self, row: int) -> str:
        it = self.table.item(row, 0)
        full = it.data(Qt.UserRole) if it else None
        return str(full) if full else ""

    # ---------------- FULLSCREEN BLACK OVERLAY FIX ----------------
    def closeEvent(self, event):
        event.ignore()

        # if import running -> cancel
        if self._import_thread and self._import_thread.isRunning():
            self._cancel_import()

        if self.isFullScreen() or self.isMaximized():
            self.showNormal()
        QTimer.singleShot(0, self.hide)

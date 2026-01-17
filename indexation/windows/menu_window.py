from __future__ import annotations

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout,
    QPushButton, QApplication, QLabel
)
from PySide6.QtCore import Qt

from windows.doctors_base_window import DoctorsBaseWindow
from windows.products_base_window import ProductsBaseWindow
from windows.recepts_base_window import ReceptsBaseWindow
from windows.history_window import HistoryWindow

from windows.analytics.total_recepts_cities_window import TotalReceptsCitiesWindow
from windows.analytics.total_recepts_regions_window import TotalReceptsRegionsWindow


class MenuWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("INDEXATION — Main Menu")
        self.resize(420, 620)
        self._windows = {}
        self._build_ui()

    def _build_ui(self):
        cw = QWidget(self)
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)
        layout.setAlignment(Qt.AlignTop)

        layout.addWidget(self._section("MASTER DATA"))
        self._add_btn(layout, "🧑‍⚕️ Doctors Base", "doctors", DoctorsBaseWindow)
        self._add_btn(layout, "📦 Products Base (Brands)", "products", ProductsBaseWindow)
        self._add_btn(layout, "🧾 Recepts Base", "recepts", ReceptsBaseWindow)
        self._add_btn(layout, "📚 History (Snapshot)", "history", HistoryWindow)

        layout.addSpacing(10)
        layout.addWidget(self._section("ANALYTICS"))
        self._add_btn(layout, "📊 Total Recepts — Cities", "total_cities", TotalReceptsCitiesWindow)
        self._add_btn(layout, "📊 Total Recepts — Regions", "total_regions", TotalReceptsRegionsWindow)

        layout.addSpacing(20)
        btn_exit = QPushButton("❌ Exit")
        btn_exit.clicked.connect(QApplication.quit)
        layout.addWidget(btn_exit)

    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("font-weight:bold; margin-top:8px; margin-bottom:4px;")
        return lbl

    def _add_btn(self, layout, title: str, key: str, cls):
        btn = QPushButton(title)
        btn.clicked.connect(lambda: self._open_window(key, cls))
        layout.addWidget(btn)

    def _open_window(self, key: str, cls):
        if key not in self._windows:
            self._windows[key] = cls()
        self._windows[key].show()
        self._windows[key].raise_()
        self._windows[key].activateWindow()

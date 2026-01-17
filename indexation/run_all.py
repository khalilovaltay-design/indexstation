#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

# =========================================================
# PROJECT ROOT FIX
# This guarantees that "core" is importable everywhere
# =========================================================

THIS_FILE = os.path.abspath(__file__)
PROJECT_ROOT = os.path.dirname(THIS_FILE)          # indexation/
PARENT_ROOT = os.path.dirname(PROJECT_ROOT)        # INDEXSATION/

# Ensure both roots are visible (safe, idempotent)
for p in (PARENT_ROOT, PROJECT_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

# =========================================================
# START APPLICATION
# =========================================================

def main():
    """
    Single entry point for desktop app.
    Always use this file to run the project.
    """
    from windows.doctors_base_window import DoctorsBaseWindow
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    w = DoctorsBaseWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

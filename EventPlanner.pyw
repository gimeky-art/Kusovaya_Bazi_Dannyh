"""
Точка запуска ИС «EventPlanner» без открытия окна командной строки.
Достаточно открыть этот файл двойным кликом в Проводнике Windows.
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox

# Гарантируем, что папка проекта в sys.path
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

try:
    import matplotlib  # noqa: F401
except ImportError:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "Не установлена библиотека matplotlib",
        "Для отображения диаграмм требуется библиотека matplotlib.\n\n"
        "Запустите один раз файл install_and_run.bat двойным кликом — "
        "он автоматически установит всё необходимое и откроет приложение.",
    )
    sys.exit(1)

from main import EventPlannerApp

if __name__ == "__main__":
    app = EventPlannerApp()
    app.mainloop()

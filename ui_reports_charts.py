"""
Модуль вкладок «Отчёты и SQL-запросы» (8 выходных документов)
и «Аналитика и диаграммы» (4 графика matplotlib).
"""

import tkinter as tk
from datetime import date, timedelta
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Tuple

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from charts import CHART_TYPES, build_chart
from database import EventPlannerDB
from reports import REPORT_CATALOG, export_table_to_csv, run_report


class ReportsFrame(ttk.Frame):
    """Вкладка формирования 8 выходных отчётов, просмотра SQL и экспорта в CSV."""

    def __init__(self, parent: tk.Widget, db: EventPlannerDB):
        super().__init__(parent, padding=10)
        self.db = db
        self.current_headers: List[str] = []
        self.current_rows: List[Tuple[Any, ...]] = []
        self.current_sql: str = ""
        self.report_by_title: Dict[str, Dict[str, Any]] = {r["title"]: r for r in REPORT_CATALOG}
        self._build_ui()
        self._on_report_change()

    def _build_ui(self) -> None:
        top = ttk.LabelFrame(self, text=" Выбор выходного документа (SQL-запроса) и параметров ", padding=8)
        top.pack(fill="x", pady=(0, 8))

        row1 = ttk.Frame(top)
        row1.pack(fill="x", pady=2)
        ttk.Label(row1, text="Отчёт:").pack(side="left", padx=(0, 6))
        self.v_report = tk.StringVar(value=REPORT_CATALOG[0]["title"])
        cmb = ttk.Combobox(
            row1, textvariable=self.v_report,
            values=[r["title"] for r in REPORT_CATALOG],
            state="readonly", width=62,
        )
        cmb.pack(side="left", padx=4)
        cmb.bind("<<ComboboxSelected>>", self._on_report_change)

        ttk.Button(row1, text="Сформировать", command=self.execute_current_report).pack(side="left", padx=6)
        ttk.Button(row1, text="Показать SQL", command=self._show_sql_popup).pack(side="left", padx=3)
        ttk.Button(row1, text="Экспорт в CSV", command=self._export_csv).pack(side="right", padx=3)

        self.lbl_meta = ttk.Label(top, text="", foreground="#334155", wraplength=1050)
        self.lbl_meta.pack(fill="x", pady=(4, 4))

        # Панель динамических параметров
        self.params_bar = ttk.Frame(top)
        self.params_bar.pack(fill="x", pady=(2, 0))

        self.v_status = tk.StringVar(value="Все")
        self.v_date = tk.StringVar(value=(date.today() + timedelta(days=7)).strftime("%Y-%m-%d"))
        self.v_start = tk.StringVar(value="18:00")
        self.v_end = tk.StringVar(value="23:00")
        self.v_guests = tk.StringVar(value="50")
        self.v_date_from = tk.StringVar(value=(date.today() - timedelta(days=90)).strftime("%Y-%m-%d"))
        self.v_date_to = tk.StringVar(value=(date.today() + timedelta(days=120)).strftime("%Y-%m-%d"))
        self.v_keyword = tk.StringVar(value="Джаз")

        # Таблица результатов
        tbl_wrap = ttk.Frame(self)
        tbl_wrap.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(tbl_wrap, show="headings")
        vsb = ttk.Scrollbar(tbl_wrap, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tbl_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tbl_wrap.rowconfigure(0, weight=1)
        tbl_wrap.columnconfigure(0, weight=1)

        self.lbl_count = ttk.Label(self, text="Записей: 0", foreground="#475569")
        self.lbl_count.pack(anchor="w", pady=(6, 0))

    def _on_report_change(self, _e=None) -> None:
        meta = self.report_by_title[self.v_report.get()]
        self.lbl_meta.config(text=f"Тип SQL-запроса: {meta['sql_types']}.  {meta['description']}")

        for w in self.params_bar.winfo_children():
            w.destroy()

        p_list = meta["params"]
        if not p_list:
            ttk.Label(self.params_bar, text="Статический запрос (параметры не требуются).", foreground="#64748b").pack(side="left")
        else:
            if "status" in p_list:
                ttk.Label(self.params_bar, text="Статус:").pack(side="left", padx=(0, 4))
                ttk.Combobox(
                    self.params_bar, textvariable=self.v_status,
                    values=["Все", "Подтверждён", "Завершён", "Отменён"],
                    state="readonly", width=15,
                ).pack(side="left", padx=(0, 10))
            if "date" in p_list:
                ttk.Label(self.params_bar, text="Дата (ГГГГ-ММ-ДД):").pack(side="left", padx=(0, 4))
                ttk.Entry(self.params_bar, textvariable=self.v_date, width=12).pack(side="left", padx=(0, 10))
            if "start_time" in p_list:
                ttk.Label(self.params_bar, text="С:").pack(side="left", padx=(0, 3))
                ttk.Entry(self.params_bar, textvariable=self.v_start, width=6).pack(side="left", padx=(0, 8))
            if "end_time" in p_list:
                ttk.Label(self.params_bar, text="По:").pack(side="left", padx=(0, 3))
                ttk.Entry(self.params_bar, textvariable=self.v_end, width=6).pack(side="left", padx=(0, 10))
            if "guests" in p_list:
                ttk.Label(self.params_bar, text="Гостей:").pack(side="left", padx=(0, 4))
                ttk.Entry(self.params_bar, textvariable=self.v_guests, width=6).pack(side="left", padx=(0, 10))
            if "date_from" in p_list:
                ttk.Label(self.params_bar, text="Период с:").pack(side="left", padx=(0, 4))
                ttk.Entry(self.params_bar, textvariable=self.v_date_from, width=12).pack(side="left", padx=(0, 8))
            if "date_to" in p_list:
                ttk.Label(self.params_bar, text="по:").pack(side="left", padx=(0, 4))
                ttk.Entry(self.params_bar, textvariable=self.v_date_to, width=12).pack(side="left", padx=(0, 10))
            if "keyword" in p_list:
                ttk.Label(self.params_bar, text="Ключевое слово (клиент, жанр, исполнитель, стоп-лист):").pack(side="left", padx=(0, 6))
                ttk.Entry(self.params_bar, textvariable=self.v_keyword, width=28).pack(side="left", padx=(0, 10))

        self.execute_current_report()

    def execute_current_report(self) -> None:
        meta = self.report_by_title[self.v_report.get()]
        try:
            guests_int = int(self.v_guests.get().strip()) if self.v_guests.get().strip() else 1
        except ValueError:
            messagebox.showwarning("Параметр", "Количество гостей должно быть целым числом.")
            return

        params = {
            "status": self.v_status.get(),
            "date": self.v_date.get().strip(),
            "start_time": self.v_start.get().strip(),
            "end_time": self.v_end.get().strip(),
            "guests": guests_int,
            "date_from": self.v_date_from.get().strip(),
            "date_to": self.v_date_to.get().strip(),
            "keyword": self.v_keyword.get().strip(),
        }

        headers, rows, sql = run_report(self.db, meta["key"], params)
        self.current_headers = headers
        self.current_rows = rows
        self.current_sql = sql

        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = headers
        for h in headers:
            self.tree.heading(h, text=h)
            is_num = any(tok in h for tok in ("₽", "%", "№", "Гостей", "Столов", "Порций", "Стаж", "Мероприятий", "Проведено", "Запланировано", "Обслужено", "вес"))
            self.tree.column(h, width=max(95, min(220, len(h) * 10 + 25)), anchor=("e" if is_num else "w"))

        for row in rows:
            formatted = [
                f"{val:,.2f}" if isinstance(val, float) else ("" if val is None else str(val))
                for val in row
            ]
            self.tree.insert("", "end", values=formatted)

        self.lbl_count.config(text=f"Найдено записей: {len(rows)}")

    def _show_sql_popup(self) -> None:
        win = tk.Toplevel(self)
        win.title("Текст SQL-запроса")
        win.geometry("760x420")
        txt = tk.Text(win, font=("Consolas", 10), wrap="word", padx=10, pady=10)
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", self.current_sql)
        txt.configure(state="disabled")
        ttk.Button(win, text="Закрыть", command=win.destroy).pack(pady=6)

    def _export_csv(self) -> None:
        if not self.current_headers:
            return
        filepath = filedialog.asksaveasfilename(
            title="Сохранить отчёт в CSV",
            defaultextension=".csv",
            filetypes=[("CSV (Excel)", "*.csv"), ("Все файлы", "*.*")],
        )
        if not filepath:
            return
        export_table_to_csv(filepath, self.current_headers, self.current_rows)
        messagebox.showinfo("Экспорт завершён", f"Отчёт успешно сохранён:\n{filepath}")


class ChartsFrame(ttk.Frame):
    """Вкладка построения аналитических графиков и диаграмм (matplotlib)."""

    def __init__(self, parent: tk.Widget, db: EventPlannerDB):
        super().__init__(parent, padding=10)
        self.db = db
        self.current_fig = None
        self.canvas_widget = None
        self.label_to_key = {label: key for key, label in CHART_TYPES}
        self._build_ui()
        self.render_chart()

    def _build_ui(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))

        ttk.Label(bar, text="Диаграмма:").pack(side="left", padx=(0, 6))
        self.v_chart = tk.StringVar(value=CHART_TYPES[0][1])
        cmb = ttk.Combobox(
            bar, textvariable=self.v_chart,
            values=[label for _, label in CHART_TYPES],
            state="readonly", width=48,
        )
        cmb.pack(side="left", padx=4)
        cmb.bind("<<ComboboxSelected>>", lambda e: self.render_chart())

        ttk.Button(bar, text="Обновить график", command=self.render_chart).pack(side="left", padx=6)
        ttk.Button(bar, text="Сохранить график (PNG)", command=self._save_png).pack(side="right", padx=4)

        self.plot_area = ttk.Frame(self, relief="sunken", borderwidth=1)
        self.plot_area.pack(fill="both", expand=True)

    def render_chart(self) -> None:
        for w in self.plot_area.winfo_children():
            w.destroy()
        key = self.label_to_key[self.v_chart.get()]
        self.current_fig = build_chart(self.db, key)
        canvas = FigureCanvasTkAgg(self.current_fig, master=self.plot_area)
        canvas.draw()
        self.canvas_widget = canvas.get_tk_widget()
        self.canvas_widget.pack(fill="both", expand=True)

    def _save_png(self) -> None:
        if self.current_fig is None:
            return
        filepath = filedialog.asksaveasfilename(
            title="Сохранить диаграмму",
            defaultextension=".png",
            filetypes=[("Изображение PNG", "*.png")],
        )
        if not filepath:
            return
        self.current_fig.savefig(filepath, dpi=150, bbox_inches="tight")
        messagebox.showinfo("Сохранено", f"Диаграмма сохранена в файл:\n{filepath}")

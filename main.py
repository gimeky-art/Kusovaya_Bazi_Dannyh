"""
Главный модуль приложения «EventPlanner — Заказ праздничного вечера».
Курсовой проект по дисциплине «Базы данных» (Тема 6).
Стек: Python 3 + Tkinter (ttk) + SQLite 3 (НФБК + триггеры + индексы + VIEW) + matplotlib.
"""

import os
import sqlite3
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from database import EventPlannerDB
from reports import generate_order_sheet_html
from ui_directories import (
    AppetizersDirectoryFrame,
    ClientsGenresFrame,
    HallsDirectoryFrame,
    HostsDirectoryFrame,
)
from ui_order_wizard import OrderWizardFrame
from ui_reports_charts import ChartsFrame, ReportsFrame


class EventPlannerApp(tk.Tk):
    """Главное окно ИС «EventPlanner»."""

    def __init__(self) -> None:
        super().__init__()
        self.title("EventPlanner — Информационная система заказа праздничного вечера")
        self.geometry("1260x760")
        self.minsize(1020, 620)

        # Глобальный перехват ошибок (чтобы в .pyw / .exe ошибки никогда не терялись молча)
        self.report_callback_exception = self._handle_tk_exception

        self.db = EventPlannerDB()
        self.selected_order_id: Optional[int] = None
        self._refreshing_orders: bool = False

        self._configure_styles()
        self._build_menu()
        self._build_tabs()
        self.refresh_orders_list()

    def _handle_tk_exception(self, exc_type, exc_value, exc_tb) -> None:
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        messagebox.showerror(
            "Ошибка выполнения операции",
            f"Произошла ошибка: {exc_value}\n\n"
            f"Подробности:\n{details[-600:]}",
        )

    # ------------------------------------------------------------------
    # Оформление интерфейса
    # ------------------------------------------------------------------
    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        for theme in ("vista", "clam", "default"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
        style.configure("Treeview", rowheight=25, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("TButton", padding=(8, 4))
        style.configure("TLabelframe.Label", font=("Segoe UI", 9, "bold"), foreground="#1e3a5f")

    # ------------------------------------------------------------------
    # Главное меню приложения
    # ------------------------------------------------------------------
    def _build_menu(self) -> None:
        menubar = tk.Menu(self)

        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label="Обновить все данные", command=self.refresh_all)
        m_file.add_separator()
        m_file.add_command(label="Сбросить демонстрационную БД", command=self._reset_demo_db)
        m_file.add_separator()
        m_file.add_command(label="Выход", command=self.destroy)
        menubar.add_cascade(label="Файл", menu=m_file)

        m_orders = tk.Menu(menubar, tearoff=0)
        m_orders.add_command(label="Реестр заказов", command=lambda: self.notebook.select(0))
        m_orders.add_command(label="Оформить новый заказ", command=self._open_new_order_wizard)
        m_orders.add_separator()
        m_orders.add_command(label="Подтвердить выбранный заказ", command=lambda: self._change_status("Подтверждён"))
        m_orders.add_command(label="Отметить завершённым", command=lambda: self._change_status("Завершён"))
        m_orders.add_command(label="Отменить выбранный заказ", command=lambda: self._change_status("Отменён"))
        m_orders.add_separator()
        m_orders.add_command(label="Бланк выбранного заказа (HTML)", command=self._export_order_html)
        menubar.add_cascade(label="Заказы", menu=m_orders)

        m_dirs = tk.Menu(menubar, tearoff=0)
        m_dirs.add_command(label="Залы и схемы рассадки", command=lambda: self.notebook.select(2))
        m_dirs.add_command(label="Ведущие", command=lambda: self.notebook.select(3))
        m_dirs.add_command(label="Меню стартовых закусок", command=lambda: self.notebook.select(4))
        m_dirs.add_command(label="Заказчики и музыкальные жанры", command=lambda: self.notebook.select(5))
        menubar.add_cascade(label="Справочники", menu=m_dirs)

        m_analytics = tk.Menu(menubar, tearoff=0)
        m_analytics.add_command(label="Отчёты и SQL-запросы (8 шт.)", command=lambda: self.notebook.select(6))
        m_analytics.add_command(label="Аналитические диаграммы (4 шт.)", command=lambda: self.notebook.select(7))
        menubar.add_cascade(label="Отчёты и аналитика", menu=m_analytics)

        m_help = tk.Menu(menubar, tearoff=0)
        m_help.add_command(label="Бизнес-правила и архитектура БД", command=self._show_about)
        menubar.add_cascade(label="Справка", menu=m_help)

        self.config(menu=menubar)

    # ------------------------------------------------------------------
    # Вкладки приложения
    # ------------------------------------------------------------------
    def _build_tabs(self) -> None:
        self.status_bar = ttk.Label(
            self,
            text="Готово к работе. БД: event_planner.db (SQLite 3)",
            relief="sunken",
            anchor="w",
            padding=(8, 3),
        )
        self.status_bar.pack(fill="x", side="bottom")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)

        # 0. Реестр заказов
        self.tab_orders = ttk.Frame(self.notebook, padding=10)
        self._build_orders_tab(self.tab_orders)
        self.notebook.add(self.tab_orders, text="Заказы мероприятий")

        # 1. Конструктор праздничного вечера
        self.tab_wizard = OrderWizardFrame(self.notebook, self.db, on_order_saved=self._after_order_saved)
        self.notebook.add(self.tab_wizard, text="Конструктор вечера")

        # 2–5. Справочники
        self.tab_halls = HallsDirectoryFrame(self.notebook, self.db, on_data_changed=self._on_ref_changed)
        self.notebook.add(self.tab_halls, text="Залы и рассадка")

        self.tab_hosts = HostsDirectoryFrame(self.notebook, self.db, on_data_changed=self._on_ref_changed)
        self.notebook.add(self.tab_hosts, text="Ведущие")

        self.tab_appetizers = AppetizersDirectoryFrame(self.notebook, self.db, on_data_changed=self._on_ref_changed)
        self.notebook.add(self.tab_appetizers, text="Меню закусок")

        self.tab_clients = ClientsGenresFrame(self.notebook, self.db, on_data_changed=self._on_ref_changed)
        self.notebook.add(self.tab_clients, text="Клиенты и жанры")

        # 6. Отчёты и SQL-запросы
        self.tab_reports = ReportsFrame(self.notebook, self.db)
        self.notebook.add(self.tab_reports, text="Отчёты и SQL")

        # 7. Диаграммы
        self.tab_charts = ChartsFrame(self.notebook, self.db)
        self.notebook.add(self.tab_charts, text="Диаграммы")

    # ------------------------------------------------------------------
    # Вкладка 0: Реестр заказов и карточка конфигурации
    # ------------------------------------------------------------------
    def _build_orders_tab(self, parent: ttk.Frame) -> None:
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x", pady=(0, 8))

        ttk.Label(toolbar, text="Статус:").pack(side="left", padx=(0, 4))
        self.v_ord_status = tk.StringVar(value="Все")
        cmb = ttk.Combobox(
            toolbar,
            textvariable=self.v_ord_status,
            values=["Все", "Подтверждён", "Завершён", "Отменён"],
            state="readonly",
            width=14,
        )
        cmb.pack(side="left", padx=(0, 10))
        cmb.bind("<<ComboboxSelected>>", lambda e: self.refresh_orders_list())

        ttk.Label(toolbar, text="Поиск:").pack(side="left", padx=(0, 4))
        self.v_ord_search = tk.StringVar()
        ent = ttk.Entry(toolbar, textvariable=self.v_ord_search, width=26)
        ent.pack(side="left", padx=(0, 10))
        ent.bind("<KeyRelease>", lambda e: self.refresh_orders_list())

        ttk.Button(toolbar, text="+ Новый заказ", command=self._open_new_order_wizard).pack(side="right", padx=3)
        ttk.Button(toolbar, text="Бланк заказа (HTML)", command=self._export_order_html).pack(side="right", padx=3)
        ttk.Button(toolbar, text="Редактировать", command=self._edit_selected_order).pack(side="right", padx=3)

        paned = ttk.Panedwindow(parent, orient="horizontal")
        paned.pack(fill="both", expand=True)

        # Левая панель — список заказов (сетка с вертикальным и горизонтальным скроллбарами)
        left = ttk.Frame(paned)
        paned.add(left, weight=5)

        cols = ("id", "date", "time", "title", "client", "hall", "guests", "total", "status")
        self.tree_orders = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for cid, txt, w, minw, anc in [
            ("id", "№", 34, 30, "center"),
            ("date", "Дата", 82, 75, "center"),
            ("time", "Время", 82, 75, "center"),
            ("title", "Мероприятие", 175, 110, "w"),
            ("client", "Заказчик", 125, 90, "w"),
            ("hall", "Зал", 110, 80, "w"),
            ("guests", "Гостей", 52, 45, "e"),
            ("total", "Итого, ₽", 78, 68, "e"),
            ("status", "Статус", 92, 82, "center"),
        ]:
            self.tree_orders.heading(cid, text=txt)
            self.tree_orders.column(cid, width=w, minwidth=minw, anchor=anc, stretch=True)

        # Цветовая маркировка строк по статусу заказа
        self.tree_orders.tag_configure("st_confirmed", background="#ecfdf5", foreground="#065f46")
        self.tree_orders.tag_configure("st_done", background="#eff6ff", foreground="#1e3a8a")
        self.tree_orders.tag_configure("st_cancelled", background="#fef2f2", foreground="#991b1b")

        vsb = ttk.Scrollbar(left, orient="vertical", command=self.tree_orders.yview)
        hsb = ttk.Scrollbar(left, orient="horizontal", command=self.tree_orders.xview)
        self.tree_orders.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree_orders.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)

        self.tree_orders.bind("<<TreeviewSelect>>", self._on_order_select)
        self.tree_orders.bind("<Double-1>", lambda e: self._edit_selected_order())

        # Правая панель — полная конфигурация выбранного заказа
        right = ttk.LabelFrame(paned, text=" Конфигурация выбранного заказа ", padding=8)
        paned.add(right, weight=3)

        # Сначала упаковываем блок кнопок снизу (side="bottom"), чтобы его никогда не обрезало
        act = ttk.Frame(right, padding=(0, 8, 0, 0))
        act.pack(side="bottom", fill="x")
        act.columnconfigure(0, weight=1)
        act.columnconfigure(1, weight=1)

        ttk.Button(
            act,
            text="Отметить завершённым",
            command=lambda: self._change_status("Завершён"),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(
            act,
            text="Отменить заказ",
            command=lambda: self._change_status("Отменён"),
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0), pady=2)
        ttk.Button(
            act,
            text="Вернуть в «Подтверждён»",
            command=lambda: self._change_status("Подтверждён"),
        ).grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(
            act,
            text="Удалить заказ",
            command=self._delete_selected_order,
        ).grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=2)

        # Текстовая карточка деталей с вертикальным скроллбаром
        txt_wrap = ttk.Frame(right)
        txt_wrap.pack(side="top", fill="both", expand=True)
        txt_vsb = ttk.Scrollbar(txt_wrap, orient="vertical")
        txt_vsb.pack(side="right", fill="y")

        self.txt_details = tk.Text(
            txt_wrap,
            wrap="word",
            font=("Segoe UI", 9),
            bg="#f8fafc",
            relief="flat",
            padx=6,
            pady=6,
            yscrollcommand=txt_vsb.set,
            height=10,
            width=36,
        )
        self.txt_details.pack(side="left", fill="both", expand=True)
        txt_vsb.config(command=self.txt_details.yview)
        self.txt_details.configure(state="disabled")

    # ------------------------------------------------------------------
    # Помощник получения выбранного заказа
    # ------------------------------------------------------------------
    def _get_selected_order_id(self) -> Optional[int]:
        sel = self.tree_orders.selection()
        if sel:
            try:
                oid = int(sel[0])
                self.selected_order_id = oid
                return oid
            except ValueError:
                pass
        return self.selected_order_id

    # ------------------------------------------------------------------
    # Обработчики событий
    # ------------------------------------------------------------------
    def refresh_orders_list(self, select_id: Optional[int] = None, status_note: str = "") -> None:
        self._refreshing_orders = True
        try:
            for r in self.tree_orders.get_children():
                self.tree_orders.delete(r)

            orders = self.db.get_orders(self.v_ord_status.get(), self.v_ord_search.get())
            tag_map = {
                "Подтверждён": "st_confirmed",
                "Завершён": "st_done",
                "Отменён": "st_cancelled",
            }
            for o in orders:
                tag = tag_map.get(o["status"], "")
                self.tree_orders.insert(
                    "",
                    "end",
                    iid=str(o["order_id"]),
                    tags=(tag,) if tag else (),
                    values=(
                        o["order_id"],
                        o["event_date"],
                        f"{o['start_time']}–{o['end_time']}",
                        o["event_title"],
                        o["client_name"],
                        o["hall_name"],
                        o["guests_count"],
                        f"{o['total_cost']:,.0f}",
                        o["status"],
                    ),
                )

            target_iid = None
            if select_id and self.tree_orders.exists(str(select_id)):
                target_iid = str(select_id)
            elif orders:
                target_iid = str(orders[0]["order_id"])

            if target_iid:
                self.tree_orders.selection_set(target_iid)
                self.tree_orders.focus(target_iid)
                self.tree_orders.see(target_iid)
                self.selected_order_id = int(target_iid)
                self._render_order_details(self.selected_order_id)
            else:
                self.selected_order_id = None
                self._set_details_text("Заказы по заданным условиям не найдены.")
        finally:
            self._refreshing_orders = False

        base_info = f"Отображено заказов: {len(orders)} | БД: {os.path.basename(self.db.db_path)}"
        self.status_bar.config(text=f"{status_note}   •   {base_info}" if status_note else base_info)

    def _on_order_select(self, _e=None) -> None:
        if self._refreshing_orders:
            return
        sel = self.tree_orders.selection()
        if not sel:
            self.selected_order_id = None
            return
        oid = int(sel[0])
        self.selected_order_id = oid
        self._render_order_details(oid)

    def _render_order_details(self, oid: int) -> None:
        d = self.db.get_order_full_details(oid)
        if not d:
            self._set_details_text("Заказ не найден.")
            return

        genres = ", ".join(g["name"] for g in d["genres"]) or "не указаны"
        app_lines = "\n".join(
            f"  • {a['name']} — {a['quantity']} порц. × {a['unit_price']:,.0f} ₽ = {a['subtotal']:,.0f} ₽"
            for a in d["appetizers"]
        ) or "  (не выбраны)"
        music = d["music"]
        per_guest = d["total_cost"] / max(d["guests_count"], 1)

        text = (
            f"ЗАКАЗ №{d['order_id']}   [{d['status'].upper()}]\n"
            f"«{d['event_title']}»\n"
            f"{'=' * 40}\n"
            f"Дата и время: {d['event_date']}, {d['start_time']} – {d['end_time']}\n"
            f"Гостей: {d['guests_count']} чел.\n"
            f"Заказчик: {d['client_name']} ({d['client_org']})\n"
            f"Телефон: {d['client_phone']}\n\n"
            f"ЗАЛ И РАССАДКА:\n"
            f"  Зал: {d['hall_name']} (до {d['hall_capacity']} чел.) — {d['hall_price']:,.0f} ₽\n"
            f"  Схема рассадки: {d['layout_name']} (столов: {d['tables_count']})\n"
            f"  Ведущий: {d['host_name']} — {d['host_fee']:,.0f} ₽\n\n"
            f"СТАРТОВЫЕ ЗАКУСКИ ({d['appetizers_total']:,.0f} ₽):\n"
            f"{app_lines}\n\n"
            f"МУЗЫКАЛЬНЫЕ ПРЕДПОЧТЕНИЯ:\n"
            f"  Жанры: {genres}\n"
            f"  Исполнители: {music.get('preferred_artists') or '—'}\n"
            f"  Стоп-лист: {music.get('unwanted_music') or '—'}\n"
            f"  Заметки диджею: {music.get('dj_notes') or '—'}\n\n"
            f"ПРИМЕЧАНИЯ: {d.get('notes') or '—'}\n"
            f"{'=' * 40}\n"
            f"ИТОГО: {d['total_cost']:,.2f} ₽  (≈ {per_guest:,.2f} ₽ / гость)"
        )
        self._set_details_text(text)

    def _set_details_text(self, text: str) -> None:
        self.txt_details.configure(state="normal")
        self.txt_details.delete("1.0", "end")
        self.txt_details.insert("1.0", text)
        self.txt_details.configure(state="disabled")

    def _open_new_order_wizard(self) -> None:
        self.tab_wizard.refresh_references()
        self.tab_wizard.reset_form()
        self.notebook.select(1)

    def _edit_selected_order(self) -> None:
        oid = self._get_selected_order_id()
        if not oid:
            messagebox.showwarning("Выбор заказа", "Сначала выберите заказ в таблице слева.")
            return
        self.tab_wizard.load_order_for_edit(oid)
        self.notebook.select(1)

    def _change_status(self, new_status: str) -> None:
        oid = self._get_selected_order_id()
        if not oid:
            messagebox.showwarning("Выбор заказа", "Сначала выберите заказ в таблице слева.")
            return

        current = self.db.fetch_one("SELECT status, event_title FROM event_orders WHERE order_id = ?", (oid,))
        if not current:
            messagebox.showwarning("Заказ не найден", f"Заказ №{oid} не найден в базе данных.")
            self.refresh_orders_list()
            return

        if current["status"] == new_status:
            self.status_bar.config(text=f"Заказ №{oid} уже имеет статус «{new_status}».")
            return

        try:
            self.db.update_order_status(oid, new_status)
        except sqlite3.Error as exc:
            messagebox.showerror("Не удалось изменить статус", str(exc))
            return

        self.refresh_all(
            select_order_id=oid,
            status_note=f"Заказ №{oid} переведён в статус «{new_status}»",
        )

    def _delete_selected_order(self) -> None:
        oid = self._get_selected_order_id()
        if not oid:
            messagebox.showwarning("Выбор заказа", "Сначала выберите заказ в таблице слева.")
            return
        if not messagebox.askyesno("Удаление заказа", f"Удалить заказ №{oid} безвозвратно?"):
            return
        try:
            self.db.delete_order(oid)
        except sqlite3.Error as exc:
            messagebox.showerror("Ошибка удаления", str(exc))
            return
        self.refresh_all(status_note=f"Заказ №{oid} удалён")

    def _export_order_html(self) -> None:
        oid = self._get_selected_order_id()
        if not oid:
            messagebox.showwarning("Выбор заказа", "Выберите заказ для формирования печатного бланка.")
            return
        details = self.db.get_order_full_details(oid)
        if not details:
            return
        filepath = filedialog.asksaveasfilename(
            title="Сохранить лист конфигурации заказа",
            initialfile=f"EventPlanner_Order_{details['order_id']}.html",
            defaultextension=".html",
            filetypes=[("HTML-документ (для печати)", "*.html")],
        )
        if not filepath:
            return
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(generate_order_sheet_html(details))
        if messagebox.askyesno("Бланк сформирован", f"Документ сохранён:\n{filepath}\n\nОткрыть его в браузере?"):
            webbrowser.open(f"file://{os.path.abspath(filepath)}")

    def _after_order_saved(self, order_id: int) -> None:
        self.refresh_all(select_order_id=order_id, status_note=f"Заказ №{order_id} сохранён")
        self.notebook.select(0)

    def _on_ref_changed(self) -> None:
        self.tab_wizard.refresh_references()
        self.tab_reports.execute_current_report()
        self.tab_charts.render_chart()

    def refresh_all(self, select_order_id: Optional[int] = None, status_note: str = "") -> None:
        self.refresh_orders_list(select_id=select_order_id, status_note=status_note)
        self.tab_halls.refresh()
        self.tab_hosts.refresh()
        self.tab_appetizers.refresh()
        self.tab_clients.refresh()
        self.tab_wizard.refresh_references()
        self.tab_reports.execute_current_report()
        self.tab_charts.render_chart()

    def _reset_demo_db(self) -> None:
        if not messagebox.askyesno("Сброс БД", "Пересоздать базу данных и вернуть исходные тестовые данные?"):
            return
        self.db.reset_demo_data()
        self.refresh_all(status_note="Демонстрационная БД восстановлена")
        messagebox.showinfo("Готово", "База данных пересоздана с исходными тестовыми записями.")

    def _show_about(self) -> None:
        messagebox.showinfo(
            "О программе — EventPlanner",
            "Информационная система «EventPlanner — Заказ праздничного вечера»\n"
            "Курсовой проект по дисциплине «Базы данных» (Тема 6)\n\n"
            "Реализовано:\n"
            "• 11 нормализованных таблиц (НФБК / BCNF), индексы, VIEW и 9 SQL-триггеров;\n"
            "• Контроль вместимости зала, ограничений схем рассадки, недоступности прошлых дат;\n"
            "• Запрет пересечения бронирований залов и одновременной занятости ведущего;\n"
            "• Полная конфигурация заказа (зал, рассадка, закуски, ведущий, музыка и стоп-лист);\n"
            "• 8 SQL-отчётов (все 5 типов запросов) с экспортом в CSV и печатным HTML-бланком;\n"
            "• 4 аналитические диаграммы на базе matplotlib с сохранением в PNG.",
        )


if __name__ == "__main__":
    app = EventPlannerApp()
    app.mainloop()

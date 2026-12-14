"""
Модуль конструктора заказа праздничного вечера (входной документ №1).
Реализует основной бизнес-процесс EventPlanner:
Дата/время и гости -> подбор свободного зала -> выбор схемы рассадки ->
набор стартовых закусок -> подбор свободного ведущего -> музыкальные предпочтения ->
проверка итоговой конфигурации и подтверждение заказа.
"""

import sqlite3
import tkinter as tk
from datetime import date, timedelta
from tkinter import messagebox, ttk
from typing import Any, Callable, Dict, List, Optional, Tuple

from database import EventPlannerDB


class OrderWizardFrame(ttk.Frame):
    """Вкладка интерактивного конструктора заказа праздничного вечера."""

    def __init__(
        self,
        parent: tk.Widget,
        db: EventPlannerDB,
        on_order_saved: Callable[[int], None],
    ):
        super().__init__(parent)
        self.db = db
        self.on_order_saved = on_order_saved

        self.editing_order_id: Optional[int] = None
        self.clients_map: Dict[str, int] = {}
        self.available_halls: List[Dict[str, Any]] = []
        self.matching_layouts: List[Dict[str, Any]] = []
        self.available_hosts: List[Dict[str, Any]] = []
        self.cart: Dict[int, Dict[str, Any]] = {}  # appetizer_id -> {name, price, qty}
        self.genre_vars: Dict[int, tk.BooleanVar] = {}

        self._build_ui()
        self.refresh_references()
        self.reset_form()

    # ------------------------------------------------------------------
    # Построение интерфейса с вертикальной прокруткой
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        header = ttk.Frame(self, padding=(12, 8))
        header.pack(fill="x")

        self.lbl_mode = ttk.Label(
            header,
            text="Новый заказ праздничного вечера",
            font=("Segoe UI", 13, "bold"),
            foreground="#1e3a5f",
        )
        self.lbl_mode.pack(side="left")

        ttk.Button(header, text="Очистить / Новый заказ", command=self.reset_form).pack(side="right")

        # Контейнер с прокруткой
        outer = ttk.Frame(self)
        outer.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(outer, highlightthickness=0, background="#f8fafc")
        vbar = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = ttk.Frame(self.canvas, padding=(12, 6))

        self.scroll_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_window, width=e.width),
        )
        self.canvas.configure(yscrollcommand=vbar.set)
        vbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        # Прокрутка колесом мыши
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._on_mousewheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

        # --- ШАГ 1: Основные параметры (Дата, время, гости, клиент) ---
        sec1 = ttk.LabelFrame(self.scroll_frame, text=" Шаг 1. Заказчик, дата, время и количество гостей ", padding=10)
        sec1.pack(fill="x", pady=6)
        sec1.columnconfigure(1, weight=1)
        sec1.columnconfigure(3, weight=1)

        ttk.Label(sec1, text="Название мероприятия *:").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        self.var_title = tk.StringVar()
        ttk.Entry(sec1, textvariable=self.var_title, width=38).grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(sec1, text="Заказчик *:").grid(row=0, column=2, sticky="w", padx=8, pady=4)
        self.var_client = tk.StringVar()
        self.cmb_client = ttk.Combobox(sec1, textvariable=self.var_client, state="readonly", width=34)
        self.cmb_client.grid(row=0, column=3, sticky="ew", padx=4, pady=4)

        ttk.Label(sec1, text="Дата (ГГГГ-ММ-ДД) *:").grid(row=1, column=0, sticky="w", padx=4, pady=4)
        self.var_date = tk.StringVar()
        ttk.Entry(sec1, textvariable=self.var_date, width=18).grid(row=1, column=1, sticky="w", padx=4, pady=4)

        time_box = ttk.Frame(sec1)
        time_box.grid(row=1, column=2, columnspan=2, sticky="w", padx=8, pady=4)
        ttk.Label(time_box, text="Начало:").pack(side="left")
        self.var_start = tk.StringVar(value="18:00")
        ttk.Entry(time_box, textvariable=self.var_start, width=7).pack(side="left", padx=(4, 10))
        ttk.Label(time_box, text="Окончание:").pack(side="left")
        self.var_end = tk.StringVar(value="23:00")
        ttk.Entry(time_box, textvariable=self.var_end, width=7).pack(side="left", padx=(4, 14))
        ttk.Label(time_box, text="Гостей *:").pack(side="left")
        self.var_guests = tk.StringVar(value="40")
        ttk.Spinbox(time_box, from_=1, to=500, textvariable=self.var_guests, width=6).pack(side="left", padx=(4, 14))
        ttk.Label(time_box, text="Статус:").pack(side="left")
        self.var_status = tk.StringVar(value="Подтверждён")
        self.cmb_status = ttk.Combobox(
            time_box, textvariable=self.var_status, values=["Подтверждён", "Завершён", "Отменён"],
            state="readonly", width=13,
        )
        self.cmb_status.pack(side="left", padx=4)

        btn_check = ttk.Button(
            sec1,
            text="Подобрать свободные залы и ведущих на выбранное время",
            command=self.refresh_availability,
        )
        btn_check.grid(row=2, column=0, columnspan=4, sticky="w", padx=4, pady=(6, 2))

        # --- ШАГ 2: Зал, схема рассадки и ведущий ---
        sec2 = ttk.LabelFrame(self.scroll_frame, text=" Шаг 2. Выбор доступного зала, схемы рассадки и свободного ведущего ", padding=10)
        sec2.pack(fill="x", pady=6)
        sec2.columnconfigure(1, weight=1)
        sec2.columnconfigure(3, weight=1)

        ttk.Label(sec2, text="Свободный зал *:").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        self.var_hall = tk.StringVar()
        self.cmb_hall = ttk.Combobox(sec2, textvariable=self.var_hall, state="readonly", width=40)
        self.cmb_hall.grid(row=0, column=1, sticky="ew", padx=4, pady=4)
        self.cmb_hall.bind("<<ComboboxSelected>>", self._on_hall_selected)

        ttk.Label(sec2, text="Схема рассадки *:").grid(row=0, column=2, sticky="w", padx=8, pady=4)
        self.var_layout = tk.StringVar()
        self.cmb_layout = ttk.Combobox(sec2, textvariable=self.var_layout, state="readonly", width=40)
        self.cmb_layout.grid(row=0, column=3, sticky="ew", padx=4, pady=4)
        self.cmb_layout.bind("<<ComboboxSelected>>", lambda e: self._update_summary_text())

        ttk.Label(sec2, text="Свободный ведущий *:").grid(row=1, column=0, sticky="w", padx=4, pady=4)
        self.var_host = tk.StringVar()
        self.cmb_host = ttk.Combobox(sec2, textvariable=self.var_host, state="readonly", width=40)
        self.cmb_host.grid(row=1, column=1, sticky="ew", padx=4, pady=4)
        self.cmb_host.bind("<<ComboboxSelected>>", lambda e: self._update_summary_text())

        self.lbl_avail_info = ttk.Label(sec2, text="", foreground="#0369a1")
        self.lbl_avail_info.grid(row=1, column=2, columnspan=2, sticky="w", padx=8, pady=4)

        # --- ШАГ 3: Стартовые закуски ---
        sec3 = ttk.LabelFrame(self.scroll_frame, text=" Шаг 3. Набор стартовых закусок из доступного меню ", padding=10)
        sec3.pack(fill="x", pady=6)

        add_bar = ttk.Frame(sec3)
        add_bar.pack(fill="x", pady=(0, 6))
        ttk.Label(add_bar, text="Закуска:").pack(side="left", padx=(0, 4))
        self.var_appetizer = tk.StringVar()
        self.cmb_appetizer = ttk.Combobox(add_bar, textvariable=self.var_appetizer, state="readonly", width=46)
        self.cmb_appetizer.pack(side="left", padx=4)
        ttk.Label(add_bar, text="Порций:").pack(side="left", padx=(8, 4))
        self.var_app_qty = tk.StringVar(value="20")
        ttk.Spinbox(add_bar, from_=1, to=500, textvariable=self.var_app_qty, width=6).pack(side="left", padx=4)
        ttk.Button(add_bar, text="Добавить в набор", command=self._add_appetizer_to_cart).pack(side="left", padx=6)
        ttk.Button(add_bar, text="Удалить выбранную", command=self._remove_appetizer_from_cart).pack(side="left", padx=4)

        cols = ("name", "price", "qty", "subtotal")
        self.tree_cart = ttk.Treeview(sec3, columns=cols, show="headings", height=5)
        self.tree_cart.heading("name", text="Наименование закуски")
        self.tree_cart.heading("price", text="Цена, ₽")
        self.tree_cart.heading("qty", text="Порций")
        self.tree_cart.heading("subtotal", text="Сумма, ₽")
        self.tree_cart.column("name", width=360)
        self.tree_cart.column("price", width=100, anchor="e")
        self.tree_cart.column("qty", width=80, anchor="e")
        self.tree_cart.column("subtotal", width=120, anchor="e")
        self.tree_cart.pack(fill="x")

        # --- ШАГ 4: Музыкальные предпочтения ---
        sec4 = ttk.LabelFrame(self.scroll_frame, text=" Шаг 4. Музыкальные предпочтения и стоп-лист ", padding=10)
        sec4.pack(fill="x", pady=6)
        sec4.columnconfigure(1, weight=1)

        ttk.Label(sec4, text="Предпочитаемые жанры:").grid(row=0, column=0, sticky="nw", padx=4, pady=4)
        self.genres_container = ttk.Frame(sec4)
        self.genres_container.grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(sec4, text="Желаемые исполнители:").grid(row=1, column=0, sticky="w", padx=4, pady=4)
        self.var_artists = tk.StringVar()
        ttk.Entry(sec4, textvariable=self.var_artists).grid(row=1, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(sec4, text="Нежелательная музыка (стоп-лист):").grid(row=2, column=0, sticky="w", padx=4, pady=4)
        self.var_unwanted = tk.StringVar()
        ttk.Entry(sec4, textvariable=self.var_unwanted).grid(row=2, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(sec4, text="Пожелания диджею / заметки:").grid(row=3, column=0, sticky="w", padx=4, pady=4)
        self.var_dj_notes = tk.StringVar()
        ttk.Entry(sec4, textvariable=self.var_dj_notes).grid(row=3, column=1, sticky="ew", padx=4, pady=4)

        ttk.Label(sec4, text="Общие примечания к заказу:").grid(row=4, column=0, sticky="w", padx=4, pady=4)
        self.var_notes = tk.StringVar()
        ttk.Entry(sec4, textvariable=self.var_notes).grid(row=4, column=1, sticky="ew", padx=4, pady=4)

        # --- ШАГ 5: Итоговая конфигурация и подтверждение ---
        sec5 = ttk.LabelFrame(self.scroll_frame, text=" Шаг 5. Итоговая конфигурация и расчёт стоимости ", padding=10)
        sec5.pack(fill="x", pady=(6, 14))

        self.txt_summary = tk.Text(sec5, height=6, wrap="word", font=("Segoe UI", 9), bg="#f1f5f9", relief="flat", padx=8, pady=6)
        self.txt_summary.pack(fill="x", pady=(0, 8))
        self.txt_summary.configure(state="disabled")

        act = ttk.Frame(sec5)
        act.pack(fill="x")
        self.btn_save = ttk.Button(act, text="Подтвердить и сохранить заказ", command=self._save_order)
        self.btn_save.pack(side="right", padx=4)
        ttk.Button(act, text="Обновить расчёт", command=self._update_summary_text).pack(side="right", padx=4)

    def _on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ------------------------------------------------------------------
    # Обновление справочников и подбор доступности
    # ------------------------------------------------------------------
    def refresh_references(self) -> None:
        """Обновляет выпадающие списки клиентов, закусок и чекбоксы жанров."""
        # Клиенты
        clients = self.db.get_clients()
        self.clients_map = {}
        c_labels = []
        for c in clients:
            org = f" ({c['organization']})" if c["organization"] else ""
            label = f"#{c['client_id']} {c['full_name']}{org}"
            self.clients_map[label] = c["client_id"]
            c_labels.append(label)
        self.cmb_client["values"] = c_labels
        if c_labels and self.var_client.get() not in self.clients_map:
            self.var_client.set(c_labels[0])

        # Доступные закуски
        self.available_appetizers = self.db.get_appetizers(available_only=True)
        self.app_map: Dict[str, Dict[str, Any]] = {}
        app_labels = []
        for a in self.available_appetizers:
            lbl = f"{a['name']} [{a['category']}] — {a['price']:.0f} ₽ ({a['weight_grams']} г)"
            self.app_map[lbl] = a
            app_labels.append(lbl)
        self.cmb_appetizer["values"] = app_labels
        if app_labels:
            self.var_appetizer.set(app_labels[0])

        # Жанры (чекбоксы)
        prev_checked = {gid for gid, v in self.genre_vars.items() if v.get()}
        for widget in self.genres_container.winfo_children():
            widget.destroy()
        self.genre_vars.clear()
        genres = self.db.get_music_genres()
        for idx, g in enumerate(genres):
            var = tk.BooleanVar(value=(g["genre_id"] in prev_checked))
            self.genre_vars[g["genre_id"]] = var
            cb = ttk.Checkbutton(
                self.genres_container,
                text=g["name"],
                variable=var,
                command=self._update_summary_text,
            )
            cb.grid(row=idx // 4, column=idx % 4, sticky="w", padx=6, pady=2)

    def reset_form(self) -> None:
        """Сбрасывает форму для создания нового заказа."""
        self.editing_order_id = None
        self.lbl_mode.config(text="Новый заказ праздничного вечера")
        self.btn_save.config(text="Подтвердить и сохранить заказ")

        default_date = (date.today() + timedelta(days=14)).strftime("%Y-%m-%d")
        self.var_title.set("")
        self.var_date.set(default_date)
        self.var_start.set("18:00")
        self.var_end.set("23:00")
        self.var_guests.set("40")
        self.var_status.set("Подтверждён")

        self.cart.clear()
        self._refresh_cart_tree()
        for v in self.genre_vars.values():
            v.set(False)
        self.var_artists.set("")
        self.var_unwanted.set("")
        self.var_dj_notes.set("")
        self.var_notes.set("")

        self.refresh_availability()

    def load_order_for_edit(self, order_id: int) -> None:
        """Загружает существующий заказ в форму для редактирования."""
        details = self.db.get_order_full_details(order_id)
        if not details:
            return
        self.refresh_references()
        self.editing_order_id = order_id
        self.lbl_mode.config(text=f"Редактирование заказа №{order_id}: {details['event_title']}")
        self.btn_save.config(text=f"Сохранить изменения заказа №{order_id}")

        self.var_title.set(details["event_title"])
        for label, cid in self.clients_map.items():
            if cid == details["client_id"]:
                self.var_client.set(label)
                break

        self.var_date.set(details["event_date"])
        self.var_start.set(details["start_time"])
        self.var_end.set(details["end_time"])
        self.var_guests.set(str(details["guests_count"]))
        self.var_status.set(details["status"])
        self.var_notes.set(details.get("notes", ""))

        # Подгрузить доступность с исключением текущего заказа
        self.refresh_availability(
            preselect_hall_id=details["hall_id"],
            preselect_layout_id=details["hall_layout_id"],
            preselect_host_id=details["host_id"],
        )

        # Закуски
        self.cart.clear()
        for item in details.get("appetizers", []):
            self.cart[item["appetizer_id"]] = {
                "name": item["name"],
                "price": float(item["unit_price"]),
                "qty": int(item["quantity"]),
            }
        self._refresh_cart_tree()

        # Музыка
        selected_gids = {g["genre_id"] for g in details.get("genres", [])}
        for gid, var in self.genre_vars.items():
            var.set(gid in selected_gids)
        music = details.get("music", {})
        self.var_artists.set(music.get("preferred_artists") or "")
        self.var_unwanted.set(music.get("unwanted_music") or "")
        self.var_dj_notes.set(music.get("dj_notes") or "")

        self._update_summary_text()

    def refresh_availability(
        self,
        preselect_hall_id: Optional[int] = None,
        preselect_layout_id: Optional[int] = None,
        preselect_host_id: Optional[int] = None,
    ) -> None:
        """Обновляет списки свободных залов и ведущих под заданные дату, время и число гостей."""
        ev_date = self.var_date.get().strip()
        st = self.var_start.get().strip()
        et = self.var_end.get().strip()
        try:
            guests = int(self.var_guests.get().strip())
            if guests <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Проверка параметров", "Количество гостей должно быть положительным целым числом.")
            return

        if et <= st:
            messagebox.showwarning("Проверка времени", "Время окончания должно быть позже времени начала.")
            return

        self.available_halls = self.db.get_available_halls(
            ev_date, st, et, guests, exclude_order_id=self.editing_order_id
        )
        self.hall_map: Dict[str, Dict[str, Any]] = {}
        h_labels = []
        selected_hall_label = ""
        for h in self.available_halls:
            lbl = f"{h['name']} (до {h['max_capacity']} чел., {h['base_price']:,.0f} ₽)"
            self.hall_map[lbl] = h
            h_labels.append(lbl)
            if preselect_hall_id and h["hall_id"] == preselect_hall_id:
                selected_hall_label = lbl

        self.cmb_hall["values"] = h_labels
        if selected_hall_label:
            self.var_hall.set(selected_hall_label)
        elif h_labels:
            self.var_hall.set(h_labels[0])
        else:
            self.var_hall.set("")
            self.cmb_layout["values"] = []
            self.var_layout.set("")

        self._on_hall_selected(preselect_layout_id=preselect_layout_id)

        # Ведущие
        self.available_hosts = self.db.get_available_hosts(
            ev_date, st, et, exclude_order_id=self.editing_order_id
        )
        self.host_map: Dict[str, Dict[str, Any]] = {}
        ho_labels = []
        selected_host_label = ""
        for ho in self.available_hosts:
            lbl = f"{ho['full_name']} (стаж {ho['experience_years']} л., {ho['fee']:,.0f} ₽)"
            self.host_map[lbl] = ho
            ho_labels.append(lbl)
            if preselect_host_id and ho["host_id"] == preselect_host_id:
                selected_host_label = lbl

        self.cmb_host["values"] = ho_labels
        if selected_host_label:
            self.var_host.set(selected_host_label)
        elif ho_labels:
            self.var_host.set(ho_labels[0])
        else:
            self.var_host.set("")

        self.lbl_avail_info.config(
            text=f"На {ev_date} ({st}–{et}) доступно залов: {len(h_labels)}, свободных ведущих: {len(ho_labels)}"
        )
        self._update_summary_text()

    def _on_hall_selected(self, event: Any = None, preselect_layout_id: Optional[int] = None) -> None:
        hall = self.hall_map.get(self.var_hall.get())
        if not hall:
            self.matching_layouts = []
            self.layout_map: Dict[str, Dict[str, Any]] = {}
            self.cmb_layout["values"] = []
            self.var_layout.set("")
            self._update_summary_text()
            return

        try:
            guests = int(self.var_guests.get().strip())
        except ValueError:
            guests = 1

        self.matching_layouts = self.db.get_matching_layouts(hall["hall_id"], guests)
        self.layout_map = {}
        l_labels = []
        selected_lbl = ""
        for lt in self.matching_layouts:
            lbl = f"{lt['layout_name']} ({lt['min_guests']}–{lt['max_guests']} чел., столов: {lt['tables_count']})"
            self.layout_map[lbl] = lt
            l_labels.append(lbl)
            if preselect_layout_id and lt["hall_layout_id"] == preselect_layout_id:
                selected_lbl = lbl

        self.cmb_layout["values"] = l_labels
        if selected_lbl:
            self.var_layout.set(selected_lbl)
        elif l_labels:
            self.var_layout.set(l_labels[0])
        else:
            self.var_layout.set("")
        self._update_summary_text()

    # ------------------------------------------------------------------
    # Корзина закусок
    # ------------------------------------------------------------------
    def _add_appetizer_to_cart(self) -> None:
        app = self.app_map.get(self.var_appetizer.get())
        if not app:
            return
        try:
            qty = int(self.var_app_qty.get().strip())
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Закуски", "Укажите положительное количество порций.")
            return

        aid = app["appetizer_id"]
        if aid in self.cart:
            self.cart[aid]["qty"] += qty
        else:
            self.cart[aid] = {"name": app["name"], "price": float(app["price"]), "qty": qty}
        self._refresh_cart_tree()
        self._update_summary_text()

    def _remove_appetizer_from_cart(self) -> None:
        sel = self.tree_cart.selection()
        if not sel:
            return
        aid = int(sel[0])
        self.cart.pop(aid, None)
        self._refresh_cart_tree()
        self._update_summary_text()

    def _refresh_cart_tree(self) -> None:
        for row in self.tree_cart.get_children():
            self.tree_cart.delete(row)
        for aid, item in self.cart.items():
            sub = item["price"] * item["qty"]
            self.tree_cart.insert(
                "", "end", iid=str(aid),
                values=(item["name"], f"{item['price']:,.2f}", item["qty"], f"{sub:,.2f}"),
            )

    # ------------------------------------------------------------------
    # Предварительная сводка и сохранение
    # ------------------------------------------------------------------
    def _update_summary_text(self) -> None:
        hall = getattr(self, "hall_map", {}).get(self.var_hall.get())
        layout = getattr(self, "layout_map", {}).get(self.var_layout.get())
        host = getattr(self, "host_map", {}).get(self.var_host.get())

        hall_cost = float(hall["base_price"]) if hall else 0.0
        host_cost = float(host["fee"]) if host else 0.0
        app_cost = sum(v["price"] * v["qty"] for v in self.cart.values())
        total = hall_cost + host_cost + app_cost

        try:
            guests = max(int(self.var_guests.get().strip()), 1)
        except ValueError:
            guests = 1

        chosen_genres = [
            g["name"] for g in self.db.get_music_genres()
            if self.genre_vars.get(g["genre_id"]) and self.genre_vars[g["genre_id"]].get()
        ]

        text = (
            f"Мероприятие: {self.var_title.get().strip() or '—'} | Дата: {self.var_date.get()} ({self.var_start.get()}–{self.var_end.get()}) | Гостей: {guests}\n"
            f"Зал: {hall['name'] if hall else 'Не выбран'} ({hall_cost:,.0f} ₽) | "
            f"Рассадка: {layout['layout_name'] if layout else 'Не выбрана'}\n"
            f"Ведущий: {host['full_name'] if host else 'Не выбран'} ({host_cost:,.0f} ₽)\n"
            f"Стартовые закуски: позиций {len(self.cart)}, на сумму {app_cost:,.0f} ₽\n"
            f"Музыка: {', '.join(chosen_genres) if chosen_genres else 'жанры не выбраны'} | Стоп-лист: {self.var_unwanted.get().strip() or 'нет'}\n"
            f"ИТОГО К ОПЛАТЕ: {total:,.2f} ₽  (≈ {total / guests:,.2f} ₽ на 1 гостя)"
        )

        self.txt_summary.configure(state="normal")
        self.txt_summary.delete("1.0", "end")
        self.txt_summary.insert("1.0", text)
        self.txt_summary.configure(state="disabled")

    def _save_order(self) -> None:
        title = self.var_title.get().strip()
        if len(title) < 2:
            messagebox.showwarning("Недостаточно данных", "Введите название мероприятия (минимум 2 символа).")
            return

        client_id = self.clients_map.get(self.var_client.get())
        hall = getattr(self, "hall_map", {}).get(self.var_hall.get())
        layout = getattr(self, "layout_map", {}).get(self.var_layout.get())
        host = getattr(self, "host_map", {}).get(self.var_host.get())

        if not client_id:
            messagebox.showwarning("Недостаточно данных", "Выберите заказчика.")
            return
        if not hall or not layout:
            messagebox.showwarning("Недостаточно данных", "Выберите доступный банкетный зал и схему рассадки.")
            return
        if not host:
            messagebox.showwarning("Недостаточно данных", "Выберите свободного ведущего.")
            return

        try:
            guests = int(self.var_guests.get().strip())
        except ValueError:
            messagebox.showwarning("Ошибка ввода", "Укажите корректное число гостей.")
            return

        appetizers_payload: List[Tuple[int, int, float]] = [
            (aid, item["qty"], item["price"]) for aid, item in self.cart.items()
        ]
        genre_ids = [gid for gid, var in self.genre_vars.items() if var.get()]

        try:
            saved_id = self.db.save_order(
                client_id=client_id,
                hall_id=hall["hall_id"],
                hall_layout_id=layout["hall_layout_id"],
                host_id=host["host_id"],
                event_title=title,
                event_date=self.var_date.get().strip(),
                start_time=self.var_start.get().strip(),
                end_time=self.var_end.get().strip(),
                guests_count=guests,
                status=self.var_status.get(),
                notes=self.var_notes.get(),
                appetizers=appetizers_payload,
                genre_ids=genre_ids,
                preferred_artists=self.var_artists.get(),
                unwanted_music=self.var_unwanted.get(),
                dj_notes=self.var_dj_notes.get(),
                order_id=self.editing_order_id,
            )
        except (ValueError, sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            messagebox.showerror("Нарушение бизнес-правил БД", str(exc))
            return

        action = "обновлён" if self.editing_order_id else "успешно оформлен"
        messagebox.showinfo("Заказ сохранён", f"Заказ №{saved_id} («{title}») {action}!")
        self.reset_form()
        self.on_order_saved(saved_id)

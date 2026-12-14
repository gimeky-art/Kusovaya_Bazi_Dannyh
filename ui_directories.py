"""
Модуль управления справочниками ИС «EventPlanner» (CRUD-интерфейсы):
- Банкетные залы и схемы рассадки;
- Ведущие;
- Меню стартовых закусок;
- Заказчики (клиенты) и музыкальные жанры.
"""

import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Dict, Optional

from database import EventPlannerDB


APPETIZER_CATEGORIES = [
    "Холодные закуски",
    "Канапе и брускетты",
    "Салаты",
    "Горячие закуски",
    "Нарезки и плато",
]


def _get_tree_selected_id(tree: ttk.Treeview, cached: Optional[int]) -> Optional[int]:
    sel = tree.selection()
    if sel:
        try:
            return int(sel[0])
        except ValueError:
            pass
    return cached


class HallsDirectoryFrame(ttk.Frame):
    """Вкладка управления банкетными залами и вариантами рассадки столов."""

    def __init__(self, parent: tk.Widget, db: EventPlannerDB, on_data_changed: Callable[[], None]):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_data_changed = on_data_changed
        self.selected_hall_id: Optional[int] = None
        self.selected_hl_id: Optional[int] = None
        self.layout_name_to_id: Dict[str, int] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        paned = ttk.Panedwindow(self, orient="vertical")
        paned.pack(fill="both", expand=True)

        # --- Верхняя часть: Залы ---
        top = ttk.LabelFrame(paned, text=" Банкетные залы ", padding=8)
        paned.add(top, weight=1)

        form = ttk.Frame(top, padding=(0, 6, 0, 0))
        form.pack(side="bottom", fill="x")

        tbl_h = ttk.Frame(top)
        tbl_h.pack(side="top", fill="both", expand=True)
        cols = ("id", "name", "address", "cap", "price", "active")
        self.tree_halls = ttk.Treeview(tbl_h, columns=cols, show="headings", height=6, selectmode="browse")
        for cid, txt, w, anc in [
            ("id", "ID", 40, "center"),
            ("name", "Название зала", 180, "w"),
            ("address", "Адрес", 220, "w"),
            ("cap", "Вместимость", 95, "e"),
            ("price", "Аренда, ₽", 100, "e"),
            ("active", "Активен", 70, "center"),
        ]:
            self.tree_halls.heading(cid, text=txt)
            self.tree_halls.column(cid, width=w, anchor=anc)
        vsb_h = ttk.Scrollbar(tbl_h, orient="vertical", command=self.tree_halls.yview)
        self.tree_halls.configure(yscrollcommand=vsb_h.set)
        vsb_h.pack(side="right", fill="y")
        self.tree_halls.pack(side="left", fill="both", expand=True)
        self.tree_halls.bind("<<TreeviewSelect>>", self._on_hall_select)

        self.v_h_name = tk.StringVar()
        self.v_h_addr = tk.StringVar()
        self.v_h_cap = tk.StringVar(value="50")
        self.v_h_price = tk.StringVar(value="25000")
        self.v_h_desc = tk.StringVar()
        self.v_h_active = tk.BooleanVar(value=True)

        ttk.Label(form, text="Название:").grid(row=0, column=0, sticky="w", padx=3, pady=2)
        ttk.Entry(form, textvariable=self.v_h_name, width=22).grid(row=0, column=1, padx=3, pady=2)
        ttk.Label(form, text="Адрес:").grid(row=0, column=2, sticky="w", padx=3, pady=2)
        ttk.Entry(form, textvariable=self.v_h_addr, width=26).grid(row=0, column=3, padx=3, pady=2)
        ttk.Label(form, text="Вместимость:").grid(row=0, column=4, sticky="w", padx=3, pady=2)
        ttk.Entry(form, textvariable=self.v_h_cap, width=8).grid(row=0, column=5, padx=3, pady=2)
        ttk.Label(form, text="Аренда ₽:").grid(row=0, column=6, sticky="w", padx=3, pady=2)
        ttk.Entry(form, textvariable=self.v_h_price, width=10).grid(row=0, column=7, padx=3, pady=2)

        ttk.Label(form, text="Описание:").grid(row=1, column=0, sticky="w", padx=3, pady=2)
        ttk.Entry(form, textvariable=self.v_h_desc, width=54).grid(row=1, column=1, columnspan=3, sticky="ew", padx=3, pady=2)
        ttk.Checkbutton(form, text="Активен", variable=self.v_h_active).grid(row=1, column=4, sticky="w", padx=3)

        btns = ttk.Frame(form)
        btns.grid(row=1, column=5, columnspan=3, sticky="e")
        ttk.Button(btns, text="Добавить зал", command=self._add_hall).pack(side="left", padx=2)
        ttk.Button(btns, text="Обновить", command=self._update_hall).pack(side="left", padx=2)
        ttk.Button(btns, text="Удалить", command=self._delete_hall).pack(side="left", padx=2)

        # --- Нижняя часть: Схемы рассадки для выбранного зала ---
        bot = ttk.LabelFrame(paned, text=" Доступные схемы рассадки выбранного зала (ограничения по гостям и столам) ", padding=8)
        paned.add(bot, weight=1)

        lform = ttk.Frame(bot, padding=(0, 6, 0, 0))
        lform.pack(side="bottom", fill="x")

        tbl_l = ttk.Frame(bot)
        tbl_l.pack(side="top", fill="both", expand=True)
        lcols = ("id", "hall", "layout", "min_g", "max_g", "tables")
        self.tree_layouts = ttk.Treeview(tbl_l, columns=lcols, show="headings", height=6, selectmode="browse")
        for cid, txt, w, anc in [
            ("id", "ID", 40, "center"),
            ("hall", "Зал", 170, "w"),
            ("layout", "Схема рассадки", 220, "w"),
            ("min_g", "Мин. гостей", 95, "e"),
            ("max_g", "Макс. гостей", 95, "e"),
            ("tables", "Кол-во столов", 95, "e"),
        ]:
            self.tree_layouts.heading(cid, text=txt)
            self.tree_layouts.column(cid, width=w, anchor=anc)
        vsb_l = ttk.Scrollbar(tbl_l, orient="vertical", command=self.tree_layouts.yview)
        self.tree_layouts.configure(yscrollcommand=vsb_l.set)
        vsb_l.pack(side="right", fill="y")
        self.tree_layouts.pack(side="left", fill="both", expand=True)
        self.tree_layouts.bind("<<TreeviewSelect>>", self._on_hl_select)

        self.v_l_name = tk.StringVar()
        self.v_l_min = tk.StringVar(value="15")
        self.v_l_max = tk.StringVar(value="50")
        self.v_l_tables = tk.StringVar(value="6")

        ttk.Label(lform, text="Схема:").pack(side="left", padx=3)
        self.cmb_layout_type = ttk.Combobox(lform, textvariable=self.v_l_name, state="readonly", width=28)
        self.cmb_layout_type.pack(side="left", padx=3)
        ttk.Label(lform, text="Мин. гостей:").pack(side="left", padx=3)
        ttk.Entry(lform, textvariable=self.v_l_min, width=6).pack(side="left", padx=2)
        ttk.Label(lform, text="Макс. гостей:").pack(side="left", padx=3)
        ttk.Entry(lform, textvariable=self.v_l_max, width=6).pack(side="left", padx=2)
        ttk.Label(lform, text="Столов:").pack(side="left", padx=3)
        ttk.Entry(lform, textvariable=self.v_l_tables, width=6).pack(side="left", padx=2)

        ttk.Button(lform, text="Привязать схему", command=self._add_hl).pack(side="left", padx=4)
        ttk.Button(lform, text="Изменить лимиты", command=self._update_hl).pack(side="left", padx=2)
        ttk.Button(lform, text="Удалить", command=self._delete_hl).pack(side="left", padx=2)

    def refresh(self) -> None:
        prev_hid = self.selected_hall_id
        for row in self.tree_halls.get_children():
            self.tree_halls.delete(row)
        self.halls_cache = {h["hall_id"]: h for h in self.db.get_halls()}
        for h in self.halls_cache.values():
            self.tree_halls.insert(
                "", "end", iid=str(h["hall_id"]),
                values=(h["hall_id"], h["name"], h["address"], h["max_capacity"], f"{h['base_price']:,.0f}", "Да" if h["is_active"] else "Нет"),
            )
        if prev_hid and self.tree_halls.exists(str(prev_hid)):
            self.tree_halls.selection_set(str(prev_hid))
            self.selected_hall_id = prev_hid

        layouts = self.db.get_seating_layouts()
        self.layout_name_to_id = {lt["name"]: lt["layout_id"] for lt in layouts}
        self.cmb_layout_type["values"] = list(self.layout_name_to_id.keys())
        if layouts and not self.v_l_name.get():
            self.v_l_name.set(layouts[0]["name"])
        self._refresh_hall_layouts()

    def _refresh_hall_layouts(self) -> None:
        prev_hlid = self.selected_hl_id
        for row in self.tree_layouts.get_children():
            self.tree_layouts.delete(row)
        rows = self.db.get_hall_layouts(self.selected_hall_id)
        self.hl_cache = {r["hall_layout_id"]: r for r in rows}
        for r in rows:
            self.tree_layouts.insert(
                "", "end", iid=str(r["hall_layout_id"]),
                values=(r["hall_layout_id"], r["hall_name"], r["layout_name"], r["min_guests"], r["max_guests"], r["tables_count"]),
            )
        if prev_hlid and self.tree_layouts.exists(str(prev_hlid)):
            self.tree_layouts.selection_set(str(prev_hlid))
            self.selected_hl_id = prev_hlid

    def _on_hall_select(self, _event=None) -> None:
        sel = self.tree_halls.selection()
        if not sel:
            return
        hid = int(sel[0])
        self.selected_hall_id = hid
        h = self.halls_cache[hid]
        self.v_h_name.set(h["name"])
        self.v_h_addr.set(h["address"])
        self.v_h_cap.set(str(h["max_capacity"]))
        self.v_h_price.set(str(int(h["base_price"])))
        self.v_h_desc.set(h["description"] or "")
        self.v_h_active.set(bool(h["is_active"]))
        self._refresh_hall_layouts()

    def _on_hl_select(self, _event=None) -> None:
        sel = self.tree_layouts.selection()
        if not sel:
            return
        hlid = int(sel[0])
        self.selected_hl_id = hlid
        r = self.hl_cache[hlid]
        self.v_l_name.set(r["layout_name"])
        self.v_l_min.set(str(r["min_guests"]))
        self.v_l_max.set(str(r["max_guests"]))
        self.v_l_tables.set(str(r["tables_count"]))

    def _add_hall(self) -> None:
        try:
            new_id = self.db.add_hall(
                self.v_h_name.get(), self.v_h_addr.get(),
                int(self.v_h_cap.get()), float(self.v_h_price.get()),
                self.v_h_desc.get(), int(self.v_h_active.get()),
            )
            self.selected_hall_id = new_id
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка добавления зала", str(exc))
            return
        self.refresh()
        self.on_data_changed()

    def _update_hall(self) -> None:
        hid = _get_tree_selected_id(self.tree_halls, self.selected_hall_id)
        if not hid:
            messagebox.showwarning("Выбор зала", "Выберите зал в верхней таблице.")
            return
        try:
            self.db.update_hall(
                hid, self.v_h_name.get(), self.v_h_addr.get(),
                int(self.v_h_cap.get()), float(self.v_h_price.get()),
                self.v_h_desc.get(), int(self.v_h_active.get()),
            )
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка обновления зала", str(exc))
            return
        self.selected_hall_id = hid
        self.refresh()
        self.on_data_changed()

    def _delete_hall(self) -> None:
        hid = _get_tree_selected_id(self.tree_halls, self.selected_hall_id)
        if not hid:
            messagebox.showwarning("Выбор зала", "Выберите зал в верхней таблице.")
            return
        if not messagebox.askyesno("Удаление зала", "Удалить выбранный зал?"):
            return
        try:
            self.db.delete_hall(hid)
            self.selected_hall_id = None
        except sqlite3.Error as exc:
            messagebox.showerror("Невозможно удалить", f"Зал используется в заказах.\n({exc})")
            return
        self.refresh()
        self.on_data_changed()

    def _add_hl(self) -> None:
        hid = _get_tree_selected_id(self.tree_halls, self.selected_hall_id)
        if not hid:
            messagebox.showwarning("Выбор зала", "Сначала выберите зал в верхней таблице.")
            return
        lid = self.layout_name_to_id.get(self.v_l_name.get())
        if not lid:
            return
        try:
            new_hl = self.db.add_hall_layout(
                hid, lid,
                int(self.v_l_min.get()), int(self.v_l_max.get()), int(self.v_l_tables.get()),
            )
            self.selected_hl_id = new_hl
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка рассадки", str(exc))
            return
        self._refresh_hall_layouts()
        self.on_data_changed()

    def _update_hl(self) -> None:
        hlid = _get_tree_selected_id(self.tree_layouts, self.selected_hl_id)
        if not hlid:
            messagebox.showwarning("Выбор рассадки", "Выберите строку рассадки в нижней таблице.")
            return
        try:
            self.db.update_hall_layout(
                hlid,
                int(self.v_l_min.get()), int(self.v_l_max.get()), int(self.v_l_tables.get()),
            )
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка обновления", str(exc))
            return
        self.selected_hl_id = hlid
        self._refresh_hall_layouts()
        self.on_data_changed()

    def _delete_hl(self) -> None:
        hlid = _get_tree_selected_id(self.tree_layouts, self.selected_hl_id)
        if not hlid:
            messagebox.showwarning("Выбор рассадки", "Выберите строку рассадки в нижней таблице.")
            return
        if not messagebox.askyesno("Удаление рассадки", "Удалить выбранный вариант рассадки?"):
            return
        try:
            self.db.delete_hall_layout(hlid)
            self.selected_hl_id = None
        except sqlite3.Error as exc:
            messagebox.showerror("Невозможно удалить", f"Схема рассадки используется в заказах.\n({exc})")
            return
        self._refresh_hall_layouts()
        self.on_data_changed()


class HostsDirectoryFrame(ttk.Frame):
    """Вкладка управления справочником ведущих."""

    def __init__(self, parent: tk.Widget, db: EventPlannerDB, on_data_changed: Callable[[], None]):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_data_changed = on_data_changed
        self.selected_id: Optional[int] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        form = ttk.LabelFrame(self, text=" Карточка ведущего ", padding=8)
        form.pack(side="bottom", fill="x", pady=(8, 0))

        tbl_wrap = ttk.Frame(self)
        tbl_wrap.pack(side="top", fill="both", expand=True)
        cols = ("id", "name", "phone", "exp", "fee", "spec", "active")
        self.tree = ttk.Treeview(tbl_wrap, columns=cols, show="headings", height=12, selectmode="browse")
        for cid, txt, w, anc in [
            ("id", "ID", 40, "center"),
            ("name", "ФИО ведущего", 220, "w"),
            ("phone", "Телефон", 140, "w"),
            ("exp", "Стаж (лет)", 80, "e"),
            ("fee", "Гонорар, ₽", 100, "e"),
            ("spec", "Специализация", 280, "w"),
            ("active", "Активен", 70, "center"),
        ]:
            self.tree.heading(cid, text=txt)
            self.tree.column(cid, width=w, anchor=anc)
        vsb = ttk.Scrollbar(tbl_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.v_name = tk.StringVar()
        self.v_phone = tk.StringVar()
        self.v_exp = tk.StringVar(value="3")
        self.v_fee = tk.StringVar(value="20000")
        self.v_spec = tk.StringVar()
        self.v_active = tk.BooleanVar(value=True)

        ttk.Label(form, text="ФИО *:").grid(row=0, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_name, width=28).grid(row=0, column=1, padx=4, pady=3)
        ttk.Label(form, text="Телефон *:").grid(row=0, column=2, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_phone, width=20).grid(row=0, column=3, padx=4, pady=3)
        ttk.Label(form, text="Стаж (лет):").grid(row=0, column=4, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_exp, width=7).grid(row=0, column=5, padx=4, pady=3)
        ttk.Label(form, text="Гонорар ₽:").grid(row=0, column=6, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_fee, width=10).grid(row=0, column=7, padx=4, pady=3)

        ttk.Label(form, text="Специализация:").grid(row=1, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_spec, width=54).grid(row=1, column=1, columnspan=3, sticky="ew", padx=4, pady=3)
        ttk.Checkbutton(form, text="Доступен к заказам", variable=self.v_active).grid(row=1, column=4, columnspan=2, sticky="w", padx=4)

        btns = ttk.Frame(form)
        btns.grid(row=1, column=6, columnspan=2, sticky="e")
        ttk.Button(btns, text="Добавить", command=self._add).pack(side="left", padx=2)
        ttk.Button(btns, text="Обновить", command=self._update).pack(side="left", padx=2)
        ttk.Button(btns, text="Удалить", command=self._delete).pack(side="left", padx=2)

    def refresh(self) -> None:
        prev = self.selected_id
        for r in self.tree.get_children():
            self.tree.delete(r)
        self.cache = {h["host_id"]: h for h in self.db.get_hosts()}
        for h in self.cache.values():
            self.tree.insert(
                "", "end", iid=str(h["host_id"]),
                values=(h["host_id"], h["full_name"], h["phone"], h["experience_years"], f"{h['fee']:,.0f}", h["specialization"] or "", "Да" if h["is_active"] else "Нет"),
            )
        if prev and self.tree.exists(str(prev)):
            self.tree.selection_set(str(prev))

    def _on_select(self, _e=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        hid = int(sel[0])
        self.selected_id = hid
        h = self.cache[hid]
        self.v_name.set(h["full_name"])
        self.v_phone.set(h["phone"])
        self.v_exp.set(str(h["experience_years"]))
        self.v_fee.set(str(int(h["fee"])))
        self.v_spec.set(h["specialization"] or "")
        self.v_active.set(bool(h["is_active"]))

    def _add(self) -> None:
        try:
            self.selected_id = self.db.add_host(self.v_name.get(), self.v_phone.get(), int(self.v_exp.get()), float(self.v_fee.get()), self.v_spec.get(), int(self.v_active.get()))
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.refresh()
        self.on_data_changed()

    def _update(self) -> None:
        hid = _get_tree_selected_id(self.tree, self.selected_id)
        if not hid:
            messagebox.showwarning("Выбор ведущего", "Выберите ведущего в таблице.")
            return
        try:
            self.db.update_host(hid, self.v_name.get(), self.v_phone.get(), int(self.v_exp.get()), float(self.v_fee.get()), self.v_spec.get(), int(self.v_active.get()))
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.selected_id = hid
        self.refresh()
        self.on_data_changed()

    def _delete(self) -> None:
        hid = _get_tree_selected_id(self.tree, self.selected_id)
        if not hid:
            messagebox.showwarning("Выбор ведущего", "Выберите ведущего в таблице.")
            return
        if not messagebox.askyesno("Удаление", "Удалить выбранного ведущего?"):
            return
        try:
            self.db.delete_host(hid)
            self.selected_id = None
        except sqlite3.Error as exc:
            messagebox.showerror("Невозможно удалить", f"Ведущий назначен в существующих заказах.\n({exc})")
            return
        self.refresh()
        self.on_data_changed()


class AppetizersDirectoryFrame(ttk.Frame):
    """Вкладка управления меню стартовых закусок."""

    def __init__(self, parent: tk.Widget, db: EventPlannerDB, on_data_changed: Callable[[], None]):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_data_changed = on_data_changed
        self.selected_id: Optional[int] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        flt = ttk.Frame(self)
        flt.pack(side="top", fill="x", pady=(0, 6))
        ttk.Label(flt, text="Фильтр по категории:").pack(side="left", padx=4)
        self.v_flt_cat = tk.StringVar(value="Все категории")
        cmb = ttk.Combobox(flt, textvariable=self.v_flt_cat, values=["Все категории"] + APPETIZER_CATEGORIES, state="readonly", width=24)
        cmb.pack(side="left", padx=4)
        cmb.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        form = ttk.LabelFrame(self, text=" Позиция меню закусок ", padding=8)
        form.pack(side="bottom", fill="x", pady=(8, 0))

        tbl_wrap = ttk.Frame(self)
        tbl_wrap.pack(side="top", fill="both", expand=True)
        cols = ("id", "name", "cat", "weight", "price", "avail")
        self.tree = ttk.Treeview(tbl_wrap, columns=cols, show="headings", height=12, selectmode="browse")
        for cid, txt, w, anc in [
            ("id", "ID", 40, "center"),
            ("name", "Наименование закуски", 320, "w"),
            ("cat", "Категория", 170, "w"),
            ("weight", "Выход (г)", 85, "e"),
            ("price", "Цена, ₽", 95, "e"),
            ("avail", "В меню", 80, "center"),
        ]:
            self.tree.heading(cid, text=txt)
            self.tree.column(cid, width=w, anchor=anc)
        vsb = ttk.Scrollbar(tbl_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.v_name = tk.StringVar()
        self.v_cat = tk.StringVar(value=APPETIZER_CATEGORIES[0])
        self.v_weight = tk.StringVar(value="150")
        self.v_price = tk.StringVar(value="500")
        self.v_avail = tk.BooleanVar(value=True)

        ttk.Label(form, text="Название *:").grid(row=0, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_name, width=36).grid(row=0, column=1, padx=4, pady=3)
        ttk.Label(form, text="Категория:").grid(row=0, column=2, sticky="w", padx=4, pady=3)
        ttk.Combobox(form, textvariable=self.v_cat, values=APPETIZER_CATEGORIES, state="readonly", width=20).grid(row=0, column=3, padx=4, pady=3)
        ttk.Label(form, text="Выход (г):").grid(row=0, column=4, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_weight, width=7).grid(row=0, column=5, padx=4, pady=3)
        ttk.Label(form, text="Цена ₽:").grid(row=0, column=6, sticky="w", padx=4, pady=3)
        ttk.Entry(form, textvariable=self.v_price, width=9).grid(row=0, column=7, padx=4, pady=3)

        ttk.Checkbutton(form, text="Доступна для выбора в заказах", variable=self.v_avail).grid(row=1, column=1, sticky="w", padx=4, pady=4)
        btns = ttk.Frame(form)
        btns.grid(row=1, column=4, columnspan=4, sticky="e")
        ttk.Button(btns, text="Добавить", command=self._add).pack(side="left", padx=2)
        ttk.Button(btns, text="Обновить", command=self._update).pack(side="left", padx=2)
        ttk.Button(btns, text="Удалить", command=self._delete).pack(side="left", padx=2)

    def refresh(self) -> None:
        prev = self.selected_id
        for r in self.tree.get_children():
            self.tree.delete(r)
        items = self.db.get_appetizers(category=self.v_flt_cat.get())
        self.cache = {a["appetizer_id"]: a for a in items}
        for a in items:
            self.tree.insert(
                "", "end", iid=str(a["appetizer_id"]),
                values=(a["appetizer_id"], a["name"], a["category"], a["weight_grams"], f"{a['price']:,.0f}", "Да" if a["is_available"] else "Архив"),
            )
        if prev and self.tree.exists(str(prev)):
            self.tree.selection_set(str(prev))

    def _on_select(self, _e=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        aid = int(sel[0])
        self.selected_id = aid
        a = self.cache[aid]
        self.v_name.set(a["name"])
        self.v_cat.set(a["category"])
        self.v_weight.set(str(a["weight_grams"]))
        self.v_price.set(str(int(a["price"])))
        self.v_avail.set(bool(a["is_available"]))

    def _add(self) -> None:
        try:
            self.selected_id = self.db.add_appetizer(self.v_name.get(), self.v_cat.get(), int(self.v_weight.get()), float(self.v_price.get()), int(self.v_avail.get()))
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.refresh()
        self.on_data_changed()

    def _update(self) -> None:
        aid = _get_tree_selected_id(self.tree, self.selected_id)
        if not aid:
            messagebox.showwarning("Выбор закуски", "Выберите позицию меню в таблице.")
            return
        try:
            self.db.update_appetizer(aid, self.v_name.get(), self.v_cat.get(), int(self.v_weight.get()), float(self.v_price.get()), int(self.v_avail.get()))
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.selected_id = aid
        self.refresh()
        self.on_data_changed()

    def _delete(self) -> None:
        aid = _get_tree_selected_id(self.tree, self.selected_id)
        if not aid:
            messagebox.showwarning("Выбор закуски", "Выберите позицию меню в таблице.")
            return
        if not messagebox.askyesno("Удаление", "Удалить выбранную закуску?"):
            return
        try:
            self.db.delete_appetizer(aid)
            self.selected_id = None
        except sqlite3.Error as exc:
            messagebox.showerror("Невозможно удалить", f"Закуска входит в существующие заказы (переведите её в архив).\n({exc})")
            return
        self.refresh()
        self.on_data_changed()


class ClientsGenresFrame(ttk.Frame):
    """Вкладка управления заказчиками (входной документ №2) и музыкальными жанрами."""

    def __init__(self, parent: tk.Widget, db: EventPlannerDB, on_data_changed: Callable[[], None]):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_data_changed = on_data_changed
        self.selected_client_id: Optional[int] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)

        # --- Левая часть: Клиенты ---
        left = ttk.LabelFrame(paned, text=" Заказчики (Входной документ: Карточка клиента) ", padding=8)
        paned.add(left, weight=3)

        sbar = ttk.Frame(left)
        sbar.pack(side="top", fill="x", pady=(0, 6))
        ttk.Label(sbar, text="Поиск:").pack(side="left")
        self.v_search = tk.StringVar()
        ent = ttk.Entry(sbar, textvariable=self.v_search, width=28)
        ent.pack(side="left", padx=4)
        ent.bind("<KeyRelease>", lambda e: self.refresh())

        cform = ttk.Frame(left, padding=(0, 8, 0, 0))
        cform.pack(side="bottom", fill="x")

        tbl_c = ttk.Frame(left)
        tbl_c.pack(side="top", fill="both", expand=True)
        cols = ("id", "name", "phone", "email", "org")
        self.tree_clients = ttk.Treeview(tbl_c, columns=cols, show="headings", height=12, selectmode="browse")
        for cid, txt, w in [
            ("id", "ID", 36),
            ("name", "ФИО заказчика", 190),
            ("phone", "Телефон", 130),
            ("email", "E-mail", 150),
            ("org", "Организация", 150),
        ]:
            self.tree_clients.heading(cid, text=txt)
            self.tree_clients.column(cid, width=w)
        vsb_c = ttk.Scrollbar(tbl_c, orient="vertical", command=self.tree_clients.yview)
        self.tree_clients.configure(yscrollcommand=vsb_c.set)
        vsb_c.pack(side="right", fill="y")
        self.tree_clients.pack(side="left", fill="both", expand=True)
        self.tree_clients.bind("<<TreeviewSelect>>", self._on_client_select)

        self.v_c_name = tk.StringVar()
        self.v_c_phone = tk.StringVar()
        self.v_c_email = tk.StringVar()
        self.v_c_org = tk.StringVar()

        ttk.Label(cform, text="ФИО *:").grid(row=0, column=0, sticky="w", padx=3, pady=2)
        ttk.Entry(cform, textvariable=self.v_c_name, width=26).grid(row=0, column=1, padx=3, pady=2)
        ttk.Label(cform, text="Телефон *:").grid(row=0, column=2, sticky="w", padx=3, pady=2)
        ttk.Entry(cform, textvariable=self.v_c_phone, width=20).grid(row=0, column=3, padx=3, pady=2)
        ttk.Label(cform, text="E-mail:").grid(row=1, column=0, sticky="w", padx=3, pady=2)
        ttk.Entry(cform, textvariable=self.v_c_email, width=26).grid(row=1, column=1, padx=3, pady=2)
        ttk.Label(cform, text="Организация:").grid(row=1, column=2, sticky="w", padx=3, pady=2)
        ttk.Entry(cform, textvariable=self.v_c_org, width=20).grid(row=1, column=3, padx=3, pady=2)

        btns = ttk.Frame(cform)
        btns.grid(row=2, column=0, columnspan=4, sticky="e", pady=(6, 0))
        ttk.Button(btns, text="Добавить клиента", command=self._add_client).pack(side="left", padx=2)
        ttk.Button(btns, text="Обновить", command=self._update_client).pack(side="left", padx=2)
        ttk.Button(btns, text="Удалить", command=self._delete_client).pack(side="left", padx=2)

        # --- Правая часть: Музыкальные жанры ---
        right = ttk.LabelFrame(paned, text=" Музыкальные жанры ", padding=8)
        paned.add(right, weight=1)

        gform = ttk.Frame(right, padding=(0, 8, 0, 0))
        gform.pack(side="bottom", fill="x")

        tbl_g = ttk.Frame(right)
        tbl_g.pack(side="top", fill="both", expand=True)
        self.tree_genres = ttk.Treeview(tbl_g, columns=("id", "name"), show="headings", height=12, selectmode="browse")
        self.tree_genres.heading("id", text="ID")
        self.tree_genres.heading("name", text="Жанр")
        self.tree_genres.column("id", width=40, anchor="center")
        self.tree_genres.column("name", width=180)
        vsb_g = ttk.Scrollbar(tbl_g, orient="vertical", command=self.tree_genres.yview)
        self.tree_genres.configure(yscrollcommand=vsb_g.set)
        vsb_g.pack(side="right", fill="y")
        self.tree_genres.pack(side="left", fill="both", expand=True)

        self.v_genre = tk.StringVar()
        ttk.Entry(gform, textvariable=self.v_genre).pack(fill="x", pady=(0, 4))
        gbtns = ttk.Frame(gform)
        gbtns.pack(fill="x")
        ttk.Button(gbtns, text="Добавить жанр", command=self._add_genre).pack(side="left", padx=2)
        ttk.Button(gbtns, text="Удалить", command=self._delete_genre).pack(side="right", padx=2)

    def refresh(self) -> None:
        prev = self.selected_client_id
        for r in self.tree_clients.get_children():
            self.tree_clients.delete(r)
        clients = self.db.get_clients(self.v_search.get())
        self.clients_cache = {c["client_id"]: c for c in clients}
        for c in clients:
            self.tree_clients.insert(
                "", "end", iid=str(c["client_id"]),
                values=(c["client_id"], c["full_name"], c["phone"], c["email"] or "", c["organization"] or "Частное лицо"),
            )
        if prev and self.tree_clients.exists(str(prev)):
            self.tree_clients.selection_set(str(prev))

        for r in self.tree_genres.get_children():
            self.tree_genres.delete(r)
        for g in self.db.get_music_genres():
            self.tree_genres.insert("", "end", iid=str(g["genre_id"]), values=(g["genre_id"], g["name"]))

    def _on_client_select(self, _e=None) -> None:
        sel = self.tree_clients.selection()
        if not sel:
            return
        cid = int(sel[0])
        self.selected_client_id = cid
        c = self.clients_cache[cid]
        self.v_c_name.set(c["full_name"])
        self.v_c_phone.set(c["phone"])
        self.v_c_email.set(c["email"] or "")
        self.v_c_org.set(c["organization"] or "")

    def _add_client(self) -> None:
        try:
            self.selected_client_id = self.db.add_client(self.v_c_name.get(), self.v_c_phone.get(), self.v_c_email.get(), self.v_c_org.get())
        except sqlite3.Error as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.refresh()
        self.on_data_changed()

    def _update_client(self) -> None:
        cid = _get_tree_selected_id(self.tree_clients, self.selected_client_id)
        if not cid:
            messagebox.showwarning("Выбор заказчика", "Выберите заказчика в таблице.")
            return
        try:
            self.db.update_client(cid, self.v_c_name.get(), self.v_c_phone.get(), self.v_c_email.get(), self.v_c_org.get())
        except sqlite3.Error as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.selected_client_id = cid
        self.refresh()
        self.on_data_changed()

    def _delete_client(self) -> None:
        cid = _get_tree_selected_id(self.tree_clients, self.selected_client_id)
        if not cid:
            messagebox.showwarning("Выбор заказчика", "Выберите заказчика в таблице.")
            return
        if not messagebox.askyesno("Удаление", "Удалить выбранного заказчика?"):
            return
        try:
            self.db.delete_client(cid)
            self.selected_client_id = None
        except sqlite3.Error as exc:
            messagebox.showerror("Невозможно удалить", f"У клиента есть оформленные заказы.\n({exc})")
            return
        self.refresh()
        self.on_data_changed()

    def _add_genre(self) -> None:
        name = self.v_genre.get().strip()
        if not name:
            messagebox.showwarning("Новый жанр", "Введите название музыкального жанра.")
            return
        try:
            self.db.add_music_genre(name)
            self.v_genre.set("")
        except sqlite3.Error as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        self.refresh()
        self.on_data_changed()

    def _delete_genre(self) -> None:
        sel = self.tree_genres.selection()
        if not sel:
            messagebox.showwarning("Выбор жанра", "Выберите жанр в списке справа.")
            return
        try:
            self.db.delete_music_genre(int(sel[0]))
        except sqlite3.Error as exc:
            messagebox.showerror("Невозможно удалить", f"Жанр используется в заказах.\n({exc})")
            return
        self.refresh()
        self.on_data_changed()

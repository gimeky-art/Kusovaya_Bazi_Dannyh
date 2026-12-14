"""
Модуль работы с базой данных SQLite для ИС «EventPlanner».
Обеспечивает инициализацию схемы, CRUD-операции, фильтрацию свободных
залов/ведущих и транзакционное сохранение полной конфигурации заказа.
"""

import os
import sqlite3
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


def _get_app_dir() -> str:
    """Папка рядом с .exe или .py — здесь хранится файл БД event_planner.db."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _get_resource_path(filename: str) -> str:
    """Путь к встроенным ресурсам (schema.sql, seed_data.sql) для .py и PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, filename)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)


BASE_DIR = _get_app_dir()
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "event_planner.db")
SCHEMA_PATH = _get_resource_path("schema.sql")
SEED_PATH = _get_resource_path("seed_data.sql")


class EventPlannerDB:
    """Слой доступа к данным (DAL) для приложения EventPlanner."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        self._init_database()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_database(self) -> None:
        is_new = not os.path.exists(self.db_path) or os.path.getsize(self.db_path) == 0
        with self.connect() as conn:
            with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
                conn.executescript(f.read())
            if is_new:
                count = conn.execute("SELECT COUNT(*) FROM halls").fetchone()[0]
                if count == 0 and os.path.exists(SEED_PATH):
                    with open(SEED_PATH, "r", encoding="utf-8") as f:
                        conn.executescript(f.read())

    def reset_demo_data(self) -> None:
        """Пересоздаёт базу данных с исходными демонстрационными данными."""
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        self._init_database()

    # ------------------------------------------------------------------
    # Универсальные помощники
    # ------------------------------------------------------------------
    def fetch_all(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def fetch_one(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Заказчики (clients)
    # ------------------------------------------------------------------
    def get_clients(self, search: str = "") -> List[Dict[str, Any]]:
        if search.strip():
            like = f"%{search.strip()}%"
            return self.fetch_all(
                """
                SELECT * FROM clients
                WHERE full_name LIKE ? OR phone LIKE ? OR COALESCE(organization, '') LIKE ?
                ORDER BY full_name
                """,
                (like, like, like),
            )
        return self.fetch_all("SELECT * FROM clients ORDER BY full_name")

    def add_client(self, full_name: str, phone: str, email: str = "", organization: str = "") -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO clients (full_name, phone, email, organization) VALUES (?, ?, ?, ?)",
                (full_name.strip(), phone.strip(), email.strip() or None, organization.strip() or None),
            )
            return int(cur.lastrowid)

    def update_client(self, client_id: int, full_name: str, phone: str, email: str = "", organization: str = "") -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE clients
                SET full_name = ?, phone = ?, email = ?, organization = ?
                WHERE client_id = ?
                """,
                (full_name.strip(), phone.strip(), email.strip() or None, organization.strip() or None, client_id),
            )

    def delete_client(self, client_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM clients WHERE client_id = ?", (client_id,))

    # ------------------------------------------------------------------
    # Банкетные залы и схемы рассадки (halls, seating_layouts, hall_layouts)
    # ------------------------------------------------------------------
    def get_halls(self, active_only: bool = False) -> List[Dict[str, Any]]:
        where = "WHERE is_active = 1" if active_only else ""
        return self.fetch_all(f"SELECT * FROM halls {where} ORDER BY name")

    def add_hall(self, name: str, address: str, max_capacity: int, base_price: float, description: str = "", is_active: int = 1) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO halls (name, address, max_capacity, base_price, description, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name.strip(), address.strip(), int(max_capacity), float(base_price), description.strip() or None, int(is_active)),
            )
            return int(cur.lastrowid)

    def update_hall(self, hall_id: int, name: str, address: str, max_capacity: int, base_price: float, description: str = "", is_active: int = 1) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE halls
                SET name = ?, address = ?, max_capacity = ?, base_price = ?, description = ?, is_active = ?
                WHERE hall_id = ?
                """,
                (name.strip(), address.strip(), int(max_capacity), float(base_price), description.strip() or None, int(is_active), hall_id),
            )

    def delete_hall(self, hall_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM halls WHERE hall_id = ?", (hall_id,))

    def get_seating_layouts(self) -> List[Dict[str, Any]]:
        return self.fetch_all("SELECT * FROM seating_layouts ORDER BY name")

    def add_seating_layout(self, name: str, description: str = "") -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO seating_layouts (name, description) VALUES (?, ?)",
                (name.strip(), description.strip() or None),
            )
            return int(cur.lastrowid)

    def get_hall_layouts(self, hall_id: Optional[int] = None) -> List[Dict[str, Any]]:
        sql = """
            SELECT hl.hall_layout_id, hl.hall_id, h.name AS hall_name,
                   hl.layout_id, sl.name AS layout_name, sl.description AS layout_description,
                   hl.min_guests, hl.max_guests, hl.tables_count
            FROM hall_layouts hl
            JOIN halls h ON h.hall_id = hl.hall_id
            JOIN seating_layouts sl ON sl.layout_id = hl.layout_id
        """
        params: Tuple[Any, ...] = ()
        if hall_id is not None:
            sql += " WHERE hl.hall_id = ?"
            params = (hall_id,)
        sql += " ORDER BY h.name, sl.name"
        return self.fetch_all(sql, params)

    def add_hall_layout(self, hall_id: int, layout_id: int, min_guests: int, max_guests: int, tables_count: int) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO hall_layouts (hall_id, layout_id, min_guests, max_guests, tables_count)
                VALUES (?, ?, ?, ?, ?)
                """,
                (int(hall_id), int(layout_id), int(min_guests), int(max_guests), int(tables_count)),
            )
            return int(cur.lastrowid)

    def update_hall_layout(self, hall_layout_id: int, min_guests: int, max_guests: int, tables_count: int) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE hall_layouts
                SET min_guests = ?, max_guests = ?, tables_count = ?
                WHERE hall_layout_id = ?
                """,
                (int(min_guests), int(max_guests), int(tables_count), int(hall_layout_id)),
            )

    def delete_hall_layout(self, hall_layout_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM hall_layouts WHERE hall_layout_id = ?", (hall_layout_id,))

    # ------------------------------------------------------------------
    # Ведущие (hosts)
    # ------------------------------------------------------------------
    def get_hosts(self, active_only: bool = False) -> List[Dict[str, Any]]:
        where = "WHERE is_active = 1" if active_only else ""
        return self.fetch_all(f"SELECT * FROM hosts {where} ORDER BY full_name")

    def add_host(self, full_name: str, phone: str, experience_years: int, fee: float, specialization: str = "", is_active: int = 1) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO hosts (full_name, phone, experience_years, fee, specialization, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (full_name.strip(), phone.strip(), int(experience_years), float(fee), specialization.strip() or None, int(is_active)),
            )
            return int(cur.lastrowid)

    def update_host(self, host_id: int, full_name: str, phone: str, experience_years: int, fee: float, specialization: str = "", is_active: int = 1) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE hosts
                SET full_name = ?, phone = ?, experience_years = ?, fee = ?, specialization = ?, is_active = ?
                WHERE host_id = ?
                """,
                (full_name.strip(), phone.strip(), int(experience_years), float(fee), specialization.strip() or None, int(is_active), host_id),
            )

    def delete_host(self, host_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM hosts WHERE host_id = ?", (host_id,))

    # ------------------------------------------------------------------
    # Стартовые закуски (appetizers)
    # ------------------------------------------------------------------
    def get_appetizers(self, available_only: bool = False, category: str = "") -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if available_only:
            clauses.append("is_available = 1")
        if category and category != "Все категории":
            clauses.append("category = ?")
            params.append(category)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.fetch_all(f"SELECT * FROM appetizers {where} ORDER BY category, name", tuple(params))

    def add_appetizer(self, name: str, category: str, weight_grams: int, price: float, is_available: int = 1) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO appetizers (name, category, weight_grams, price, is_available)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name.strip(), category, int(weight_grams), float(price), int(is_available)),
            )
            return int(cur.lastrowid)

    def update_appetizer(self, appetizer_id: int, name: str, category: str, weight_grams: int, price: float, is_available: int = 1) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE appetizers
                SET name = ?, category = ?, weight_grams = ?, price = ?, is_available = ?
                WHERE appetizer_id = ?
                """,
                (name.strip(), category, int(weight_grams), float(price), int(is_available), appetizer_id),
            )

    def delete_appetizer(self, appetizer_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM appetizers WHERE appetizer_id = ?", (appetizer_id,))

    # ------------------------------------------------------------------
    # Музыкальные жанры (music_genres)
    # ------------------------------------------------------------------
    def get_music_genres(self) -> List[Dict[str, Any]]:
        return self.fetch_all("SELECT * FROM music_genres ORDER BY name")

    def add_music_genre(self, name: str) -> int:
        with self.connect() as conn:
            cur = conn.execute("INSERT INTO music_genres (name) VALUES (?)", (name.strip(),))
            return int(cur.lastrowid)

    def delete_music_genre(self, genre_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM music_genres WHERE genre_id = ?", (genre_id,))

    # ------------------------------------------------------------------
    # Подбор свободных залов, подходящих рассадок и свободных ведущих
    # ------------------------------------------------------------------
    def get_available_halls(
        self,
        event_date: str,
        start_time: str,
        end_time: str,
        guests_count: int,
        exclude_order_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Возвращает активные залы, свободные на интервал времени и вмещающие гостей."""
        return self.fetch_all(
            """
            SELECT h.*
            FROM halls h
            WHERE h.is_active = 1
              AND h.max_capacity >= ?
              AND EXISTS (
                  SELECT 1 FROM hall_layouts hl
                  WHERE hl.hall_id = h.hall_id
                    AND ? BETWEEN hl.min_guests AND hl.max_guests
              )
              AND NOT EXISTS (
                  SELECT 1 FROM event_orders eo
                  WHERE eo.hall_id = h.hall_id
                    AND eo.event_date = ?
                    AND eo.status != 'Отменён'
                    AND (? IS NULL OR eo.order_id != ?)
                    AND ? < eo.end_time
                    AND ? > eo.start_time
              )
            ORDER BY h.base_price ASC, h.max_capacity ASC
            """,
            (guests_count, guests_count, event_date, exclude_order_id, exclude_order_id, start_time, end_time),
        )

    def get_matching_layouts(self, hall_id: int, guests_count: int) -> List[Dict[str, Any]]:
        """Возвращает схемы рассадки выбранного зала, допустимые для числа гостей."""
        return self.fetch_all(
            """
            SELECT hl.hall_layout_id, hl.hall_id, hl.layout_id,
                   sl.name AS layout_name, sl.description AS layout_description,
                   hl.min_guests, hl.max_guests, hl.tables_count
            FROM hall_layouts hl
            JOIN seating_layouts sl ON sl.layout_id = hl.layout_id
            WHERE hl.hall_id = ?
              AND ? BETWEEN hl.min_guests AND hl.max_guests
            ORDER BY sl.name
            """,
            (hall_id, guests_count),
        )

    def get_available_hosts(
        self,
        event_date: str,
        start_time: str,
        end_time: str,
        exclude_order_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Возвращает активных ведущих, свободных в выбранную дату и время."""
        return self.fetch_all(
            """
            SELECT ho.*
            FROM hosts ho
            WHERE ho.is_active = 1
              AND NOT EXISTS (
                  SELECT 1 FROM event_orders eo
                  WHERE eo.host_id = ho.host_id
                    AND eo.event_date = ?
                    AND eo.status != 'Отменён'
                    AND (? IS NULL OR eo.order_id != ?)
                    AND ? < eo.end_time
                    AND ? > eo.start_time
              )
            ORDER BY ho.fee ASC, ho.full_name ASC
            """,
            (event_date, exclude_order_id, exclude_order_id, start_time, end_time),
        )

    # ------------------------------------------------------------------
    # Заказы мероприятий (event_orders + закуски + музыка)
    # ------------------------------------------------------------------
    def get_orders(self, status_filter: str = "Все", search: str = "") -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if status_filter and status_filter != "Все":
            clauses.append("status = ?")
            params.append(status_filter)
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(event_title LIKE ? OR client_name LIKE ? OR hall_name LIKE ? OR host_name LIKE ?)")
            params.extend([like, like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.fetch_all(
            f"SELECT * FROM v_order_summary {where} ORDER BY event_date DESC, start_time DESC",
            tuple(params),
        )

    def get_order_full_details(self, order_id: int) -> Optional[Dict[str, Any]]:
        """Возвращает полную конфигурацию заказа: основные данные, закуски и музыку."""
        summary = self.fetch_one("SELECT * FROM v_order_summary WHERE order_id = ?", (order_id,))
        if not summary:
            return None
        raw = self.fetch_one(
            "SELECT hall_layout_id, notes FROM event_orders WHERE order_id = ?",
            (order_id,),
        )
        summary["hall_layout_id"] = raw["hall_layout_id"]
        summary["notes"] = raw["notes"] or ""
        summary["appetizers"] = self.fetch_all(
            """
            SELECT oa.appetizer_id, a.name, a.category, a.weight_grams,
                   oa.quantity, oa.unit_price,
                   ROUND(oa.quantity * oa.unit_price, 2) AS subtotal
            FROM order_appetizers oa
            JOIN appetizers a ON a.appetizer_id = oa.appetizer_id
            WHERE oa.order_id = ?
            ORDER BY a.category, a.name
            """,
            (order_id,),
        )
        music = self.fetch_one(
            "SELECT preferred_artists, unwanted_music, dj_notes FROM order_music_preferences WHERE order_id = ?",
            (order_id,),
        )
        summary["music"] = music or {
            "preferred_artists": "",
            "unwanted_music": "",
            "dj_notes": "",
        }
        genres = self.fetch_all(
            """
            SELECT mg.genre_id, mg.name
            FROM order_music_genres omg
            JOIN music_genres mg ON mg.genre_id = omg.genre_id
            WHERE omg.order_id = ?
            ORDER BY mg.name
            """,
            (order_id,),
        )
        summary["genres"] = genres
        return summary

    def save_order(
        self,
        *,
        client_id: int,
        hall_id: int,
        hall_layout_id: int,
        host_id: int,
        event_title: str,
        event_date: str,
        start_time: str,
        end_time: str,
        guests_count: int,
        status: str,
        notes: str,
        appetizers: List[Tuple[int, int, float]],
        genre_ids: List[int],
        preferred_artists: str,
        unwanted_music: str,
        dj_notes: str,
        order_id: Optional[int] = None,
    ) -> int:
        """
        Транзакционно создаёт или обновляет заказ с полной конфигурацией:
        параметры зала/рассадки/ведущего, закуски, музыкальные жанры и стоп-лист.
        """
        # Валидация формата даты и времени на уровне клиента до обращения к БД
        try:
            datetime.strptime(event_date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Неверный формат даты. Используйте ГГГГ-ММ-ДД (например, 2026-12-25).") from exc

        for label, tval in (("времени начала", start_time), ("времени окончания", end_time)):
            try:
                datetime.strptime(tval, "%H:%M")
            except ValueError as exc:
                raise ValueError(f"Неверный формат {label}. Используйте ЧЧ:ММ (например, 18:00).") from exc

        if end_time <= start_time:
            raise ValueError("Время окончания мероприятия должно быть позже времени начала.")

        with self.connect() as conn:
            if order_id is None:
                cur = conn.execute(
                    """
                    INSERT INTO event_orders (
                        client_id, hall_id, hall_layout_id, host_id,
                        event_title, event_date, start_time, end_time,
                        guests_count, status, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        client_id, hall_id, hall_layout_id, host_id,
                        event_title.strip(), event_date, start_time, end_time,
                        int(guests_count), status, notes.strip() or None,
                    ),
                )
                target_id = int(cur.lastrowid)
            else:
                conn.execute(
                    """
                    UPDATE event_orders
                    SET client_id = ?, hall_id = ?, hall_layout_id = ?, host_id = ?,
                        event_title = ?, event_date = ?, start_time = ?, end_time = ?,
                        guests_count = ?, status = ?, notes = ?
                    WHERE order_id = ?
                    """,
                    (
                        client_id, hall_id, hall_layout_id, host_id,
                        event_title.strip(), event_date, start_time, end_time,
                        int(guests_count), status, notes.strip() or None, order_id,
                    ),
                )
                target_id = int(order_id)
                conn.execute("DELETE FROM order_appetizers WHERE order_id = ?", (target_id,))
                conn.execute("DELETE FROM order_music_genres WHERE order_id = ?", (target_id,))
                conn.execute("DELETE FROM order_music_preferences WHERE order_id = ?", (target_id,))

            for app_id, qty, unit_price in appetizers:
                conn.execute(
                    """
                    INSERT INTO order_appetizers (order_id, appetizer_id, quantity, unit_price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (int(target_id), int(app_id), int(qty), float(unit_price)),
                )

            conn.execute(
                """
                INSERT INTO order_music_preferences (order_id, preferred_artists, unwanted_music, dj_notes)
                VALUES (?, ?, ?, ?)
                """,
                (
                    target_id,
                    preferred_artists.strip() or None,
                    unwanted_music.strip() or None,
                    dj_notes.strip() or None,
                ),
            )

            for gid in sorted(set(genre_ids)):
                conn.execute(
                    "INSERT INTO order_music_genres (order_id, genre_id) VALUES (?, ?)",
                    (target_id, int(gid)),
                )

            return target_id

    def update_order_status(self, order_id: int, new_status: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE event_orders SET status = ? WHERE order_id = ?",
                (new_status, order_id),
            )

    def delete_order(self, order_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM event_orders WHERE order_id = ?", (order_id,))

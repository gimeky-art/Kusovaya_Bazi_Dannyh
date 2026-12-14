"""
Модуль формирования выходных документов и SQL-отчётов ИС «EventPlanner».
Содержит 8 отчётов, покрывающих все обязательные типы SQL-запросов:
выбор, поиск, вычисления, сортировка, группировка с агрегатными функциями
(статические и динамические с параметрами пользователя), а также экспорт в CSV и HTML.
"""

import csv
import html
from typing import Any, Dict, List, Tuple

from database import EventPlannerDB


REPORT_CATALOG: List[Dict[str, Any]] = [
    {
        "key": "order_estimates",
        "title": "1. Реестр заказов и итоговая смета мероприятий",
        "sql_types": "Вычисления, сортировка, выбор (динамический по статусу)",
        "description": "Расчёт стоимости аренды, ведущего, стартовых закусок, итоговой суммы и среднего чека на одного гостя.",
        "params": ["status"],
    },
    {
        "key": "free_halls",
        "title": "2. Подбор свободных залов и схем рассадки на дату",
        "sql_types": "Поиск, выбор, сортировка (динамический)",
        "description": "Поиск незанятых залов и подходящих схем рассадки по дате, времени и количеству гостей.",
        "params": ["date", "start_time", "end_time", "guests"],
    },
    {
        "key": "host_schedule",
        "title": "3. Статус занятости ведущих на указанную дату и время",
        "sql_types": "Поиск, выбор, вычисления CASE (динамический)",
        "description": "Определяет, какие ведущие свободны в выбранный слот, а какие заняты (с указанием мероприятия).",
        "params": ["date", "start_time", "end_time"],
    },
    {
        "key": "hall_analytics",
        "title": "4. Финансовая аналитика и загрузка банкетных залов",
        "sql_types": "Группировка (GROUP BY), агрегатные функции, вычисления, сортировка (динамический по периоду)",
        "description": "Сводка по каждому залу: число мероприятий, сумма гостей, % заполняемости и общая выручка.",
        "params": ["date_from", "date_to"],
    },
    {
        "key": "top_appetizers",
        "title": "5. Рейтинг популярности стартовых закусок (ТОП меню)",
        "sql_types": "Группировка (GROUP BY), агрегатные функции, сортировка (статический)",
        "description": "Анализ спроса по позициям меню: число заказов, суммарное количество порций и выручка.",
        "params": [],
    },
    {
        "key": "host_performance",
        "title": "6. Сводка по загрузке и гонорарам ведущих",
        "sql_types": "Группировка (GROUP BY), агрегатные функции, вычисления (статический)",
        "description": "Количество проведённых и подтверждённых вечеров, обслуженных гостей и суммарный гонорар каждого ведущего.",
        "params": [],
    },
    {
        "key": "search_by_music_or_client",
        "title": "7. Поиск заказов по клиенту, жанру или музыкальному стоп-листу",
        "sql_types": "Поиск (LIKE), выбор, группировка строк (динамический)",
        "description": "Полнотекстовый поиск мероприятий по ФИО/компании заказчика, названию, жанру, исполнителям или нежелательной музыке.",
        "params": ["keyword"],
    },
    {
        "key": "upcoming_kitchen_plan",
        "title": "8. План закупки стартовых закусок для кухни (ближайшие заказы)",
        "sql_types": "Группировка (GROUP BY), выбор, вычисления, сортировка (динамический по периоду)",
        "description": "Суммарная потребность кухни в порциях и килограммах по подтверждённым заказам за выбранный период.",
        "params": ["date_from", "date_to"],
    },
]


def run_report(
    db: EventPlannerDB,
    report_key: str,
    params: Dict[str, Any],
) -> Tuple[List[str], List[Tuple[Any, ...]], str]:
    """
    Выполняет выбранный отчёт.
    Возвращает кортеж: (список заголовков колонок, список строк, текст SQL-запроса).
    """

    if report_key == "order_estimates":
        status = params.get("status", "Все")
        sql = """
SELECT
    order_id AS "№",
    event_date AS "Дата",
    start_time || '–' || end_time AS "Время",
    event_title AS "Мероприятие",
    client_name AS "Заказчик",
    hall_name AS "Зал",
    guests_count AS "Гостей",
    hall_price AS "Аренда, ₽",
    host_fee AS "Ведущий, ₽",
    appetizers_total AS "Закуски, ₽",
    total_cost AS "Итого, ₽",
    ROUND(total_cost / guests_count, 2) AS "На 1 гостя, ₽",
    status AS "Статус"
FROM v_order_summary
WHERE (? = 'Все' OR status = ?)
ORDER BY event_date DESC, total_cost DESC;
""".strip()
        rows = db.fetch_all(sql, (status, status))
        headers = [
            "№", "Дата", "Время", "Мероприятие", "Заказчик", "Зал",
            "Гостей", "Аренда, ₽", "Ведущий, ₽", "Закуски, ₽",
            "Итого, ₽", "На 1 гостя, ₽", "Статус",
        ]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "free_halls":
        ev_date = params.get("date", "")
        st = params.get("start_time", "18:00")
        et = params.get("end_time", "23:00")
        guests = int(params.get("guests", 30))
        sql = """
SELECT
    h.name AS "Банкетный зал",
    h.address AS "Адрес",
    h.max_capacity AS "Макс. гостей",
    h.base_price AS "Аренда, ₽",
    sl.name AS "Схема рассадки",
    hl.min_guests || '–' || hl.max_guests AS "Диапазон гостей",
    hl.tables_count AS "Столов"
FROM halls h
JOIN hall_layouts hl ON hl.hall_id = h.hall_id
JOIN seating_layouts sl ON sl.layout_id = hl.layout_id
WHERE h.is_active = 1
  AND h.max_capacity >= ?
  AND ? BETWEEN hl.min_guests AND hl.max_guests
  AND NOT EXISTS (
      SELECT 1 FROM event_orders eo
      WHERE eo.hall_id = h.hall_id
        AND eo.event_date = ?
        AND eo.status != 'Отменён'
        AND ? < eo.end_time
        AND ? > eo.start_time
  )
ORDER BY h.base_price ASC, sl.name ASC;
""".strip()
        rows = db.fetch_all(sql, (guests, guests, ev_date, st, et))
        headers = ["Банкетный зал", "Адрес", "Макс. гостей", "Аренда, ₽", "Схема рассадки", "Диапазон гостей", "Столов"]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "host_schedule":
        ev_date = params.get("date", "")
        st = params.get("start_time", "18:00")
        et = params.get("end_time", "23:00")
        sql = """
SELECT
    ho.full_name AS "Ведущий",
    ho.phone AS "Телефон",
    ho.experience_years AS "Стаж (лет)",
    ho.fee AS "Гонорар, ₽",
    ho.specialization AS "Специализация",
    CASE
        WHEN eo.order_id IS NULL THEN 'Свободен'
        ELSE 'Занят (' || eo.start_time || '–' || eo.end_time || ')'
    END AS "Статус на слот",
    COALESCE(eo.event_title, '—') AS "Мероприятие"
FROM hosts ho
LEFT JOIN event_orders eo
  ON eo.host_id = ho.host_id
 AND eo.event_date = ?
 AND eo.status != 'Отменён'
 AND ? < eo.end_time
 AND ? > eo.start_time
WHERE ho.is_active = 1
ORDER BY CASE WHEN eo.order_id IS NULL THEN 0 ELSE 1 END, ho.fee ASC;
""".strip()
        rows = db.fetch_all(sql, (ev_date, st, et))
        headers = ["Ведущий", "Телефон", "Стаж (лет)", "Гонорар, ₽", "Специализация", "Статус на слот", "Мероприятие"]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "hall_analytics":
        d_from = params.get("date_from", "2000-01-01")
        d_to = params.get("date_to", "2099-12-31")
        sql = """
SELECT
    h.name AS "Банкетный зал",
    h.max_capacity AS "Вместимость",
    COUNT(v.order_id) AS "Мероприятий",
    COALESCE(SUM(v.guests_count), 0) AS "Всего гостей",
    COALESCE(ROUND(AVG(v.guests_count), 1), 0) AS "Ср. гостей",
    COALESCE(ROUND(AVG(100.0 * v.guests_count / h.max_capacity), 1), 0) AS "Заполняемость, %",
    COALESCE(ROUND(SUM(v.hall_price), 2), 0) AS "Выручка аренды, ₽",
    COALESCE(ROUND(SUM(v.total_cost), 2), 0) AS "Общий оборот, ₽"
FROM halls h
LEFT JOIN v_order_summary v
  ON v.hall_id = h.hall_id
 AND v.status != 'Отменён'
 AND v.event_date BETWEEN ? AND ?
GROUP BY h.hall_id, h.name, h.max_capacity
ORDER BY "Общий оборот, ₽" DESC, h.name ASC;
""".strip()
        rows = db.fetch_all(sql, (d_from, d_to))
        headers = [
            "Банкетный зал", "Вместимость", "Мероприятий", "Всего гостей",
            "Ср. гостей", "Заполняемость, %", "Выручка аренды, ₽", "Общий оборот, ₽",
        ]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "top_appetizers":
        sql = """
SELECT
    a.name AS "Закуска",
    a.category AS "Категория",
    a.price AS "Цена, ₽",
    COUNT(DISTINCT oa.order_id) AS "В заказах",
    COALESCE(SUM(oa.quantity), 0) AS "Порций заказано",
    COALESCE(ROUND(SUM(oa.quantity * oa.unit_price), 2), 0) AS "Выручка, ₽",
    CASE WHEN a.is_available = 1 THEN 'Доступна' ELSE 'В архиве' END AS "Статус меню"
FROM appetizers a
LEFT JOIN order_appetizers oa ON oa.appetizer_id = a.appetizer_id
LEFT JOIN event_orders eo ON eo.order_id = oa.order_id AND eo.status != 'Отменён'
WHERE oa.order_id IS NULL OR eo.order_id IS NOT NULL
GROUP BY a.appetizer_id, a.name, a.category, a.price, a.is_available
ORDER BY "Выручка, ₽" DESC, "Порций заказано" DESC;
""".strip()
        rows = db.fetch_all(sql)
        headers = ["Закуска", "Категория", "Цена, ₽", "В заказах", "Порций заказано", "Выручка, ₽", "Статус меню"]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "host_performance":
        sql = """
SELECT
    ho.full_name AS "Ведущий",
    ho.experience_years AS "Стаж (лет)",
    ho.fee AS "Ставка, ₽",
    COUNT(eo.order_id) AS "Всего событий",
    SUM(CASE WHEN eo.status = 'Завершён' THEN 1 ELSE 0 END) AS "Проведено",
    SUM(CASE WHEN eo.status = 'Подтверждён' THEN 1 ELSE 0 END) AS "Запланировано",
    COALESCE(SUM(eo.guests_count), 0) AS "Обслужено гостей",
    ROUND(COUNT(eo.order_id) * ho.fee, 2) AS "Суммарный гонорар, ₽"
FROM hosts ho
LEFT JOIN event_orders eo
  ON eo.host_id = ho.host_id
 AND eo.status != 'Отменён'
GROUP BY ho.host_id, ho.full_name, ho.experience_years, ho.fee
ORDER BY "Суммарный гонорар, ₽" DESC, ho.full_name ASC;
""".strip()
        rows = db.fetch_all(sql)
        headers = [
            "Ведущий", "Стаж (лет)", "Ставка, ₽", "Всего событий",
            "Проведено", "Запланировано", "Обслужено гостей", "Суммарный гонорар, ₽",
        ]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "search_by_music_or_client":
        kw = f"%{params.get('keyword', '').strip()}%"
        sql = """
SELECT
    v.order_id AS "№",
    v.event_date AS "Дата",
    v.event_title AS "Мероприятие",
    v.client_name AS "Заказчик",
    v.hall_name AS "Зал",
    COALESCE(GROUP_CONCAT(DISTINCT mg.name), '—') AS "Жанры",
    COALESCE(mp.preferred_artists, '—') AS "Исполнители",
    COALESCE(mp.unwanted_music, '—') AS "Стоп-лист",
    v.status AS "Статус"
FROM v_order_summary v
LEFT JOIN order_music_preferences mp ON mp.order_id = v.order_id
LEFT JOIN order_music_genres omg ON omg.order_id = v.order_id
LEFT JOIN music_genres mg ON mg.genre_id = omg.genre_id
GROUP BY v.order_id
HAVING v.event_title LIKE ?
    OR v.client_name LIKE ?
    OR v.client_org LIKE ?
    OR COALESCE(mp.preferred_artists, '') LIKE ?
    OR COALESCE(mp.unwanted_music, '') LIKE ?
    OR COALESCE(GROUP_CONCAT(DISTINCT mg.name), '') LIKE ?
ORDER BY v.event_date DESC;
""".strip()
        rows = db.fetch_all(sql, (kw, kw, kw, kw, kw, kw))
        headers = ["№", "Дата", "Мероприятие", "Заказчик", "Зал", "Жанры", "Исполнители", "Стоп-лист", "Статус"]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    if report_key == "upcoming_kitchen_plan":
        d_from = params.get("date_from", "2000-01-01")
        d_to = params.get("date_to", "2099-12-31")
        sql = """
SELECT
    a.category AS "Категория",
    a.name AS "Закуска",
    SUM(oa.quantity) AS "Всего порций",
    ROUND(SUM(oa.quantity * a.weight_grams) / 1000.0, 2) AS "Общий вес, кг",
    ROUND(SUM(oa.quantity * oa.unit_price), 2) AS "Сумма, ₽",
    COUNT(DISTINCT eo.order_id) AS "Мероприятий"
FROM order_appetizers oa
JOIN appetizers a ON a.appetizer_id = oa.appetizer_id
JOIN event_orders eo ON eo.order_id = oa.order_id
WHERE eo.status = 'Подтверждён'
  AND eo.event_date BETWEEN ? AND ?
GROUP BY a.appetizer_id, a.category, a.name
ORDER BY a.category ASC, "Всего порций" DESC;
""".strip()
        rows = db.fetch_all(sql, (d_from, d_to))
        headers = ["Категория", "Закуска", "Всего порций", "Общий вес, кг", "Сумма, ₽", "Мероприятий"]
        return headers, [tuple(r[h] for h in headers) for r in rows], sql

    raise ValueError(f"Неизвестный код отчёта: {report_key}")


def export_table_to_csv(filepath: str, headers: List[str], rows: List[Tuple[Any, ...]]) -> None:
    """Экспортирует табличный отчёт в CSV (UTF-8 с BOM для корректного открытия в Excel)."""
    with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)


def generate_order_sheet_html(details: Dict[str, Any]) -> str:
    """Формирует печатный выходной документ «Итоговая конфигурация заказа» в формате HTML."""
    esc = lambda v: html.escape(str(v or "—"))
    genres_str = ", ".join(g["name"] for g in details.get("genres", [])) or "Не указаны"
    app_rows = ""
    for idx, item in enumerate(details.get("appetizers", []), 1):
        app_rows += (
            f"<tr>"
            f"<td>{idx}</td>"
            f"<td>{esc(item['name'])}</td>"
            f"<td>{esc(item['category'])}</td>"
            f"<td style='text-align:right'>{item['weight_grams']} г</td>"
            f"<td style='text-align:right'>{item['quantity']}</td>"
            f"<td style='text-align:right'>{item['unit_price']:,.2f} ₽</td>"
            f"<td style='text-align:right'><b>{item['subtotal']:,.2f} ₽</b></td>"
            f"</tr>"
        )
    if not app_rows:
        app_rows = "<tr><td colspan='7' style='text-align:center'>Стартовые закуски не выбраны</td></tr>"

    music = details.get("music", {})
    per_guest = details["total_cost"] / max(details["guests_count"], 1)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>Бланк заказа №{details['order_id']} — EventPlanner</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #1f2937; margin: 32px; background: #fff; }}
  .header {{ border-bottom: 2px solid #1e3a5f; padding-bottom: 12px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: baseline; }}
  h1 {{ margin: 0; color: #1e3a5f; font-size: 22px; }}
  .status {{ background: #e0f2fe; color: #0369a1; padding: 4px 12px; border-radius: 12px; font-weight: bold; font-size: 13px; }}
  h2 {{ color: #1e3a5f; font-size: 16px; border-left: 4px solid #c28836; padding-left: 10px; margin-top: 22px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 7px 10px; text-align: left; }}
  th {{ background: #f1f5f9; color: #0f172a; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .card {{ border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px 14px; background: #f8fafc; }}
  .card p {{ margin: 5px 0; font-size: 13px; }}
  .total-box {{ margin-top: 20px; padding: 14px; background: #1e3a5f; color: #fff; border-radius: 6px; display: flex; justify-content: space-between; font-size: 16px; }}
  .footer {{ margin-top: 32px; font-size: 12px; color: #64748b; display: flex; justify-content: space-between; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1>EventPlanner — Лист конфигурации заказа №{details['order_id']}</h1>
      <div style="color:#64748b; font-size:13px;">Оформлен: {esc(details['created_at'])}</div>
    </div>
    <span class="status">{esc(details['status'])}</span>
  </div>

  <div class="grid">
    <div class="card">
      <p><b>Мероприятие:</b> {esc(details['event_title'])}</p>
      <p><b>Дата и время:</b> {esc(details['event_date'])}, {esc(details['start_time'])} – {esc(details['end_time'])}</p>
      <p><b>Количество гостей:</b> {details['guests_count']} чел.</p>
      <p><b>Заказчик:</b> {esc(details['client_name'])} ({esc(details['client_org'])})</p>
      <p><b>Телефон заказчика:</b> {esc(details['client_phone'])}</p>
    </div>
    <div class="card">
      <p><b>Банкетный зал:</b> {esc(details['hall_name'])} (вместимость до {details['hall_capacity']} чел.)</p>
      <p><b>Схема рассадки:</b> {esc(details['layout_name'])} (столов: {details['tables_count']})</p>
      <p><b>Ведущий:</b> {esc(details['host_name'])}</p>
      <p><b>Примечания к заказу:</b> {esc(details.get('notes'))}</p>
    </div>
  </div>

  <h2>1. Стартовые закуски</h2>
  <table>
    <thead>
      <tr><th>№</th><th>Наименование</th><th>Категория</th><th>Выход</th><th>Кол-во</th><th>Цена</th><th>Сумма</th></tr>
    </thead>
    <tbody>{app_rows}</tbody>
  </table>

  <h2>2. Музыкальное оформление</h2>
  <div class="card">
    <p><b>Предпочитаемые жанры:</b> {esc(genres_str)}</p>
    <p><b>Желаемые исполнители:</b> {esc(music.get('preferred_artists'))}</p>
    <p><b>Нежелательная музыка (стоп-лист):</b> {esc(music.get('unwanted_music'))}</p>
    <p><b>Комментарий диджею:</b> {esc(music.get('dj_notes'))}</p>
  </div>

  <h2>3. Финансовый расчёт</h2>
  <table>
    <tbody>
      <tr><td>Аренда банкетного зала ({esc(details['hall_name'])})</td><td style="text-align:right">{details['hall_price']:,.2f} ₽</td></tr>
      <tr><td>Услуги ведущего ({esc(details['host_name'])})</td><td style="text-align:right">{details['host_fee']:,.2f} ₽</td></tr>
      <tr><td>Набор стартовых закусок</td><td style="text-align:right">{details['appetizers_total']:,.2f} ₽</td></tr>
      <tr><td>Средняя стоимость на 1 гостя</td><td style="text-align:right">{per_guest:,.2f} ₽</td></tr>
    </tbody>
  </table>

  <div class="total-box">
    <span>ИТОГО К ОПЛАТЕ:</span>
    <b>{details['total_cost']:,.2f} ₽</b>
  </div>

  <div class="footer">
    <span>Подпись заказчика: ___________________</span>
    <span>Подпись менеджера EventPlanner: ___________________</span>
  </div>
</body>
</html>
"""

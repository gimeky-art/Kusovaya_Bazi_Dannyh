"""
Модуль визуализации данных ИС «EventPlanner» на базе matplotlib.
Формирует 4 аналитические диаграммы по хранимым данным БД.
"""

from matplotlib.figure import Figure
from database import EventPlannerDB


CHART_TYPES = [
    ("revenue_by_hall", "1. Выручка по банкетным залам (столбчатая)"),
    ("genres_share", "2. Популярность музыкальных жанров (круговая)"),
    ("monthly_dynamics", "3. Динамика заказов и гостей по месяцам"),
    ("top_appetizers", "4. ТОП-7 стартовых закусок по выручке"),
]


def build_chart(db: EventPlannerDB, chart_key: str) -> Figure:
    """Строит и возвращает объект matplotlib.figure.Figure для выбранной диаграммы."""
    fig = Figure(figsize=(8.6, 4.9), dpi=100, facecolor="#ffffff")
    ax = fig.add_subplot(111)
    ax.set_facecolor("#f8fafc")

    if chart_key == "revenue_by_hall":
        rows = db.fetch_all(
            """
            SELECT h.name,
                   COALESCE(SUM(v.total_cost), 0) AS total_rev,
                   COUNT(v.order_id) AS cnt
            FROM halls h
            LEFT JOIN v_order_summary v
              ON v.hall_id = h.hall_id AND v.status != 'Отменён'
            GROUP BY h.hall_id, h.name
            ORDER BY total_rev DESC
            """
        )
        names = [r["name"].replace(" «", "\n«") for r in rows]
        values = [r["total_rev"] / 1000.0 for r in rows]
        counts = [r["cnt"] for r in rows]
        colors = ["#1e3a5f", "#2d6a9f", "#c28836", "#4a8c7b", "#64748b"] * 3
        bars = ax.bar(names, values, color=colors[: len(names)], edgecolor="#1e293b", linewidth=0.6)
        ax.set_title("Суммарный оборот по банкетным залам (активные и завершённые заказы)", fontsize=11, fontweight="bold", pad=12)
        ax.set_ylabel("Оборот, тыс. ₽", fontsize=10)
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        for bar, val, cnt in zip(bars, values, counts):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + max(values + [1]) * 0.02,
                f"{val:,.1f} тыс. ₽\n({cnt} зак.)",
                ha="center", va="bottom", fontsize=8.5,
            )
        ax.set_ylim(0, max(values + [10]) * 1.22)

    elif chart_key == "genres_share":
        rows = db.fetch_all(
            """
            SELECT mg.name, COUNT(omg.order_id) AS cnt
            FROM order_music_genres omg
            JOIN music_genres mg ON mg.genre_id = omg.genre_id
            JOIN event_orders eo ON eo.order_id = omg.order_id
            WHERE eo.status != 'Отменён'
            GROUP BY mg.genre_id, mg.name
            ORDER BY cnt DESC
            """
        )
        if not rows:
            ax.text(0.5, 0.5, "Нет данных по музыкальным жанрам", ha="center", va="center", fontsize=12)
            ax.axis("off")
        else:
            labels = [r["name"] for r in rows]
            sizes = [r["cnt"] for r in rows]
            palette = ["#1e3a5f", "#c28836", "#2d6a9f", "#4a8c7b", "#8b5cf6", "#d97706", "#0f766e", "#64748b", "#be123c", "#475569"]
            wedges, texts, autotexts = ax.pie(
                sizes,
                labels=labels,
                autopct="%1.1f%%",
                startangle=130,
                colors=palette[: len(labels)],
                textprops={"fontsize": 8.5},
            )
            for at in autotexts:
                at.set_color("white")
                at.set_fontweight("bold")
            ax.set_title("Распределение выбранных музыкальных жанров в заказах", fontsize=11, fontweight="bold", pad=10)

    elif chart_key == "monthly_dynamics":
        rows = db.fetch_all(
            """
            SELECT substr(event_date, 1, 7) AS ym,
                   COUNT(*) AS orders_cnt,
                   SUM(guests_count) AS guests_sum
            FROM event_orders
            WHERE status != 'Отменён'
            GROUP BY ym
            ORDER BY ym ASC
            """
        )
        if not rows:
            ax.text(0.5, 0.5, "Нет активных заказов для построения графика", ha="center", va="center", fontsize=12)
            ax.axis("off")
        else:
            months = [r["ym"] for r in rows]
            orders_cnt = [r["orders_cnt"] for r in rows]
            guests_sum = [r["guests_sum"] for r in rows]

            bars = ax.bar(months, guests_sum, color="#93c5fd", edgecolor="#1e3a5f", width=0.5, label="Количество гостей")
            ax.set_ylabel("Всего гостей, чел.", color="#1e3a5f", fontsize=10)
            ax.tick_params(axis="y", labelcolor="#1e3a5f")
            ax.grid(axis="y", linestyle="--", alpha=0.45)

            ax2 = ax.twinx()
            ax2.plot(months, orders_cnt, color="#b45309", marker="o", linewidth=2.2, markersize=7, label="Число мероприятий")
            ax2.set_ylabel("Количество мероприятий", color="#b45309", fontsize=10)
            ax2.tick_params(axis="y", labelcolor="#b45309")
            ax2.set_ylim(0, max(orders_cnt + [1]) + 1.5)

            for bar, g in zip(bars, guests_sum):
                ax.text(bar.get_x() + bar.get_width() / 2.0, bar.get_height() + 2, str(g), ha="center", va="bottom", fontsize=8.5)

            ax.set_title("Динамика количества гостей и мероприятий по месяцам", fontsize=11, fontweight="bold", pad=12)
            lines1, labels1 = ax.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=8.5)

    elif chart_key == "top_appetizers":
        rows = db.fetch_all(
            """
            SELECT a.name,
                   ROUND(SUM(oa.quantity * oa.unit_price), 2) AS revenue,
                   SUM(oa.quantity) AS portions
            FROM order_appetizers oa
            JOIN appetizers a ON a.appetizer_id = oa.appetizer_id
            JOIN event_orders eo ON eo.order_id = oa.order_id
            WHERE eo.status != 'Отменён'
            GROUP BY a.appetizer_id, a.name
            ORDER BY revenue DESC
            LIMIT 7
            """
        )
        if not rows:
            ax.text(0.5, 0.5, "Нет данных по заказанным закускам", ha="center", va="center", fontsize=12)
            ax.axis("off")
        else:
            rows = list(reversed(rows))
            names = [r["name"] if len(r["name"]) <= 34 else r["name"][:31] + "..." for r in rows]
            revs = [r["revenue"] / 1000.0 for r in rows]
            portions = [r["portions"] for r in rows]
            bars = ax.barh(names, revs, color="#2d6a9f", edgecolor="#1e3a5f", height=0.6)
            ax.set_xlabel("Выручка, тыс. ₽", fontsize=10)
            ax.set_title("ТОП-7 стартовых закусок по суммарной выручке", fontsize=11, fontweight="bold", pad=12)
            ax.grid(axis="x", linestyle="--", alpha=0.5)
            max_v = max(revs + [1])
            for bar, val, port in zip(bars, revs, portions):
                ax.text(
                    bar.get_width() + max_v * 0.02,
                    bar.get_y() + bar.get_height() / 2.0,
                    f"{val:,.1f} тыс. ₽ ({port} порц.)",
                    va="center", fontsize=8.5,
                )
            ax.set_xlim(0, max_v * 1.32)

    fig.tight_layout()
    return fig

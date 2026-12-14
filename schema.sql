-- ============================================================================
-- База данных информационной системы «EventPlanner»
-- Тема 6: Заказ праздничного вечера
-- СУБД: SQLite 3 (схема приведена к НФБК / BCNF)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- 1. Заказчики (клиенты)
CREATE TABLE IF NOT EXISTS clients (
    client_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT    NOT NULL CHECK (length(trim(full_name)) >= 2),
    phone         TEXT    NOT NULL UNIQUE CHECK (length(trim(phone)) >= 7),
    email         TEXT,
    organization  TEXT
);

-- 2. Банкетные залы
CREATE TABLE IF NOT EXISTS halls (
    hall_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE CHECK (length(trim(name)) >= 2),
    address       TEXT    NOT NULL,
    max_capacity  INTEGER NOT NULL CHECK (max_capacity > 0),
    base_price    REAL    NOT NULL CHECK (base_price >= 0),
    description   TEXT,
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 3. Справочник стандартных схем рассадки столов
CREATE TABLE IF NOT EXISTS seating_layouts (
    layout_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE CHECK (length(trim(name)) >= 2),
    description   TEXT
);

-- 4. Допустимые варианты рассадки в конкретном зале с ограничениями
CREATE TABLE IF NOT EXISTS hall_layouts (
    hall_layout_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hall_id        INTEGER NOT NULL REFERENCES halls(hall_id) ON DELETE CASCADE,
    layout_id      INTEGER NOT NULL REFERENCES seating_layouts(layout_id) ON DELETE RESTRICT,
    min_guests     INTEGER NOT NULL CHECK (min_guests > 0),
    max_guests     INTEGER NOT NULL CHECK (max_guests >= min_guests),
    tables_count   INTEGER NOT NULL CHECK (tables_count > 0),
    UNIQUE (hall_id, layout_id)
);

-- 5. Ведущие мероприятий
CREATE TABLE IF NOT EXISTS hosts (
    host_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name        TEXT    NOT NULL CHECK (length(trim(full_name)) >= 2),
    phone            TEXT    NOT NULL UNIQUE CHECK (length(trim(phone)) >= 7),
    experience_years INTEGER NOT NULL DEFAULT 0 CHECK (experience_years >= 0),
    fee              REAL    NOT NULL CHECK (fee >= 0),
    specialization   TEXT,
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 6. Меню стартовых закусок
CREATE TABLE IF NOT EXISTS appetizers (
    appetizer_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE CHECK (length(trim(name)) >= 2),
    category      TEXT    NOT NULL CHECK (category IN (
                      'Холодные закуски', 'Канапе и брускетты',
                      'Салаты', 'Горячие закуски', 'Нарезки и плато'
                  )),
    weight_grams  INTEGER NOT NULL CHECK (weight_grams > 0),
    price         REAL    NOT NULL CHECK (price > 0),
    is_available  INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1))
);

-- 7. Справочник музыкальных жанров
CREATE TABLE IF NOT EXISTS music_genres (
    genre_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE CHECK (length(trim(name)) >= 2)
);

-- 8. Заказы праздничных вечеров
CREATE TABLE IF NOT EXISTS event_orders (
    order_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id      INTEGER NOT NULL REFERENCES clients(client_id) ON DELETE RESTRICT,
    hall_id        INTEGER NOT NULL REFERENCES halls(hall_id) ON DELETE RESTRICT,
    hall_layout_id INTEGER NOT NULL REFERENCES hall_layouts(hall_layout_id) ON DELETE RESTRICT,
    host_id        INTEGER NOT NULL REFERENCES hosts(host_id) ON DELETE RESTRICT,
    event_title    TEXT    NOT NULL CHECK (length(trim(event_title)) >= 2),
    event_date     TEXT    NOT NULL CHECK (event_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    start_time     TEXT    NOT NULL CHECK (start_time GLOB '[0-9][0-9]:[0-9][0-9]'),
    end_time       TEXT    NOT NULL CHECK (end_time GLOB '[0-9][0-9]:[0-9][0-9]'),
    guests_count   INTEGER NOT NULL CHECK (guests_count > 0),
    status         TEXT    NOT NULL DEFAULT 'Подтверждён'
                   CHECK (status IN ('Подтверждён', 'Завершён', 'Отменён')),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    notes          TEXT,
    CHECK (end_time > start_time)
);

-- 9. Выбранные стартовые закуски в заказе (связь M:N)
CREATE TABLE IF NOT EXISTS order_appetizers (
    order_id      INTEGER NOT NULL REFERENCES event_orders(order_id) ON DELETE CASCADE,
    appetizer_id  INTEGER NOT NULL REFERENCES appetizers(appetizer_id) ON DELETE RESTRICT,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_price    REAL    NOT NULL CHECK (unit_price > 0),
    PRIMARY KEY (order_id, appetizer_id)
);

-- 10. Музыкальные предпочтения по заказу (связь 1:1)
CREATE TABLE IF NOT EXISTS order_music_preferences (
    order_id          INTEGER PRIMARY KEY REFERENCES event_orders(order_id) ON DELETE CASCADE,
    preferred_artists TEXT,
    unwanted_music    TEXT,
    dj_notes          TEXT
);

-- 11. Выбранные музыкальные жанры в заказе (связь M:N)
CREATE TABLE IF NOT EXISTS order_music_genres (
    order_id      INTEGER NOT NULL REFERENCES event_orders(order_id) ON DELETE CASCADE,
    genre_id      INTEGER NOT NULL REFERENCES music_genres(genre_id) ON DELETE RESTRICT,
    PRIMARY KEY (order_id, genre_id)
);

-- ============================================================================
-- ИНДЕКСЫ ДЛЯ УСКОРЕНИЯ ПОИСКА И ПРОВЕРКИ ПЕРЕСЕЧЕНИЙ
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_orders_date       ON event_orders(event_date);
CREATE INDEX IF NOT EXISTS idx_orders_hall_date  ON event_orders(hall_id, event_date, status);
CREATE INDEX IF NOT EXISTS idx_orders_host_date  ON event_orders(host_id, event_date, status);
CREATE INDEX IF NOT EXISTS idx_orders_client     ON event_orders(client_id);
CREATE INDEX IF NOT EXISTS idx_hall_layouts_hall ON hall_layouts(hall_id);
CREATE INDEX IF NOT EXISTS idx_appetizers_cat    ON appetizers(category, is_available);

-- ============================================================================
-- ПРЕДСТАВЛЕНИЕ (VIEW): Сводная стоимость и детализация заказов
-- ============================================================================
CREATE VIEW IF NOT EXISTS v_order_summary AS
SELECT
    o.order_id,
    o.event_title,
    o.event_date,
    o.start_time,
    o.end_time,
    o.guests_count,
    o.status,
    o.created_at,
    c.client_id,
    c.full_name AS client_name,
    c.phone AS client_phone,
    COALESCE(c.organization, 'Частное лицо') AS client_org,
    h.hall_id,
    h.name AS hall_name,
    h.max_capacity AS hall_capacity,
    h.base_price AS hall_price,
    sl.name AS layout_name,
    hl.tables_count,
    ho.host_id,
    ho.full_name AS host_name,
    ho.fee AS host_fee,
    COALESCE((
        SELECT ROUND(SUM(oa.quantity * oa.unit_price), 2)
        FROM order_appetizers oa
        WHERE oa.order_id = o.order_id
    ), 0.0) AS appetizers_total,
    ROUND(
        h.base_price + ho.fee + COALESCE((
            SELECT SUM(oa.quantity * oa.unit_price)
            FROM order_appetizers oa
            WHERE oa.order_id = o.order_id
        ), 0.0), 2
    ) AS total_cost
FROM event_orders o
JOIN clients c          ON c.client_id = o.client_id
JOIN halls h            ON h.hall_id = o.hall_id
JOIN hall_layouts hl    ON hl.hall_layout_id = o.hall_layout_id
JOIN seating_layouts sl ON sl.layout_id = hl.layout_id
JOIN hosts ho           ON ho.host_id = o.host_id;

-- ============================================================================
-- ТРИГГЕРЫ КОНТРОЛЯ БИЗНЕС-ПРАВИЛ И ЦЕЛОСТНОСТИ БД
-- ============================================================================

-- Т1. Максимальное число гостей в схеме рассадки не может превышать вместимость зала
CREATE TRIGGER IF NOT EXISTS trg_hall_layout_capacity_ins
BEFORE INSERT ON hall_layouts
FOR EACH ROW
WHEN NEW.max_guests > (SELECT max_capacity FROM halls WHERE hall_id = NEW.hall_id)
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: максимум гостей для схемы рассадки превышает вместимость зала.');
END;

CREATE TRIGGER IF NOT EXISTS trg_hall_layout_capacity_upd
BEFORE UPDATE ON hall_layouts
FOR EACH ROW
WHEN NEW.max_guests > (SELECT max_capacity FROM halls WHERE hall_id = NEW.hall_id)
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: максимум гостей для схемы рассадки превышает вместимость зала.');
END;

-- Т2. Запрет оформления нового заказа на прошедшую дату
CREATE TRIGGER IF NOT EXISTS trg_order_no_past_date_ins
BEFORE INSERT ON event_orders
FOR EACH ROW
WHEN NEW.status != 'Завершён' AND NEW.event_date < date('now', 'localtime')
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: прошедшие даты недоступны для оформления заказа.');
END;

CREATE TRIGGER IF NOT EXISTS trg_order_no_past_date_upd
BEFORE UPDATE OF event_date, status ON event_orders
FOR EACH ROW
WHEN NEW.status = 'Подтверждён' AND NEW.event_date < date('now', 'localtime')
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: нельзя подтвердить мероприятие на прошедшую дату.');
END;

-- Т3. Проверка вместимости зала и соответствия выбранной схемы рассадки
CREATE TRIGGER IF NOT EXISTS trg_order_capacity_layout_ins
BEFORE INSERT ON event_orders
FOR EACH ROW
BEGIN
    SELECT CASE
        WHEN NEW.guests_count > (SELECT max_capacity FROM halls WHERE hall_id = NEW.hall_id)
        THEN RAISE(ABORT, 'Ошибка: количество гостей превышает максимальную вместимость выбранного зала.')
    END;
    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1 FROM hall_layouts
            WHERE hall_layout_id = NEW.hall_layout_id AND hall_id = NEW.hall_id
        )
        THEN RAISE(ABORT, 'Ошибка: выбранная схема рассадки не относится к указанному залу.')
    END;
    SELECT CASE
        WHEN NEW.guests_count < (SELECT min_guests FROM hall_layouts WHERE hall_layout_id = NEW.hall_layout_id)
          OR NEW.guests_count > (SELECT max_guests FROM hall_layouts WHERE hall_layout_id = NEW.hall_layout_id)
        THEN RAISE(ABORT, 'Ошибка: количество гостей не соответствует ограничениям выбранной схемы рассадки.')
    END;
END;

CREATE TRIGGER IF NOT EXISTS trg_order_capacity_layout_upd
BEFORE UPDATE ON event_orders
FOR EACH ROW
BEGIN
    SELECT CASE
        WHEN NEW.guests_count > (SELECT max_capacity FROM halls WHERE hall_id = NEW.hall_id)
        THEN RAISE(ABORT, 'Ошибка: количество гостей превышает максимальную вместимость выбранного зала.')
    END;
    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1 FROM hall_layouts
            WHERE hall_layout_id = NEW.hall_layout_id AND hall_id = NEW.hall_id
        )
        THEN RAISE(ABORT, 'Ошибка: выбранная схема рассадки не относится к указанному залу.')
    END;
    SELECT CASE
        WHEN NEW.guests_count < (SELECT min_guests FROM hall_layouts WHERE hall_layout_id = NEW.hall_layout_id)
          OR NEW.guests_count > (SELECT max_guests FROM hall_layouts WHERE hall_layout_id = NEW.hall_layout_id)
        THEN RAISE(ABORT, 'Ошибка: количество гостей не соответствует ограничениям выбранной схемы рассадки.')
    END;
END;

-- Т4. Запрет пересечения бронирований одного зала по дате и времени
CREATE TRIGGER IF NOT EXISTS trg_order_hall_overlap_ins
BEFORE INSERT ON event_orders
FOR EACH ROW
WHEN NEW.status != 'Отменён' AND EXISTS (
    SELECT 1 FROM event_orders eo
    WHERE eo.hall_id = NEW.hall_id
      AND eo.event_date = NEW.event_date
      AND eo.status != 'Отменён'
      AND NEW.start_time < eo.end_time
      AND NEW.end_time > eo.start_time
)
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: выбранный зал уже занят в указанный интервал времени.');
END;

CREATE TRIGGER IF NOT EXISTS trg_order_hall_overlap_upd
BEFORE UPDATE ON event_orders
FOR EACH ROW
WHEN NEW.status != 'Отменён' AND EXISTS (
    SELECT 1 FROM event_orders eo
    WHERE eo.hall_id = NEW.hall_id
      AND eo.event_date = NEW.event_date
      AND eo.status != 'Отменён'
      AND eo.order_id != NEW.order_id
      AND NEW.start_time < eo.end_time
      AND NEW.end_time > eo.start_time
)
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: выбранный зал уже занят в указанный интервал времени.');
END;

-- Т5. Запрет одновременного ведения двух мероприятий одним ведущим
CREATE TRIGGER IF NOT EXISTS trg_order_host_overlap_ins
BEFORE INSERT ON event_orders
FOR EACH ROW
WHEN NEW.status != 'Отменён' AND EXISTS (
    SELECT 1 FROM event_orders eo
    WHERE eo.host_id = NEW.host_id
      AND eo.event_date = NEW.event_date
      AND eo.status != 'Отменён'
      AND NEW.start_time < eo.end_time
      AND NEW.end_time > eo.start_time
)
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: выбранный ведущий уже занят на другом мероприятии в это время.');
END;

CREATE TRIGGER IF NOT EXISTS trg_order_host_overlap_upd
BEFORE UPDATE ON event_orders
FOR EACH ROW
WHEN NEW.status != 'Отменён' AND EXISTS (
    SELECT 1 FROM event_orders eo
    WHERE eo.host_id = NEW.host_id
      AND eo.event_date = NEW.event_date
      AND eo.status != 'Отменён'
      AND eo.order_id != NEW.order_id
      AND NEW.start_time < eo.end_time
      AND NEW.end_time > eo.start_time
)
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: выбранный ведущий уже занят на другом мероприятии в это время.');
END;

-- Т6. Закуски можно добавлять только из доступных позиций меню
CREATE TRIGGER IF NOT EXISTS trg_order_appetizer_available_ins
BEFORE INSERT ON order_appetizers
FOR EACH ROW
WHEN (SELECT is_available FROM appetizers WHERE appetizer_id = NEW.appetizer_id) = 0
BEGIN
    SELECT RAISE(ABORT, 'Ошибка: выбранная закуска в данный момент недоступна в меню.');
END;

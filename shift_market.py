"""Geography and one-time migrations for existing SHIFT databases."""
ALL_CITIES = "Весь Казахстан"
REMOTE = "Удалённо"
CENTERS = (
    "Астана", "Алматы", "Шымкент", "Актау", "Актобе", "Атырау", "Жезказган",
    "Караганда", "Кокшетау", "Конаев", "Костанай", "Кызылорда", "Павлодар",
    "Петропавловск", "Семей", "Талдыкорган", "Тараз", "Туркестан", "Уральск",
    "Усть-Каменогорск",
)
CITIES = CENTERS + (
    "Абай", "Аксу", "Алатау", "Арыс", "Байконур", "Балхаш", "Бурабай", "Жанаозен",
    "Жаркент", "Каскелен", "Кентау", "Косшы", "Лисаковск", "Риддер", "Рудный",
    "Сарыагаш", "Сатпаев", "Степногорск", "Талгар", "Темиртау", "Щучинск", "Экибастуз",
)


def normalize_city(city):
    text = " ".join(city.split())
    for name in (*CITIES, ALL_CITIES, REMOTE):
        if name.casefold() == text.casefold():
            return name
    return text


def migrate_market(conn):
    # The transaction also protects concurrent starts of different copies of the app.
    if conn.execute("PRAGMA user_version").fetchone()[0] >= 3:
        return
    conn.execute("ALTER TABLE shifts_catalog ADD COLUMN city TEXT NOT NULL DEFAULT 'Астана'")
    conn.execute("ALTER TABLE shifts_catalog ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
    conn.execute("ALTER TABLE shifts_catalog ADD COLUMN logo BLOB")
    conn.execute("ALTER TABLE schedule_items ADD COLUMN shift_id INTEGER")
    conn.execute("ALTER TABLE schedule_items ADD COLUMN pay INTEGER NOT NULL DEFAULT 0")
    conn.execute("ALTER TABLE users ADD COLUMN search_city TEXT")
    conn.execute("""CREATE TABLE favorites (
        user_email TEXT REFERENCES users(email) ON DELETE CASCADE,
        shift_id INTEGER REFERENCES shifts_catalog(id) ON DELETE CASCADE,
        PRIMARY KEY (user_email, shift_id)
    )""")
    demo_keys = ("48291", "98412055", "IDp92k1", "99104312", "99520184",
                 "99610877", "77120", "IDq44m9", "IDr18z3", "97110293")
    conn.executemany("UPDATE shifts_catalog SET is_demo=1 WHERE source_url LIKE ?",
                     [("%" + key + "%",) for key in demo_keys])
    conn.execute("UPDATE shifts_catalog SET city=? WHERE source_url LIKE '%/99610877'", (REMOTE,))
    # Local examples have no invented phone numbers or application links.
    samples = [
        ("Ассистент на мероприятии", "Orbit Events", "Events и клубы", 7200, "15:00 - 19:00",
         "Подготовка зала, регистрация гостей и помощь организаторам.", 4, 3, 2),
        ("Бариста", "Kün Coffee", "HoReCa", 6800, "14:00 - 18:00",
         "Приготовление напитков и работа с гостями. Есть обучение.", 4, 2, 2),
        ("Консультант магазина", "Forma", "Retail и промо", 7500, "15:00 - 19:00",
         "Помощь покупателям и выкладка товаров в торговом зале.", 3, 2, 3),
        ("Курьер", "Jol Express", "Доставка", 8000, "14:30 - 18:30",
         "Доставка небольших заказов по выбранному району.", 5, 3, 2),
    ]
    records = [(city, samples[i % len(samples)]) for i, city in enumerate(CENTERS[1:])]
    records.append((REMOTE, ("Специалист чата поддержки", "Qalam", "IT и дизайн", 5800,
                             "15:00 - 18:00", "Помощь пользователям онлайн-платформы в чате.", 4, 2, 3)))
    for city, (title, company, category, pay, hours, description, flex, load, relevance) in records:
        conn.execute("""INSERT INTO shifts_catalog (
            title, company, category, salary_num, salary_text, time_window, description,
            flexibility, load_level, relevance, city, day_hint, platform, is_demo,
            source_url, contact_person, contact_phone, banner_file
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Пн–Сб', 'SHIFT', 1, '', '', '', '')""",
                     (title, company, category, pay, f"{pay:,} ₸".replace(",", " "), hours,
                      description, flex, load, relevance, city))
    conn.execute("PRAGMA user_version = 3")


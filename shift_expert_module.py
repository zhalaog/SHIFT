# =====================================================================
# SHIFT: Модуль экспертной оценки, ИИ-анализа и работы с БД (Backend)
# SHIFT. Учебная версия.
# Учебный агрегатор hh.kz / OLX.kz / Kaspi.kz
# =====================================================================

import sqlite3
from contextlib import closing
import hashlib
import secrets
import re
import os
import csv
import html
import ssl
import time
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from shift_market import ALL_CITIES, REMOTE, migrate_market, normalize_city
from shift_schedule import DAYS, TIME_ERROR, WeekPlan, format_time, parse_days, parse_time

DB_NAME = "shift_expert.db"


class ExpertSystemBackend:
    def __init__(self, db_path=DB_NAME):
        self.db_path = db_path
        self.recovery_codes = {}
        self.init_database()

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def hash_password(password: str, salt: str = None) -> tuple[str, str]:
        if salt is None:
            salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            100_000
        ).hex()
        return digest, salt

    @staticmethod
    def validate_email(email: str) -> bool:
        pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        return bool(re.match(pattern, email.strip()))

    def init_database(self):
        conn = self._get_conn()
        cursor = conn.cursor()

        # 1. Таблица пользователей (с расширенным резюме в стиле HeadHunter)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                group_name TEXT DEFAULT 'ДЕМО',
                specialty TEXT DEFAULT 'Информационные системы',
                desired_position TEXT DEFAULT 'Junior Web-дизайнер / Гибкая подработка',
                desired_salary TEXT DEFAULT 'от 6 000 тг/смена',
                city TEXT DEFAULT 'Астана',
                about_me TEXT DEFAULT 'Студент 3 курса специальности Информационные системы (ДЕМО). Ищу гибкие смены без ущерба для учёбы.',
                skills TEXT DEFAULT 'Python, PySide6, SQLite, Веб-дизайн, Figma, Курьерская логистика',
                free_window TEXT DEFAULT '14:00 - 20:00',
                job_search_status TEXT DEFAULT 'Активно ищу подработку',
                rating REAL DEFAULT 4.9,
                role TEXT DEFAULT 'student',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. Таблица расписания с поддержкой 3 категорий вкладок:
        #    'Учёба' (все дни учёбы), 'Свободно' (окна для работы), 'Отдых' (дни отдыха и досуга)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schedule_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                day_of_week TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                activity_type TEXT NOT NULL,
                title TEXT NOT NULL,
                details TEXT
            )
        """)

        # 3. Таблица вакансий/смен с площадками (hh.kz, OLX.kz, Kaspi.kz), ссылкой, контактами и баннером
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shifts_catalog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                category TEXT NOT NULL,
                platform TEXT NOT NULL,
                source_url TEXT NOT NULL,
                contact_person TEXT NOT NULL,
                contact_phone TEXT NOT NULL,
                salary_num INTEGER NOT NULL,
                salary_text TEXT NOT NULL,
                time_window TEXT NOT NULL,
                day_hint TEXT NOT NULL,
                flexibility INTEGER CHECK(flexibility >= 1 AND flexibility <= 5),
                load_level INTEGER CHECK(load_level >= 1 AND load_level <= 5),
                relevance INTEGER CHECK(relevance >= 1 AND relevance <= 5),
                banner_file TEXT NOT NULL,
                description TEXT
            )
        """)

        # 4. Таблица альтернатив для многокритериальной оценки (WSM)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alternatives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT
            )
        """)

        # 5. Таблица критериев с весами
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS criteria (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                weight REAL NOT NULL
            )
        """)

        # 6. Таблица оценок экспертов
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS expert_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expert_name TEXT NOT NULL,
                alternative_id INTEGER,
                criteria_id INTEGER,
                score INTEGER CHECK(score >= 1 AND score <= 5),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(alternative_id) REFERENCES alternatives(id) ON DELETE CASCADE,
                FOREIGN KEY(criteria_id) REFERENCES criteria(id) ON DELETE CASCADE
            )
        """)

        # 7. Таблица истории действий пользователя
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS action_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                action_type TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # Мягкая миграция колонки role для уже существующих баз данных
        cursor.execute("PRAGMA table_info(users)")
        cols = [col[1] for col in cursor.fetchall()]
        if "role" not in cols:
            cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'student'")

        conn.commit()

        # Данные демовхода создаются один раз при первом запуске.
        admin_email = "local-admin@shift.invalid"
        cursor.execute("SELECT id FROM users WHERE email = ?", (admin_email,))
        admin_row = cursor.fetchone()
        if not admin_row:
            admin_hash, admin_salt = self.hash_password(os.environ.get("SHIFT_ADMIN_PASSWORD") or secrets.token_urlsafe(32))
            cursor.execute("""
                INSERT INTO users (
                    full_name, email, password_hash, salt, group_name, specialty,
                    desired_position, desired_salary, city, about_me, skills, free_window, job_search_status, rating, role
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "Демо Студент (Администратор)",
                admin_email,
                admin_hash,
                admin_salt,
                "ADMIN",
                "Администрирование системы SHIFT",
                "Главный администратор платформы",
                "—",
                "Астана",
                "Учётная запись администратора системы SHIFT. Полный доступ к управлению каталогом вакансий, пользователями и мониторингу.",
                "Администрирование, Модерация, Аналитика, SQLite, PySide6",
                "09:00 - 22:00",
                "Администратор системы",
                5.0,
                "admin"
            ))
        else:
            cursor.execute(
                "UPDATE users SET role = 'admin' WHERE email = ?", (admin_email,)
            )
        conn.commit()

        conn.execute("BEGIN IMMEDIATE")
        # --- Предзаполнение пользователей ---
        # Earlier databases can contain registered students but lack the demo account.
        initial_setup = cursor.execute("PRAGMA user_version").fetchone()[0] < 2
        empty_catalog = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        if initial_setup and not cursor.execute(
            "SELECT 1 FROM users WHERE email = ?", ("demo@shift.invalid",)
        ).fetchone():
            pw_hash, salt = self.hash_password(secrets.token_urlsafe(32))
            cursor.execute("""
                INSERT INTO users (
                    full_name, email, password_hash, salt, group_name, specialty,
                    desired_position, desired_salary, city, about_me, skills, free_window, job_search_status, rating
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "Демо Студент",
                "demo@shift.invalid",
                pw_hash,
                salt,
                "ДЕМО",
                "Информационные системы",
                "Junior Web-дизайнер / Велокурьер / HoReCa",
                "от 6 500 тг/смена",
                "Астана",
                "Студент специальности «Информационные системы» (ДЕМО). Разрабатываю интерфейсы в Figma и приложения на Python. Ищу гибкие вечерние и выходные смены.",
                "Python, PySide6, SQLite, Веб-дизайн, Figma, Велокурьер, HoReCa",
                "14:00 - 20:00",
                "Активно ищу подработку",
                4.9
            ))
        if initial_setup and empty_catalog:
            pw_hash2, salt2 = self.hash_password(secrets.token_urlsafe(32))
            cursor.execute("""
                INSERT INTO users (
                    full_name, email, password_hash, salt, group_name, specialty,
                    desired_position, desired_salary, city, about_me, skills, free_window, job_search_status, rating
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "Пример Студент",
                "sample@shift.invalid",
                pw_hash2,
                salt2,
                "ДЕМО",
                "Информационные системы",
                "Frontend-разработчик / Бариста выходного дня",
                "от 6 000 тг/смена",
                "Астана",
                "Студент группы ДЕМО, специализируюсь на Frontend-разработке и UI/UX. Ищу подработку в свободные от пар окна.",
                "Python, PySide6, UI/UX, HTML/CSS, SQL",
                "14:30 - 20:30",
                "Рассматриваю предложения",
                4.9
            ))

        if initial_setup:
            cursor.execute("PRAGMA user_version = 2")

        # --- Предзаполнение расписания по 3 подвкладкам ('Учёба', 'Свободно', 'Отдых') ---
        cursor.execute("SELECT COUNT(*) FROM schedule_items")
        if cursor.fetchone()[0] == 0 and initial_setup:
            default_schedule = [
                # Подвкладка 1: Учёба (все дни учёбы)
                ("demo@shift.invalid", "Понедельник", "09:00 - 12:50", "Учёба", "Системный анализ и проектирование ИС", "Корпус А, ауд. 305 (Лекция + Практика)"),
                ("demo@shift.invalid", "Вторник", "10:00 - 13:50", "Учёба", "Базы данных и SQL / Веб-дизайн", "Корпус Б, ауд. 210"),
                ("demo@shift.invalid", "Среда", "09:00 - 12:50", "Учёба", "Алгоритмы и структуры данных", "Корпус А, ауд. 402"),
                ("demo@shift.invalid", "Четверг", "11:00 - 14:50", "Учёба", "Технологическое предпринимательство", "Корпус В, ауд. 114"),
                ("demo@shift.invalid", "Пятница", "09:00 - 12:50", "Учёба", "Разработка GUI на Python (PySide6)", "Корпус Б, ауд. 308"),

                # Подвкладка 2: Свободно (свободное время для работы, под которое ИИ ищет смены)
                ("demo@shift.invalid", "Понедельник", "14:00 - 20:00", "Свободно", "Окно для вечерней смены (6 ч)", "Подходит для курьера, HoReCa или удалённого IT"),
                ("demo@shift.invalid", "Вторник", "15:00 - 20:00", "Свободно", "Свободный слот после пар (5 ч)", "Район Левый берег / Есиль"),
                ("demo@shift.invalid", "Среда", "14:00 - 19:00", "Свободно", "Свободное окно (5 ч)", "Подработка без перегрузки"),
                ("demo@shift.invalid", "Пятница", "14:00 - 21:00", "Свободно", "Пятничный вечерний слот (7 ч)", "Повышенный спрос в HoReCa и доставке"),
                ("demo@shift.invalid", "Суббота", "11:00 - 19:00", "Свободно", "Полный выходной рабочий слот (8 ч)", "Идеально для стажировки или бариста"),

                # Подвкладка 3: Отдых (дни отдыха и досуга)
                ("demo@shift.invalid", "Четверг", "18:00 - 22:00", "Отдых", "Вечерний досуг / Компьютерный клуб (CS2)", "Восстановление после насыщенного дня"),
                ("demo@shift.invalid", "Суббота", "19:30 - 23:00", "Отдых", "Прогулка / Встреча с друзьями", "Без рабочих смен"),
                ("demo@shift.invalid", "Воскресенье", "Весь день", "Отдых", "Полный день отдыха, спорт и подготовка к неделе", "Защита от выгорания — ИИ не ставит смены")
            ]
            cursor.executemany("""
                INSERT INTO schedule_items (user_email, day_of_week, time_slot, activity_type, title, details)
                VALUES (?, ?, ?, ?, ?, ?)
            """, default_schedule)

        # --- Предзаполнение богатого каталога смен с hh.kz, OLX.kz, Kaspi.kz (включая HoReCa, IT, Доставку, Retail, Events) ---
        cursor.execute("SELECT COUNT(*) FROM shifts_catalog")
        seeded_jobs = cursor.fetchone()[0] == 0 and initial_setup
        if seeded_jobs:
            seed_start = cursor.execute("SELECT COALESCE((SELECT seq FROM sqlite_sequence WHERE name='shifts_catalog'),0)+1").fetchone()[0]
            default_shifts = [
                (
                    "Велокурьер (свободные слоты от 4 часов)",
                    "Яндекс.Еда / Wolt Партнёр",
                    "Доставка",
                    "Kaspi.kz (Работа)",
                    "",
                    "",
                    "",
                    7000,
                    "7 000 тг/смена",
                    "14:00 - 18:00",
                    "Понедельник, Среда, Пятница",
                    5, 2, 2,
                    "banner_delivery.png",
                    "Ежедневные выплаты на карту Kaspi Gold. Можно брать короткие слоты в районе Есиль и Нура сразу после пар."
                ),
                (
                    "Бариста выходного и вечернего дня (HoReCa)",
                    "Coffee Boom (ТРЦ Хан Шатыр)",
                    "HoReCa",
                    "hh.kz",
                    "",
                    "",
                    "",
                    6500,
                    "6 500 тг/смена + чаевые",
                    "15:00 - 20:00",
                    "Вторник, Пятница, Суббота",
                    4, 3, 2,
                    "banner_horeca.png",
                    "Обучение латте-арту с нуля за 2 дня. Гибкая стыковка с расписанием университета, бесплатное питание на смене."
                ),
                (
                    "Официант / Раннер на вечерние банкеты (HoReCa)",
                    "Ресторан Line Brew Astana",
                    "HoReCa",
                    "OLX.kz",
                    "",
                    "",
                    "",
                    8500,
                    "8 500 тг/смена + % от стола",
                    "16:00 - 21:00",
                    "Пятница, Суббота",
                    4, 3, 1,
                    "banner_horeca.png",
                    "Подработка в вечернее время и выходные дни для студентов. Развозка персонала после 21:00 за счёт заведения."
                ),
                (
                    "Хостес / Администратор зала в лаунж-кафе (HoReCa)",
                    "Marrone Rosso Astana",
                    "HoReCa",
                    "hh.kz",
                    "",
                    "",
                    "",
                    6000,
                    "6 000 тг/смена",
                    "14:30 - 19:30",
                    "Понедельник, Среда, Суббота",
                    4, 2, 2,
                    "banner_horeca.png",
                    "Встреча гостей, бронирование столиков, контроль посадки. Спокойная смена без тяжёлой физической нагрузки."
                ),
                (
                    "Junior Web-дизайнер (Figma / UI-лендинги)",
                    "IT-студия AstanaDigital",
                    "IT и дизайн",
                    "hh.kz",
                    "",
                    "",
                    "",
                    9000,
                    "9 000 тг/смена",
                    "14:30 - 18:30",
                    "Понедельник, Вторник, Четверг",
                    5, 2, 5,
                    "banner_it.png",
                    "Отрисовка прототипов и адаптивных макетов в Figma. Идеально для студентов направления «Информационные системы»."
                ),
                (
                    "Тестировщик веб-приложений (QA-стажёр)",
                    "KazTech Lab (Astana Hub)",
                    "IT и дизайн",
                    "hh.kz",
                    "",
                    "",
                    "",
                    8000,
                    "8 000 тг/смена",
                    "15:00 - 19:00",
                    "Вторник, Среда, Пятница",
                    5, 2, 5,
                    "banner_it.png",
                    "Ручное тестирование интерфейсов, составление баг-репортов. Гибридный формат в Astana Hub или удалённо."
                ),
                (
                    "Сборщик онлайн-заказов (Kaspi Магазин / Супермаркет)",
                    "Magnum / Kaspi Express",
                    "Retail и промо",
                    "Kaspi.kz (Работа)",
                    "",
                    "",
                    "",
                    6200,
                    "6 200 тг/смена",
                    "14:00 - 18:00",
                    "Понедельник, Среда, Суббота",
                    4, 3, 2,
                    "banner_retail.png",
                    "Сборка заказов по приложению в супермаркете рядом с домом. Оплата дважды в неделю на Kaspi."
                ),
                (
                    "Промоутер-консультант брендовой техники",
                    "Technodom / Sulpak (ТРЦ Mega Silk Way)",
                    "Retail и промо",
                    "OLX.kz",
                    "",
                    "",
                    "",
                    7500,
                    "7 500 тг/смена",
                    "12:00 - 18:00",
                    "Суббота",
                    4, 2, 3,
                    "banner_retail.png",
                    "Консультация покупателей по ноутбукам и смартфонам в выходные дни. Отличная коммуникативная практика."
                ),
                (
                    "Администратор киберспортивного клуба (вечерняя смена)",
                    "CyberArena Astana",
                    "Events и клубы",
                    "OLX.kz",
                    "",
                    "",
                    "",
                    6500,
                    "6 500 тг/смена",
                    "15:00 - 20:00",
                    "Пятница, Суббота",
                    4, 2, 3,
                    "banner_events.png",
                    "Встреча игроков, запуск турнирных лобби CS2, контроль оборудования и кассы."
                ),
                (
                    "Оператор ночного колл-центра (жёсткий график)",
                    "TeleService KZ",
                    "Events и клубы",
                    "hh.kz",
                    "",
                    "",
                    "",
                    4500,
                    "4 500 тг/смена",
                    "18:00 - 23:30",
                    "Ежедневно",
                    1, 5, 1,
                    "banner_events.png",
                    "Входящая линия поддержки, строгий скрипт и обязательная отработка 5 дней подряд (высокая утомляемость)."
                )
            ]
            cursor.executemany("""
                INSERT INTO shifts_catalog (
                    title, company, category, platform, source_url,
                    contact_person, contact_phone, salary_num, salary_text,
                    time_window, day_hint, flexibility, load_level, relevance,
                    banner_file, description
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, default_shifts)

        migrate_market(conn)
        if initial_setup and seeded_jobs:
            conn.execute("UPDATE shifts_catalog SET is_demo=1 WHERE id BETWEEN ? AND ?", (seed_start, seed_start+9))
            conn.execute("UPDATE shifts_catalog SET city=? WHERE id=?", (REMOTE, seed_start+5))
        conn.execute("""CREATE TABLE IF NOT EXISTS live_jobs (
            url TEXT PRIMARY KEY, shift_id INTEGER UNIQUE REFERENCES shifts_catalog(id) ON DELETE CASCADE,
            seen INTEGER NOT NULL)""")

        # --- Предзаполнение альтернатив для WSM ---
        cursor.execute("SELECT COUNT(*) FROM alternatives")
        if cursor.fetchone()[0] == 0:
            alts = [
                ("Смена велокурьера (Kaspi.kz / Яндекс)", "Гибкие слоты по 4 часа с ежедневной оплатой"),
                ("Смена бариста HoReCa (hh.kz / Coffee Boom)", "Вечерняя и выходная работа рядом с университетом"),
                ("Junior Web-дизайнер (hh.kz / IT-студия)", "Профессиональная стажировка по специальности ИС")
            ]
            cursor.executemany("INSERT INTO alternatives (name, description) VALUES (?, ?)", alts)

        # --- Предзаполнение критериев ---
        cursor.execute("SELECT COUNT(*) FROM criteria")
        if cursor.fetchone()[0] == 0:
            crits = [
                ("Оплата / Заработок", 0.30),
                ("Гибкость графика под пары", 0.35),
                ("Учебная нагрузка / Усталость", 0.20),
                ("Релевантность специальности", 0.15)
            ]
            cursor.executemany("INSERT INTO criteria (name, weight) VALUES (?, ?)", crits)

        # --- Предзаполнение базовых экспертных оценок ---
        cursor.execute("SELECT COUNT(*) FROM expert_scores")
        if cursor.fetchone()[0] == 0:
            seed_scores = [
                ("Демо Студент", 1, 1, 4), ("Демо Студент", 1, 2, 5), ("Демо Студент", 1, 3, 2), ("Демо Студент", 1, 4, 2),
                ("Пример Студент", 2, 1, 4), ("Пример Студент", 2, 2, 4), ("Пример Студент", 2, 3, 3), ("Пример Студент", 2, 4, 2),
                ("Эксперт 3", 3, 1, 5), ("Эксперт 3", 3, 2, 4), ("Эксперт 3", 3, 3, 2), ("Эксперт 3", 3, 4, 5),
            ]
            cursor.executemany(
                "INSERT INTO expert_scores (expert_name, alternative_id, criteria_id, score) VALUES (?, ?, ?, ?)",
                seed_scores
            )

        conn.commit()
        conn.close()

    # =====================================================================
    # РЕГИСТРАЦИЯ, АВТОРИЗАЦИЯ И РАСШИРЕННЫЙ ПРОФИЛЬ (В СТИЛЕ HH.KZ)
    # =====================================================================
    def register_user(self, full_name: str, email: str, password: str, group_name: str = "ДЕМО", specialty: str = "Информационные системы") -> tuple[bool, str]:
        full_name = full_name.strip()
        email = email.strip().lower()
        if not full_name or not email or not password:
            return False, "Заполните все обязательные поля."
        if not self.validate_email(email):
            return False, "Некорректный формат электронной почты."
        if len(password) < 6:
            return False, "Пароль должен содержать не менее 6 символов."

        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        if cursor.fetchone():
            conn.close()
            return False, "Пользователь с таким Email уже зарегистрирован."

        pw_hash, salt = self.hash_password(password)
        cursor.execute("""
            INSERT INTO users (full_name, email, password_hash, salt, group_name, specialty, role)
            VALUES (?, ?, ?, ?, ?, ?, 'student')
        """, (full_name, email, pw_hash, salt, group_name.strip() or "ДЕМО", specialty.strip() or "Информационные системы"))
        conn.commit()
        conn.close()
        self.log_action(email, "Регистрация", f"Создан аккаунт студента: {full_name}")
        return True, "Регистрация прошла успешно! Теперь вы можете войти."

    def authenticate_user(self, email: str, password: str) -> tuple[bool, dict | str]:
        email = email.strip().lower()
        if not email or not password:
            return False, "Введите Email и пароль."

        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, full_name, email, password_hash, salt, group_name, specialty,
                   desired_position, desired_salary, city, about_me, skills, free_window, job_search_status, rating,
                   COALESCE(role, 'student')
            FROM users WHERE email = ?
        """, (email,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return False, "Пользователь с таким Email не найден."

        calc_hash, _ = self.hash_password(password, row[4])
        if calc_hash != row[3]:
            return False, "Неверный пароль. Попробуйте снова или восстановите доступ."

        role = "admin" if email == "local-admin@shift.invalid" else (row[15] or "student")
        user_data = {
            "id": row[0],
            "full_name": row[1],
            "email": row[2],
            "group_name": row[5],
            "specialty": row[6],
            "desired_position": row[7],
            "desired_salary": row[8],
            "city": row[9],
            "about_me": row[10],
            "skills": row[11],
            "free_window": row[12],
            "job_search_status": row[13],
            "rating": row[14],
            "role": role
        }
        role_label = "Администратор" if role == "admin" else "Пользователь"
        self.log_action(email, "Вход в систему", f"Успешная авторизация ({role_label}) в приложении SHIFT")
        return True, user_data

    def get_user_profile(self, email: str) -> dict | None:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, full_name, email, group_name, specialty,
                   desired_position, desired_salary, city, about_me, skills, free_window, job_search_status, rating,
                   COALESCE(role, 'student')
            FROM users WHERE email = ?
        """, (email.strip().lower(),))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return None
        return {
            "id": row[0],
            "full_name": row[1],
            "email": row[2],
            "group_name": row[3],
            "specialty": row[4],
            "desired_position": row[5],
            "desired_salary": row[6],
            "city": row[7],
            "about_me": row[8],
            "skills": row[9],
            "free_window": row[10],
            "job_search_status": row[11],
            "rating": row[12],
            "role": "admin" if row[2] == "local-admin@shift.invalid" else (row[13] or "student")
        }

    def get_all_users_for_admin(self) -> list[tuple]:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, full_name, email, COALESCE(role, 'student'), group_name, city, created_at
            FROM users ORDER BY id ASC
        """)
        rows = cursor.fetchall()
        conn.close()
        return rows

    def delete_user_by_admin(self, user_id: int, admin_email: str) -> tuple[bool, str]:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT email, COALESCE(role, 'student') FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return False, "Пользователь не найден."
        if row[0] == "local-admin@shift.invalid" or row[1] == "admin":
            conn.close()
            return False, "Нельзя удалить учётную запись администратора."
        cursor.execute("DELETE FROM schedule_items WHERE user_email = ?", (row[0],))
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()
        self.log_action(admin_email, "Админ-панель", f"Удалён пользователь {row[0]} (ID={user_id})")
        return True, f"Пользователь {row[0]} удалён из базы."


    def update_user_profile(self, email: str, full_name: str, group_name: str, specialty: str,
                            desired_position: str, desired_salary: str, city: str, about_me: str,
                            skills: str, free_window: str, job_search_status: str) -> tuple[bool, str]:
        if not full_name.strip():
            return False, "Имя пользователя не может быть пустым."
        city = normalize_city(city)
        if not city or city in (ALL_CITIES, REMOTE):
            return False, "Укажите город проживания."
        if free_window.strip() and not parse_time(free_window):
            return False, TIME_ERROR
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users
            SET search_city = CASE WHEN city <> ? THEN NULL ELSE search_city END,
                full_name = ?, group_name = ?, specialty = ?,
                desired_position = ?, desired_salary = ?, city = ?,
                about_me = ?, skills = ?, free_window = ?, job_search_status = ?
            WHERE email = ?
        """, (
            city, full_name.strip(), group_name.strip(), specialty.strip(),
            desired_position.strip(), desired_salary.strip(), city.strip(),
            about_me.strip(), skills.strip(), free_window.strip(), job_search_status.strip(),
            email.strip().lower()
        ))
        conn.commit()
        conn.close()
        self.log_action(email, "Обновление профиля", f"Обновлено резюме HH-профиля ({full_name})")
        return True, "Резюме сохранено. Рекомендации обновлены."

    def change_password(self, email: str, old_password: str, new_password: str) -> tuple[bool, str]:
        if len(new_password) < 6:
            return False, "Новый пароль должен быть не короче 6 символов."
        ok, _ = self.authenticate_user(email, old_password)
        if not ok:
            return False, "Старый пароль указан неверно."
        new_hash, new_salt = self.hash_password(new_password)
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET password_hash = ?, salt = ? WHERE email = ?", (new_hash, new_salt, email.strip().lower()))
        conn.commit()
        conn.close()
        self.log_action(email, "Смена пароля", "Пароль учётной записи успешно изменён")
        return True, "Пароль успешно изменён!"

    def generate_recovery_code(self, email: str) -> tuple[bool, str]:
        email = email.strip().lower()
        if not self.validate_email(email):
            return False, "Введите корректный адрес электронной почты."
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        exists = cursor.fetchone()
        conn.close()
        if not exists:
            return False, "Аккаунт с таким Email не найден."

        code = f"{secrets.randbelow(900000) + 100000}"
        self.recovery_codes[email] = (code, time.monotonic() + 300, 5)
        host, user, password = (os.getenv(key, "") for key in ("SHIFT_SMTP_HOST", "SHIFT_SMTP_USER", "SHIFT_SMTP_PASSWORD"))
        if host and user and password and not email.endswith(".invalid"):
            try:
                message = MIMEText(f"Код SHIFT на пять минут — {code}", "plain", "utf-8")
                message["From"], message["To"], message["Subject"] = user, email, "SHIFT — восстановление"
                with smtplib.SMTP(host, 587, timeout=10) as server:
                    server.starttls(context=ssl.create_default_context())
                    server.login(user, password)
                    server.send_message(message)
                return True, "Код отправлен на почту. Срок действия — 5 минут."
            except (OSError, smtplib.SMTPException, ValueError):
                self.recovery_codes.pop(email, None)
                return False, "Код не отправлен. Проверьте настройки SMTP."
        if os.getenv("SHIFT_DEMO") != "1":
            self.recovery_codes.pop(email, None)
            return False, "Настройте SMTP в переменных среды или используйте учебный режим."
        self._save_local_email_copy(
            email,
            "SHIFT — Код восстановления пароля",
            f"Здравствуйте! Ваш проверочный код для сброса пароля в платформе SHIFT: {code}"
        )
        self.log_action(email, "Восстановление пароля", f"Сгенерирован код подтверждения для {email}")
        return True, f"Учебный режим. Код на 5 минут — {code}. Письмо не отправлено."

    def reset_password_with_code(self, email: str, code: str, new_password: str) -> tuple[bool, str]:
        email = email.strip().lower()
        expected = self.recovery_codes.get(email)
        if not expected or time.monotonic() >= expected[1] or expected[2] <= 0:
            self.recovery_codes.pop(email, None)
            return False, "Запросите новый код."
        if expected[0] != code.strip():
            self.recovery_codes[email] = (*expected[:2], expected[2]-1)
            return False, "Неверный или устаревший код подтверждения."
        if len(new_password) < 6:
            return False, "Новый пароль должен содержать минимум 6 символов."
        new_hash, new_salt = self.hash_password(new_password)
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET password_hash = ?, salt = ? WHERE email = ?", (new_hash, new_salt, email))
        conn.commit()
        conn.close()
        del self.recovery_codes[email]
        self.log_action(email, "Сброс пароля", "Пароль успешно восстановлен по коду подтверждения")
        return True, "Пароль успешно обновлён! Войдите с новым паролем."

    # =====================================================================
    # РАСПИСАНИЕ ПО 3 ПОДВКЛАДКАМ ('Учёба', 'Свободно', 'Отдых')
    # =====================================================================
    def get_schedule_by_tab(self, user_email: str, tab_type: str | None, day_of_week: str = "Все дни") -> list[tuple]:
        conn = self._get_conn()
        cursor = conn.cursor()
        sql = """
            SELECT id, day_of_week, time_slot, activity_type, title, details
            FROM schedule_items
            WHERE user_email = ?
        """
        params = [user_email]
        if tab_type is not None:
            sql += " AND activity_type = ?"
            params.append(tab_type)
        if day_of_week and day_of_week != "Все дни":
            sql += " AND day_of_week = ?"
            params.append(day_of_week)
        sql += " ORDER BY id ASC"
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        conn.close()
        return rows

    def search_city(self, email):
        with closing(self._get_conn()) as conn:
            row = conn.execute("SELECT COALESCE(search_city, city) FROM users WHERE email=?", (email,)).fetchone()
            return row[0] if row and row[0] else ALL_CITIES

    def set_search_city(self, email, city):
        with closing(self._get_conn()) as conn, conn:
            conn.execute("UPDATE users SET search_city=? WHERE email=?", (normalize_city(city), email))

    def catalog_cities(self):
        with closing(self._get_conn()) as conn:
            return [r[0] for r in conn.execute("SELECT DISTINCT city FROM shifts_catalog ORDER BY city")]

    def set_favorite(self, email, shift_id, enabled):
        with closing(self._get_conn()) as conn, conn:
            if enabled:
                conn.execute("""INSERT OR IGNORE INTO favorites(user_email, shift_id)
                                SELECT ?, id FROM shifts_catalog WHERE id=?""", (email, shift_id))
            else:
                conn.execute("DELETE FROM favorites WHERE user_email=? AND shift_id=?", (email, shift_id))

    @staticmethod
    def _plan(conn, email):
        rows = conn.execute(
            "SELECT day_of_week, time_slot, activity_type FROM schedule_items WHERE user_email = ?",
            (email,)
        ).fetchall()
        profile = conn.execute("SELECT free_window FROM users WHERE email = ?", (email,)).fetchone()
        return WeekPlan(rows, profile[0] if profile else "")

    def get_week_plan(self, user_email):
        with closing(self._get_conn()) as conn:
            return self._plan(conn, user_email)

    def import_classes(self, email, entries):
        with closing(self._get_conn()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            work = conn.execute("""SELECT day_of_week, time_slot, activity_type FROM schedule_items
                                   WHERE user_email=? AND activity_type='Работа'""", (email,)).fetchall()
            plan = WeekPlan(work, "Весь день")
            existing = {(d, parse_time(t), title.casefold()) for d, t, title in conn.execute(
                "SELECT day_of_week,time_slot,title FROM schedule_items WHERE user_email=? AND activity_type='Учёба'", (email,))}
            added = 0
            for day, slot, title in entries:
                key = (day, parse_time(slot), title.casefold())
                if day not in DAYS or not key[1] or not title:
                    raise ValueError("Проверьте день, время и предмет в каждой строке.")
                if not plan.match(day, slot)[0]:
                    raise ValueError(f"{day}, {slot} — пересечение с запланированной работой.")
                if key in existing:
                    continue
                conn.execute("""INSERT INTO schedule_items(user_email,day_of_week,time_slot,activity_type,title,details)
                                VALUES(?,?,?,'Учёба',?,'Из фото')""", (email,day,slot,title))
                existing.add(key)
                added += 1
        return added

    def weekly_pay(self, email):
        with closing(self._get_conn()) as conn:
            return conn.execute("""SELECT COALESCE(SUM(pay), 0) FROM schedule_items
                                   WHERE user_email=? AND activity_type='Работа'""", (email,)).fetchone()[0]

    def plan_shift(self, email, shift_id, day):
        with closing(self._get_conn()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            job = conn.execute("""SELECT title, company, city, time_window, day_hint, salary_num
                                  FROM shifts_catalog WHERE id=?""", (shift_id,)).fetchone()
            if not job:
                return False, "Вакансия уже удалена."
            title, company, city, hours, offered, pay = job
            plan = self._plan(conn, email)
            if offered == "Гибко":
                options = self.flexible_options(plan)
                hours = options.get(day, "")
                offered = day if hours else ""
            matched, reasons = plan.match(offered, hours)
            if day not in matched:
                return False, reasons.get(day, "В этот день смена недоступна.")
            payment = f"{pay:,} ₸".replace(",", " ") if pay else "Оплата уточняется"
            details = f"{company} · {city} · {payment}"
            conn.execute("""INSERT INTO schedule_items
                            (user_email, day_of_week, time_slot, activity_type, title, details, shift_id, pay)
                            VALUES (?, ?, ?, 'Работа', ?, ?, ?, ?)""",
                         (email, day, hours, title, details, shift_id, pay))
        self.log_action(email, "Расписание", f"{day} · {hours} · {title}")
        return True, "Смена добавлена в расписание."

    def get_user_free_days(self, user_email: str) -> set[str]:
        """Возвращает множество дней недели, в которых у студента есть свободные окна для работы"""
        rows = self.get_schedule_by_tab(user_email, "Свободно", "Все дни")
        return {r[1] for r in rows}

    def get_user_rest_days(self, user_email: str) -> set[str]:
        """Возвращает множество дней, отмеченных как дни отдыха/досуга"""
        rows = self.get_schedule_by_tab(user_email, "Отдых", "Все дни")
        return {r[1] for r in rows if "весь день" in r[2].lower()}

    def add_schedule_item(self, user_email: str, day_of_week: str, time_slot: str, activity_type: str,
                          title: str, details: str = "", *, item_id: int | None = None) -> tuple[bool, str]:
        title = title.strip()
        if not title:
            return False, "Укажите название события."
        if not parse_days(day_of_week) or activity_type not in ("Учёба", "Свободно", "Отдых"):
            return False, "Выберите день недели и тип события."
        if not parse_time(time_slot):
            return False, TIME_ERROR

        values = (day_of_week, time_slot.strip(), activity_type, title, details.strip())
        with closing(self._get_conn()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if activity_type != "Свободно":
                work = conn.execute("""SELECT day_of_week, time_slot, activity_type FROM schedule_items
                                       WHERE user_email=? AND activity_type='Работа'""", (user_email,)).fetchall()
                matched, blocked = WeekPlan(work, "Весь день").match(day_of_week, time_slot)
                if blocked or not matched:
                    return False, "Это время пересекается со сменой. Перенесите событие или удалите смену из расписания."
            if item_id is None:
                conn.execute("""
                    INSERT INTO schedule_items (day_of_week, time_slot, activity_type, title, details, user_email)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (*values, user_email))
            else:
                updated = conn.execute("""
                    UPDATE schedule_items SET day_of_week=?, time_slot=?, activity_type=?, title=?, details=?
                    WHERE user_email=? AND id=? AND activity_type IN ('Учёба', 'Свободно', 'Отдых')
                """, (*values, user_email, item_id))
                if not updated.rowcount:
                    return False, "Запись уже недоступна для редактирования."
        self.log_action(user_email, "Расписание", f"[{activity_type}] {day_of_week} ({time_slot}): {title}")
        return True, "Запись обновлена." if item_id is not None else "Запись добавлена."

    def delete_schedule_item(self, item_id: int, user_email: str) -> bool:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM schedule_items WHERE id = ? AND user_email = ?", (item_id, user_email))
        conn.commit()
        conn.close()
        self.log_action(user_email, "Расписание", f"Удалена запись расписания ID={item_id}")
        return True

    # =====================================================================
    # ИИ-АГРЕГАТОР СМЕН С HH.KZ / OLX.KZ / KASPI.KZ ПОД РАСПИСАНИЕ СТУДЕНТА
    # =====================================================================
    @staticmethod
    def flexible_options(plan):
        # Suggested two-hour blocks require confirmation from the employer.
        options = {}
        for index, day in enumerate(plan.days):
            for start, end in day.available():
                start = max(start, 8 * 60)
                if end - start >= 120 and start < 22 * 60:
                    options[DAYS[index]] = format_time((start, start + 120))
                    break
        return options

    def compute_ai_shift_analysis(self, shift_row: tuple, user_skills: str = "",
                                  free_days=None, rest_days=None, *, plan: WeekPlan | None = None) -> dict:
        category, salary_num = shift_row[3], shift_row[8]
        time_window, day_hint, flex, load_lvl, rel = shift_row[10:15]
        if plan is None:
            # Support callers of the original day-only API.
            rows = [(day, "Весь день", "Свободно") for day in free_days or ()]
            rows.extend((day, "Весь день", "Отдых") for day in rest_days or ())
            plan = WeekPlan(rows, "Весь день" if free_days is None else "")

        matched, excluded = plan.match(day_hint, time_window)
        result = {
            "matched_free_days": matched,
            "excluded_days": excluded,
            "uses_profile": plan.uses_profile,
        }
        if not matched:
            return {**result, "match_pct": 0, "explanation": "Нет подходящего времени для полной смены."}

        factors = [
            ("Гибкость", flex, 0.35),
            ("Оплата", min(salary_num, 10000) / 2000, 0.30),
            ("Лёгкость работы", 6 - load_lvl, 0.20),
            ("По специальности", rel, 0.15),
        ]
        raw_score = sum(value * weight for _, value, weight in factors)
        base = min(99, max(45, round(raw_score * 20)))
        skills = (user_skills or "").lower()
        bonus = 0
        if category == "IT и дизайн" and any(k in skills for k in ["дизайн", "web", "python", "it", "figma"]):
            bonus = 7
        elif category == "HoReCa" and "horeca" in skills:
            bonus = 5
        match_pct = min(99, base + bonus + 4)
        result["factors"] = factors
        result["score_detail"] = (
            f"Сумма с весами — {raw_score:.2f} из 5. Базовый балл — {base}%. "
            f"За навыки +{bonus} п. п., за расписание +4 п. п. Максимум 99%."
        )
        reasons = []
        if flex >= 4:
            reasons.append("гибкий график")
        if rel >= 4:
            reasons.append("соответствие специальности")
        if salary_num >= 7000:
            reasons.append("повышенная оплата")
        if load_lvl >= 4:
            reasons.append("высокая нагрузка")
        if flex <= 2:
            reasons.append("фиксированный график")
        explanation = "Смена полностью помещается в свободное время."
        if reasons:
            explanation += " Условия — " + ", ".join(reasons) + "."
        return {**result, "match_pct": match_pct, "explanation": explanation}

    def search_shifts(self, query: str = "", category: str = "Все категории", platform: str = "Все платформы",
                      min_match: int = 0, sort_by: str = "По совпадению ИИ (убыв.)",
                      user_skills: str = "", user_email: str = "demo@shift.invalid", *,
                      include_unavailable: bool = False, plan: WeekPlan | None = None,
                      city=None, favorites_only=False) -> list[dict]:
        conn = self._get_conn()
        cursor = conn.cursor()

        sql = """
            SELECT id, title, company, category, platform, source_url,
                   contact_person, contact_phone, salary_num, salary_text,
                   time_window, day_hint, flexibility, load_level, relevance, banner_file, description,
                   city, is_demo, logo, EXISTS(SELECT 1 FROM favorites
                     WHERE user_email=? AND shift_id=shifts_catalog.id), live_jobs.seen
            FROM shifts_catalog LEFT JOIN live_jobs ON live_jobs.shift_id=shifts_catalog.id
            WHERE (live_jobs.seen IS NULL OR live_jobs.seen > unixepoch()-86400)
        """
        params = [user_email]
        city = normalize_city(city or self.search_city(user_email))
        conn.create_function("fold", 1, lambda value: (value or "").casefold())
        if city != ALL_CITIES:
            sql += " AND fold(city) IN (?, ?)"
            params.extend([city.casefold(), REMOTE.casefold()])
        if query.strip():
            sql += " AND (fold(title) LIKE ? OR fold(company) LIKE ? OR fold(description) LIKE ? OR fold(category) LIKE ?)"
            params.extend([f"%{query.strip().casefold()}%"] * 4)

        if category and category != "Все категории":
            sql += " AND category = ?"
            params.append(category)

        if platform and platform != "Все платформы":
            sql += " AND platform = ?"
            params.append(platform)

        cursor.execute(sql, params)
        rows = cursor.fetchall()
        conn.close()

        plan = plan or self.get_week_plan(user_email)

        enriched = []
        for r in rows:
            if favorites_only and not r[20]:
                continue
            flexible = r[11] == "Гибко"
            options = self.flexible_options(plan) if flexible else {}
            if flexible:
                first = next(iter(options), "")
                r = (*r[:10], options.get(first, ""), first, *r[12:])
            ai_info = self.compute_ai_shift_analysis(r, user_skills, plan=plan)
            if options:
                ai_info["matched_free_days"] = list(options)
            if r[21] and ai_info["matched_free_days"]:
                ai_info["match_pct"] = 0
                ai_info["explanation"] = "Предлагаемое окно, согласуйте с работодателем." if flexible else "Совпадает с расписанием."
            if not include_unavailable and not ai_info["matched_free_days"]:
                continue
            if ai_info["match_pct"] < min_match:
                continue
            enriched.append({
                "id": r[0],
                "title": r[1],
                "company": r[2],
                "category": r[3],
                "platform": r[4],
                "source_url": r[5],
                "contact_person": r[6],
                "contact_phone": r[7],
                "salary_num": r[8],
                "salary_text": r[9],
                "time_window": r[10],
                "day_hint": ", ".join(ai_info["matched_free_days"]),
                "offered_days": r[11],
                "flexibility": r[12],
                "load_level": r[13],
                "relevance": r[14],
                "banner_file": r[15],
                "description": r[16],
                "city": r[17], "is_demo": bool(r[18]), "logo": r[19], "favorite": bool(r[20]),
                "options": options, "live": bool(r[21]), "flexible": flexible,
                **ai_info
            })

        if sort_by == "По оплате (убыв.)":
            enriched.sort(key=lambda x: x["salary_num"], reverse=True)
        elif sort_by == "По оплате (возр.)":
            enriched.sort(key=lambda x: x["salary_num"])
        elif sort_by == "По гибкости (убыв.)":
            enriched.sort(key=lambda x: x["flexibility"], reverse=True)
        else:
            enriched.sort(key=lambda x: x["match_pct"], reverse=True)

        enriched.sort(key=lambda job: (job["is_demo"], not job["matched_free_days"]))
        return enriched

    def add_shift_to_catalog(self, title: str, company: str, category: str, platform: str,
                             source_url: str, contact_person: str, contact_phone: str,
                             salary_num: int, time_window: str, day_hint: str,
                             flexibility: int, load_level: int, relevance: int,
                             description: str, user_email: str = "system", *,
                             city="Астана", logo=None) -> tuple[bool, str]:
        city = normalize_city(city)
        if not city or city == ALL_CITIES:
            return False, "Выберите город вакансии или удалённую работу."
        if not title.strip() or not company.strip():
            return False, "Заполните название вакансии и компанию."
        if salary_num <= 0:
            return False, "Оплата должна быть положительным числом."
        if not parse_time(time_window):
            return False, TIME_ERROR
        if not parse_days(day_hint):
            return False, "Укажите дни через запятую, например «Пн, Ср, Пт», или выберите «Ежедневно»."

        banner_map = {
            "Доставка": "banner_delivery.png",
            "HoReCa": "banner_horeca.png",
            "IT и дизайн": "banner_it.png",
            "Retail и промо": "banner_retail.png",
            "Events и клубы": "banner_events.png"
        }
        banner_file = banner_map.get(category, "banner_it.png")
        url_clean = source_url.strip()

        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO shifts_catalog (
                title, company, category, platform, source_url,
                contact_person, contact_phone, salary_num, salary_text,
                time_window, day_hint, flexibility, load_level, relevance, banner_file, description, city, logo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title.strip(), company.strip(), category, platform, url_clean,
            contact_person.strip(), contact_phone.strip(),
            salary_num, f"{salary_num:,} тг/смена".replace(",", " "),
            time_window.strip(), day_hint.strip(),
            flexibility, load_level, relevance, banner_file, description.strip(), city, logo
        ))
        conn.commit()
        conn.close()
        self.log_action(user_email, "Каталог смен", f"Добавлена вакансия [{platform}]: {title} ({company})")
        return True, "Новая вакансия успешно добавлена в агрегатор SHIFT!"

    def delete_shift_from_catalog(self, shift_id: int, user_email: str = "system") -> bool:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM shifts_catalog WHERE id = ?", (shift_id,))
        conn.commit()
        conn.close()
        self.log_action(user_email, "Каталог смен", f"Удалена вакансия ID={shift_id}")
        return True

    # =====================================================================
    # ЭКСПЕРТНАЯ ОЦЕНКА (WSM) И ПРАВИЛА «ЕСЛИ–ТО»
    # =====================================================================
    def save_expert_score(self, expert_name: str, alt_id: int, crit_id: int, score: int):
        if not (1 <= score <= 5):
            raise ValueError("Оценка эксперта должна быть в диапазоне от 1 до 5.")
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO expert_scores (expert_name, alternative_id, criteria_id, score)
            VALUES (?, ?, ?, ?)
        """, (expert_name, alt_id, crit_id, score))
        conn.commit()
        conn.close()

    def calculate_weighted_scores(self) -> list[tuple]:
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("SELECT id, weight FROM criteria")
        criteria_weights = {row[0]: row[1] for row in cursor.fetchall()}

        cursor.execute("SELECT id, name FROM alternatives")
        alternatives = cursor.fetchall()

        results = []
        for alt_id, alt_name in alternatives:
            cursor.execute("SELECT criteria_id, score FROM expert_scores WHERE alternative_id = ?", (alt_id,))
            scores = cursor.fetchall()

            if not scores:
                results.append((alt_name, 0.0))
                continue

            crit_scores = {}
            crit_counts = {}
            for crit_id, score in scores:
                crit_scores[crit_id] = crit_scores.get(crit_id, 0) + score
                crit_counts[crit_id] = crit_counts.get(crit_id, 0) + 1

            total_weighted_score = 0.0
            for crit_id, total_score in crit_scores.items():
                avg_score = total_score / crit_counts[crit_id]
                weight = criteria_weights.get(crit_id, 0.0)
                # Критерий 3 измеряет утомляемость. Чем она ниже, тем лучше.
                if crit_id == 3:
                    avg_score = 6 - avg_score
                total_weighted_score += avg_score * weight

            results.append((alt_name, round(total_weighted_score, 2)))

        conn.close()
        results.sort(key=lambda x: x[1], reverse=True)
        return results

    def chart_data(self):
        return [(name, score) for name, score in self.calculate_weighted_scores()]

    def end_session(self, email):
        self.recovery_codes.pop(email, None)
        self.log_action(email, "Выход", "Выход из учётной записи")

    def get_expert_statistics(self) -> dict:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM expert_scores")
        total_records = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(DISTINCT expert_name) FROM expert_scores")
        total_experts = cursor.fetchone()[0]
        cursor.execute("SELECT AVG(score) FROM expert_scores")
        avg_all = cursor.fetchone()[0] or 0.0
        conn.close()

        rankings = self.calculate_weighted_scores()
        best_alt = rankings[0][0] if rankings else "Нет данных"
        best_score = rankings[0][1] if rankings else 0.0

        return {
            "total_records": total_records,
            "total_experts": total_experts,
            "avg_score": round(avg_all, 2),
            "best_alternative": best_alt,
            "best_score": best_score,
            "rankings": rankings
        }

    def evaluate_expert_system_rules(self, alt_name, flexibility_score, load_score, salary_score, relevance_score):
        triggered_rules = []
        if flexibility_score < 3 and load_score > 4:
            triggered_rules.append(
                "Правило 1: ЕСЛИ гибкость графика низкая И нагрузка высокая -> Рекомендовать отклонить смену во избежание пропусков занятий."
            )
        if salary_score >= 4 and relevance_score >= 4:
            triggered_rules.append(
                "Правило 2: ЕСЛИ оплата высокая И релевантность специальности высокая -> Присвоить высокий приоритет (Идеальная подработка для студента ИС)."
            )
        if flexibility_score >= 4:
            triggered_rules.append(
                "Высокая гибкость повышает оценку. Доступность проверяется отдельно по времени смены."
            )
        if load_score == 5:
            triggered_rules.append(
                "Правило 4: ЕСЛИ учебная нагрузка критическая (5) -> Заблокировать длинные смены, предложить короткие слоты."
            )
        if alt_name and flexibility_score >= 3:
            triggered_rules.append(
                "Оценка WSM сравнивает условия работы. Доступные дни указаны в разделе «Вакансии»."
            )
        return triggered_rules

    # =====================================================================
    # ИСТОРИЯ ДЕЙСТВИЙ ПОЛЬЗОВАТЕЛЯ
    # =====================================================================
    def log_action(self, user_email: str, action_type: str, description: str):
        conn = self._get_conn()
        cursor = conn.cursor()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO action_history (user_email, action_type, description, created_at)
            VALUES (?, ?, ?, ?)
        """, (user_email or "guest", action_type, description, now_str))
        conn.commit()
        conn.close()

    def get_action_history(self, search_query: str = "", action_filter: str = "Все действия", *, user_email=None) -> list[tuple]:
        conn = self._get_conn()
        cursor = conn.cursor()
        sql = "SELECT id, created_at, user_email, action_type, description FROM action_history WHERE 1=1"
        params = []
        if user_email is not None:
            sql += " AND user_email = ?"
            params.append(user_email)
        if search_query.strip():
            conn.create_function("fold", 1, lambda v: (v or "").casefold())
            sql += " AND (fold(description) LIKE ? OR fold(user_email) LIKE ?)"
            q = f"%{search_query.strip().lower()}%"
            params.extend([q, q])
        if action_filter and action_filter != "Все действия":
            sql += " AND action_type = ?"
            params.append(action_filter)
        sql += " ORDER BY id DESC LIMIT 200"
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        conn.close()
        return rows

    # =====================================================================
    # ЭКСПОРТ ОТЧЁТОВ И ОТПРАВКА НА ЭЛЕКТРОННУЮ ПОЧТУ
    # =====================================================================
    def generate_report_content(self, user_profile: dict) -> str:
        stats = self.get_expert_statistics()
        shifts = self.search_shifts(
            user_skills=user_profile.get("skills", ""),
            user_email=user_profile.get("email", "demo@shift.invalid")
        )
        lines = [
            "=================================================================",
            "ОТЧЁТ ИНТЕЛЛЕКТУАЛЬНОЙ СИСТЕМЫ ПОДБОРА СМЕН «SHIFT»",
            "=================================================================",
            f"Дата формирования: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
            f"Кандидат: {user_profile.get('full_name', 'Не указан')} ({user_profile.get('group_name', 'ДЕМО')}, г. {user_profile.get('city', 'Астана')})",
            f"Желаемая позиция: {user_profile.get('desired_position', '')} ({user_profile.get('desired_salary', '')})",
            f"Поиск — {self.search_city(user_profile.get('email', 'demo@shift.invalid'))}",
            f"План на неделю — {self.weekly_pay(user_profile.get('email', 'demo@shift.invalid')):,} ₸".replace(",", " "),
            "",
            "1. РЕЗУЛЬТАТЫ ЭКСПЕРТНОЙ ОЦЕНКИ (МЕТОД WSM):",
            f"   Всего оценок в базе SQLite: {stats['total_records']} | Лидер: {stats['best_alternative']} ({stats['best_score']} балла)",
        ]
        for idx, (name, score) in enumerate(stats["rankings"], 1):
            lines.append(f"     #{idx}. {name} — {score} балла")

        lines.append("")
        lines.append("2. СМЕНЫ, СОВМЕСТИМЫЕ С РАСПИСАНИЕМ")
        if not shifts:
            lines.append("   В расписании нет подходящих окон для полной смены.")
        elif shifts[0]["uses_profile"]:
            lines.append("   Использованы часы из профиля на каждый день.")
        for s in shifts[:6]:
            status = f"Совпадение {s['match_pct']}%"
            if s["live"]:
                status = "Согласуйте окно" if s["flexible"] else "По расписанию"
            lines.append(f"   • [{s['platform']}] {s['title']} — {s['company']} ({s['salary_text']}) | {status}")
            if s["options"]:
                lines.append("     " + ", ".join(f"{d} {t}" for d, t in s["options"].items()))
            else:
                lines.append(f"     {s['day_hint']} · {format_time(parse_time(s['time_window']))}")
            lines.append(f"     {s['city']}" + (" · Демо" if s["is_demo"] else ""))
            if s["source_url"] or s["contact_phone"]:
                lines.append(f"     {s['source_url']} {s['contact_person']} {s['contact_phone']}")

        lines.append("=================================================================")
        return "\n".join(lines)

    def export_report_to_file(self, filepath: str, fmt: str, user_profile: dict) -> tuple[bool, str]:
        try:
            stats = self.get_expert_statistics()
            if fmt == "CSV (*.csv)" or filepath.lower().endswith(".csv"):
                with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f, delimiter=";")
                    writer.writerow(["Место", "Альтернатива (Вакансия)", "Итоговый взвешенный балл (WSM)"])
                    for idx, (name, score) in enumerate(stats["rankings"], 1):
                        writer.writerow([idx, name, score])
            elif fmt == "HTML Отчёт (*.html)" or filepath.lower().endswith(".html"):
                text_report = html.escape(self.generate_report_content(user_profile)).replace("\n", "<br>")
                html_body = f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Отчёт SHIFT</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;background:#f3f7f7;color:#192f35;padding:30px;}}
.box{{background:white;padding:24px;border-radius:12px;border:1px solid #dfe8e7;line-height:1.6;}}</style>
</head><body><div class="box">{text_report}</div></body></html>"""
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(html_body)
            else:
                content = self.generate_report_content(user_profile)
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(content)

            self.log_action(user_profile.get("email", "user"), "Экспорт отчёта", f"Экспортирован файл отчёта: {os.path.basename(filepath)}")
            return True, f"Отчёт успешно сохранён в файл:\n{filepath}"
        except Exception as e:
            return False, f"Ошибка при сохранении файла: {e}"

    def _save_local_email_copy(self, recipient: str, subject: str, body: str) -> str:
        out_dir = "sent_emails"
        os.makedirs(out_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        fname = os.path.join(out_dir, f"email_{ts}.txt")
        with open(fname, "w", encoding="utf-8") as f:
            f.write(f"Кому: {recipient}\nТема: {subject}\nДата: {datetime.now()}\n{'-'*50}\n{body}\n")
        return fname

    def send_report_email(self, recipient_email: str, subject: str, user_profile: dict, smtp_host: str = "", smtp_port: int = 587, smtp_user: str = "", smtp_pass: str = "") -> tuple[bool, str]:
        recipient_email = recipient_email.strip()
        if not self.validate_email(recipient_email):
            return False, "Некорректный адрес электронной почты получателя."

        report_body = self.generate_report_content(user_profile)

        if smtp_host.strip() and smtp_user.strip() and smtp_pass.strip():
            try:
                msg = MIMEMultipart()
                msg["From"] = smtp_user.strip()
                msg["To"] = recipient_email
                msg["Subject"] = subject.strip() or "Аналитический отчёт SHIFT"
                msg.attach(MIMEText(report_body, "plain", "utf-8"))

                with smtplib.SMTP(smtp_host.strip(), int(smtp_port), timeout=10) as server:
                    server.starttls(context=ssl.create_default_context())
                    server.login(smtp_user.strip(), smtp_pass.strip())
                    server.send_message(msg)

                self.log_action(user_profile.get("email", "user"), "Отправка Email", f"Отчёт отправлен по SMTP на {recipient_email}")
                return True, f"Письмо с отчётом успешно отправлено через SMTP на {recipient_email}!"
            except Exception as e:
                return False, f"Ошибка SMTP-отправки: {e}"

        saved_path = self._save_local_email_copy(recipient_email, subject.strip() or "Аналитический отчёт SHIFT", report_body)
        self.log_action(user_profile.get("email", "user"), "Отправка Email", f"Локальная копия для {recipient_email} ({saved_path})")
        return True, (
            f"Письмо не отправлено. Для отправки заполните все поля SMTP.\n"
            f"(Локальная копия письма сохранена в: {saved_path})"
        )

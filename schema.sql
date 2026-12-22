-- Reference schema of SHIFT demo_seed.db3
PRAGMA foreign_keys = ON;

CREATE TABLE users (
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
            , search_city TEXT);

CREATE TABLE schedule_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                day_of_week TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                activity_type TEXT NOT NULL,
                title TEXT NOT NULL,
                details TEXT
            , shift_id INTEGER, pay INTEGER NOT NULL DEFAULT 0);

CREATE TABLE shifts_catalog (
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
            , city TEXT NOT NULL DEFAULT 'Астана', is_demo INTEGER NOT NULL DEFAULT 0, logo BLOB);

CREATE TABLE alternatives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT
            );

CREATE TABLE criteria (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                weight REAL NOT NULL
            );

CREATE TABLE expert_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expert_name TEXT NOT NULL,
                alternative_id INTEGER,
                criteria_id INTEGER,
                score INTEGER CHECK(score >= 1 AND score <= 5),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(alternative_id) REFERENCES alternatives(id) ON DELETE CASCADE,
                FOREIGN KEY(criteria_id) REFERENCES criteria(id) ON DELETE CASCADE
            );

CREATE TABLE action_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                action_type TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

CREATE TABLE favorites (
        user_email TEXT REFERENCES users(email) ON DELETE CASCADE,
        shift_id INTEGER REFERENCES shifts_catalog(id) ON DELETE CASCADE,
        PRIMARY KEY (user_email, shift_id)
    );

CREATE TABLE live_jobs (
            url TEXT PRIMARY KEY, shift_id INTEGER UNIQUE REFERENCES shifts_catalog(id) ON DELETE CASCADE,
            seen INTEGER NOT NULL);

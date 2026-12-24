# =====================================================================
# SHIFT: Интеллектуальная система подбора гибких смен для студентов
# SHIFT. Учебная версия.
# Дисциплина: Системный анализ и теория принятия решений
# Архитектура: PySide6 + SQLite + Гибридный ИИ-агрегатор (hh.kz / OLX / Kaspi)
# =====================================================================

import sys
import traceback
import sqlite3
import os
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QComboBox, QSpinBox, QFrame, QLineEdit, QMessageBox,
    QTextEdit, QFileDialog, QScrollArea, QGridLayout, QDialog,
    QProgressBar, QFormLayout, QDialogButtonBox, QTabWidget, QButtonGroup, QGraphicsOpacityEffect
)
from PySide6.QtCore import Qt, QUrl, QDate, QTime, QTimer, QLocale, QPropertyAnimation, QEasingCurve, QBuffer, QIODevice
from PySide6.QtGui import QFont, QDesktopServices, QImage

from shift_expert_module import ExpertSystemBackend
from shift_tools import Assistant, PhotoReview, SourceStatus

from shift_design import (
    Landscape, TimeRange, WeekTimeline, brand, icon, label, shift_hours, city_box,
    ThemeButton, setup_app, refresh_icon, tool_button, company_mark,
)
from shift_market import ALL_CITIES, REMOTE, normalize_city
from shift_schedule import DAYS, SHORT_DAYS, TIME_ERROR, parse_days, parse_time, format_time


class AddShiftDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Новая вакансия")
        self.setMinimumWidth(540)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Например: Бариста выходного дня (HoReCa)")

        self.company_edit = QLineEdit()
        self.company_edit.setPlaceholderText("Например: Coffee Boom / Astana Hub")

        location = getattr(parent, "location", "")
        self.job_city = city_box(location if location != ALL_CITIES else "", remote=True)
        self.logo = None
        self.logo_button = QPushButton("Выбрать логотип")
        self.logo_button.clicked.connect(self.choose_logo)
        self.cat_combo = QComboBox()
        self.cat_combo.addItems(["HoReCa", "Доставка", "IT и дизайн", "Retail и промо", "Events и клубы"])

        self.platform_combo = QComboBox()
        self.platform_combo.addItems(["SHIFT", "hh.kz", "OLX.kz", "Kaspi.kz (Работа)"])

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://hh.kz/vacancy/...")

        self.contact_person_edit = QLineEdit()
        self.contact_person_edit.setPlaceholderText("Например: Мадина Касымова (HR)")

        self.contact_phone_edit = QLineEdit()
        self.contact_phone_edit.setPlaceholderText("Телефон для связи")

        self.salary_spin = QSpinBox()
        self.salary_spin.setRange(2000, 30000)
        self.salary_spin.setSingleStep(500)
        self.salary_spin.setValue(6500)
        self.salary_spin.setSuffix(" тг/смена")

        self.time_edit = TimeRange((14, 30), (19, 30))
        self.day_edit = QLineEdit("Понедельник, Среда, Пятница")
        self.day_edit.setPlaceholderText("Пн, Ср, Пт или Ежедневно")

        self.flex_spin = QSpinBox()
        self.flex_spin.setRange(1, 5)
        self.flex_spin.setValue(4)

        self.load_spin = QSpinBox()
        self.load_spin.setRange(1, 5)
        self.load_spin.setValue(2)

        self.rel_spin = QSpinBox()
        self.rel_spin.setRange(1, 5)
        self.rel_spin.setValue(3)

        self.desc_edit = QTextEdit()
        self.desc_edit.setMaximumHeight(65)
        self.desc_edit.setPlaceholderText("Краткое описание условий работы и бонусов...")

        form.addRow("Название вакансии:", self.title_edit)
        form.addRow("Работодатель:", self.company_edit)
        form.addRow("Логотип", self.logo_button)
        form.addRow("Город или формат", self.job_city)
        form.addRow("Сфера", self.cat_combo)
        form.addRow("Источник (платформа):", self.platform_combo)
        form.addRow("Ссылка", self.url_edit)
        form.addRow("Контактное лицо:", self.contact_person_edit)
        form.addRow("Телефон работодателя:", self.contact_phone_edit)
        form.addRow("Оплата за смену:", self.salary_spin)
        form.addRow("Время смены:", self.time_edit)
        form.addRow("Дни недели:", self.day_edit)
        form.addRow("Гибкость графика (1-5):", self.flex_spin)
        form.addRow("Утомляемость (1-5):", self.load_spin)
        form.addRow("По профилю (1–5)", self.rel_spin)
        form.addRow("Описание:", self.desc_edit)
        form_panel = QWidget()
        form_panel.setLayout(form)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(form_panel)
        layout.addWidget(scroll)
        self.resize(640, min(730, QApplication.primaryScreen().availableGeometry().height() - 70))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Добавить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self.validate_shift)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_logo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Логотип", "", "Изображения (*.jpg *.jpeg *.png *.webp)")
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(self, "Логотип", "Не удалось прочитать изображение.")
            return
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        image.scaled(128, 128, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buffer, "PNG")
        self.logo = bytes(buffer.data())
        self.logo_button.setText("Логотип выбран · заменить")

    def validate_shift(self):
        if normalize_city(self.job_city.currentText()) in ("", ALL_CITIES) or not self.title_edit.text().strip() or not self.company_edit.text().strip():
            QMessageBox.warning(self, "Вакансия", "Укажите название, компанию и город.")
            return
        if not parse_time(self.time_edit.text()):
            QMessageBox.warning(self, "Время смены", TIME_ERROR)
            return
        if not parse_days(self.day_edit.text()):
            QMessageBox.warning(self, "Дни смены", "Введите дни через запятую, например «Пн, Ср», или «Ежедневно».")
            return
        self.accept()


# =====================================================================
# ДИАЛОГ ПОДРОБНОСТЕЙ ВАКАНСИИ (ССЫЛКА-ИСТОЧНИК, КОНТАКТЫ, ИИ-ОБОСНОВАНИЕ)
# =====================================================================
class ShiftDetailDialog(QDialog):
    def __init__(self, shift_data: dict, parent=None):
        super().__init__(parent)
        self.shift_data = shift_data
        self.setWindowTitle(f"{shift_data['title']} — Источник: {shift_data['platform']}")
        self.setMinimumWidth(560)
        self.resize(660, min(655, QApplication.primaryScreen().availableGeometry().height() - 70))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setSpacing(12)
        layout.setContentsMargins(6, 4, 12, 6)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        title = QLabel(f"{shift_data['title']}")
        title.setObjectName("SectionTitle")
        title.setWordWrap(True)
        heading = QHBoxLayout()
        heading.addWidget(company_mark(shift_data))
        heading.addWidget(title, 1)
        layout.addLayout(heading)

        badge_row = QHBoxLayout()
        badge_row.addWidget(label(shift_data["salary_text"], "JobTitle"))
        badge_row.addStretch()
        available = bool(shift_data["matched_free_days"])
        if shift_data["live"]:
            status = "Согласуйте время" if shift_data["flexible"] else "По расписанию" if available else "Проверьте график"
            badge_row.addWidget(label(status, "Match" if available else "Unavailable"))
        elif available:
            badge_row.addWidget(label(f"Совпадение {shift_data['match_pct']}%", "Match"))
        else:
            badge_row.addWidget(label("Вне расписания", "Unavailable"))
        layout.addLayout(badge_row)
        times = label(shift_hours(shift_data), "SectionTitle")
        times.setWordWrap(True)
        layout.addWidget(times)
        if available:
            note = "Подходит по времени из профиля" if shift_data["uses_profile"] else "Подходит по расписанию"
            layout.addWidget(label(note, "MutedText"))
        if shift_data["excluded_days"]:
            reasons = "\n".join(f"{day} — {reason}" for day, reason in shift_data["excluded_days"].items())
            conflicts = label("Почему не подходят другие дни\n" + reasons if available else reasons, "MutedText")
            conflicts.setWordWrap(True)
            layout.addWidget(conflicts)

        info_box = QFrame()
        info_box.setObjectName("Card")
        info_l = QVBoxLayout(info_box)
        company = label(f"{shift_data['company']}  ·  {shift_data['city']}", "JobTitle")
        company.setWordWrap(True)
        info_l.addWidget(company)
        demo = "  ·  Демо" if shift_data["is_demo"] else ""
        info_l.addWidget(label(f"{shift_data['category']}  ·  {shift_data['platform']}{demo}", "MutedText"))
        if shift_data["contact_phone"] or shift_data["contact_person"]:
            contact = QLabel(f"{shift_data['contact_person']}   {shift_data['contact_phone']}")
            contact.setWordWrap(True)
            info_l.addWidget(contact)
        layout.addWidget(info_box)
        desc = label(shift_data["description"] or "", "MutedText")
        desc.setWordWrap(True)
        layout.addWidget(desc)
        if shift_data["live"] and available:
            info = label(shift_data["explanation"] + " Добавление в календарь не отправляет отклик.", "Note")
            info.setWordWrap(True)
            layout.addWidget(info)
        if available and not shift_data["live"]:
            why = QPushButton("Почему мне подходит эта смена?")
            why.setCheckable(True)
            why.setObjectName("LinkBtn")
            layout.addWidget(why, 0, Qt.AlignLeft)
            analysis = QFrame()
            analysis.setObjectName("Card")
            factors = QGridLayout(analysis)
            for index, (name, value, weight) in enumerate(shift_data["factors"]):
                factors.addWidget(QLabel(name), index, 0)
                factors.addWidget(label(f"{value:g} из 5  ×  {weight:.0%}", "MutedText"), index, 1)
                factors.addWidget(label(f"{value * weight:.2f}", "AccentText"), index, 2)
            text = label(shift_data["score_detail"] + "\nОплата — 1 балл за 2 000 ₸, до 5 баллов. Лёгкость — 6 минус нагрузка.", "MutedText")
            text.setWordWrap(True)
            factors.addWidget(text, 4, 0, 1, 3)
            analysis.hide()
            why.toggled.connect(analysis.setVisible)
            layout.addWidget(analysis)
        links = QHBoxLayout()
        if shift_data["source_url"]:
            source = QPushButton("Открыть источник ↗")
            source.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(shift_data["source_url"])))
            links.addWidget(source)
        if shift_data["contact_phone"]:
            copy = QPushButton("Копировать телефон")
            copy.clicked.connect(self.copy_contact)
            links.addWidget(copy)
        links.addStretch()
        layout.addLayout(links)
        layout.addStretch()
        actions = QHBoxLayout()
        if available:
            self.day = QComboBox()
            self.day.addItems(shift_data["matched_free_days"])
            if shift_data["options"]:
                self.day.currentTextChanged.connect(
                    lambda day: times.setText(f"Возможное окно · {day} · {shift_data['options'][day]}")
                )
            actions.addWidget(self.day)
            plan = QPushButton("В расписание")
            plan.setObjectName("PrimaryBtn")
            plan.clicked.connect(self.add_to_week)
            actions.addWidget(plan)
        actions.addStretch()
        close = QPushButton("Закрыть")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        outer.addLayout(actions)

    def add_to_week(self):
        workspace = self.parent()
        ok, message = workspace.backend.plan_shift(
            workspace.user_data["email"], self.shift_data["id"], self.day.currentText()
        )
        if not ok:
            QMessageBox.warning(self, "Расписание", message)
            return
        self.accept()
        workspace.switch_page(2)
        workspace.schedule_tabs.setCurrentIndex(0)

    def copy_contact(self):
        QApplication.clipboard().setText(f"{self.shift_data['contact_person']} — {self.shift_data['contact_phone']}")
        QMessageBox.information(self, "Скопировано", "Контакты работодателя скопированы в буфер обмена!")


# =====================================================================
# ЭКРАН 1: АВТОРИЗАЦИЯ, РЕГИСТРАЦИЯ И ВОССТАНОВЛЕНИЕ ПАРОЛЯ
# =====================================================================
class AuthScreen(QWidget):
    def __init__(self, backend: ExpertSystemBackend, on_login_success):
        super().__init__()
        self.backend = backend
        self.on_login_success = on_login_success
        self.init_ui()

    def init_ui(self):
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(22, 22, 22, 22)
        root_layout.setSpacing(0)
        self.setObjectName("AuthCard")
        self.setAttribute(Qt.WA_StyledBackground)
        scene = Landscape()
        scene.setMaximumWidth(800)
        intro = QVBoxLayout(scene)
        intro.setContentsMargins(32, 32, 20, 0)
        wordmark = QLabel("ϟ  SHIFT")
        wordmark.setStyleSheet("color: white; font-size: 23px; font-weight: 800;")
        intro.addWidget(wordmark)
        intro.addSpacing(30)
        headline = QLabel("Работа в ритме\nтвоей учёбы")
        headline.setStyleSheet("font-size: 36px; font-weight: 700; color: white;")
        intro.addWidget(headline)
        intro.addSpacing(10)
        caption = QLabel("Смены по всему Казахстану\nи удалённая работа.")
        caption.setStyleSheet("font-size: 17px; color: #f5f3ff;")
        intro.addWidget(caption)
        intro.addStretch()
        root_layout.addWidget(scene, 1)
        card = QFrame()
        card.setFixedWidth(480)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(50, 12, 40, 0)
        card_layout.addWidget(ThemeButton(), 0, Qt.AlignRight)
        card_layout.addStretch()
        self.auth_stack = QStackedWidget()
        self.auth_stack.addWidget(self._build_login_page())
        self.auth_stack.addWidget(self._build_register_page())
        self.auth_stack.addWidget(self._build_recovery_page())
        card_layout.addWidget(self.auth_stack)

        card_layout.addStretch()
        root_layout.addStretch()
        root_layout.addWidget(card)
        root_layout.addStretch()
        root_layout.setStretch(0, 10)
        root_layout.setStretch(1, 1)
        root_layout.setStretch(3, 1)

    def _build_login_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        lbl = QLabel("Вход в SHIFT")
        lbl.setObjectName("SectionTitle")
        layout.addWidget(lbl)

        self.login_email = QLineEdit()
        self.login_email.setPlaceholderText("name@example.com")

        self.login_pass = QLineEdit()
        self.login_pass.setEchoMode(QLineEdit.Password)
        self.login_pass.setPlaceholderText("Введите пароль")
        self.login_pass.returnPressed.connect(self.handle_login)

        login_btn = QPushButton("Войти")
        login_btn.setObjectName("PrimaryBtn")
        login_btn.clicked.connect(self.handle_login)

        demo = QPushButton("Открыть деморежим")
        demo.setToolTip("Профиль со встроенным примером расписания")
        demo.clicked.connect(self.login_demo)

        links_row = QHBoxLayout()
        reg_link = QPushButton("Создать аккаунт")
        reg_link.setObjectName("LinkBtn")
        reg_link.clicked.connect(lambda: self.auth_stack.setCurrentIndex(1))

        rec_link = QPushButton("Забыли пароль?")
        rec_link.setObjectName("LinkBtn")
        rec_link.clicked.connect(lambda: self.auth_stack.setCurrentIndex(2))

        links_row.addWidget(reg_link)
        links_row.addStretch()
        links_row.addWidget(rec_link)

        layout.addWidget(label("Электронная почта", "MutedText"))
        layout.addWidget(self.login_email)
        layout.addWidget(label("Пароль", "MutedText"))
        layout.addWidget(self.login_pass)
        layout.addSpacing(6)
        layout.addWidget(login_btn)
        layout.addLayout(links_row)
        layout.addSpacing(10)
        layout.addWidget(demo)
        return page

    def _build_register_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        lbl = QLabel("Создать аккаунт")
        lbl.setObjectName("SectionTitle")
        layout.addWidget(lbl)

        self.reg_name = QLineEdit()
        self.reg_name.setPlaceholderText("Имя и фамилия")

        self.reg_email = QLineEdit()
        self.reg_email.setPlaceholderText("Email (например: student@example.invalid)")

        self.reg_group = QLineEdit("ДЕМО")
        self.reg_group.setPlaceholderText("Учебная группа")

        self.reg_pass = QLineEdit()
        self.reg_pass.setEchoMode(QLineEdit.Password)
        self.reg_pass.setPlaceholderText("Придумайте пароль (минимум 6 символов)")

        self.confirm_pass = QLineEdit()
        self.confirm_pass.setEchoMode(QLineEdit.Password)
        self.confirm_pass.setPlaceholderText("Повторите пароль")
        reg_btn = QPushButton("Зарегистрироваться")
        reg_btn.setObjectName("SuccessBtn")
        reg_btn.clicked.connect(self.handle_register)

        back_btn = QPushButton("← Вернуться ко входу")
        back_btn.setObjectName("LinkBtn")
        back_btn.clicked.connect(lambda: self.auth_stack.setCurrentIndex(0))

        layout.addWidget(self.reg_name)
        layout.addWidget(self.reg_email)
        layout.addWidget(self.reg_group)
        layout.addWidget(self.reg_pass)
        layout.addWidget(self.confirm_pass)
        layout.addWidget(reg_btn)
        layout.addWidget(back_btn)
        return page

    def _build_recovery_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        lbl = QLabel("Сброс пароля")
        lbl.setObjectName("SectionTitle")
        layout.addWidget(lbl)

        self.rec_email = QLineEdit()
        self.rec_email.setPlaceholderText("Введите ваш Email")

        send_code_btn = QPushButton("Отправить код подтверждения")
        send_code_btn.setObjectName("SecondaryBtn")
        send_code_btn.clicked.connect(self.handle_send_code)

        self.rec_code = QLineEdit()
        self.rec_code.setPlaceholderText("6-значный код из письма")

        self.rec_new_pass = QLineEdit()
        self.rec_new_pass.setEchoMode(QLineEdit.Password)
        self.rec_new_pass.setPlaceholderText("Новый пароль (от 6 символов)")

        reset_btn = QPushButton("Сбросить и сохранить пароль")
        reset_btn.setObjectName("PrimaryBtn")
        reset_btn.clicked.connect(self.handle_reset_password)

        back_btn = QPushButton("← Вернуться ко входу")
        back_btn.setObjectName("LinkBtn")
        back_btn.clicked.connect(lambda: self.auth_stack.setCurrentIndex(0))

        layout.addWidget(self.rec_email)
        layout.addWidget(send_code_btn)
        layout.addWidget(self.rec_code)
        layout.addWidget(self.rec_new_pass)
        layout.addWidget(reset_btn)
        layout.addWidget(back_btn)
        return page

    def handle_login(self):
        ok, res = self.backend.authenticate_user(self.login_email.text(), self.login_pass.text())
        if ok:
            self.on_login_success(res)
        else:
            QMessageBox.warning(self, "Ошибка входа", res)

    def login_demo(self):
        demo = self.backend.get_user_profile("demo@shift.invalid")
        if demo and demo["role"] == "student":
            self.backend.log_action(demo["email"], "Вход в систему", "Учебный режим")
            self.on_login_success(dict(demo, _demo_session=True))
        else:
            QMessageBox.warning(self, "Деморежим", "Демо-профиль недоступен.")

    def handle_register(self):
        email_val = self.reg_email.text().strip()
        pass_val = self.reg_pass.text()
        if pass_val != self.confirm_pass.text():
            QMessageBox.warning(self, "Регистрация", "Пароли не совпадают.")
            return
        ok, msg = self.backend.register_user(
            self.reg_name.text(),
            email_val,
            pass_val,
            self.reg_group.text()
        )
        if ok:
            QMessageBox.information(self, "Успешно", msg)
            self.login_email.setText(email_val)
            self.login_pass.clear()
            self.reg_pass.clear()
            self.confirm_pass.clear()
            self.auth_stack.setCurrentIndex(0)
        else:
            QMessageBox.warning(self, "Ошибка регистрации", msg)

    def handle_send_code(self):
        ok, msg = self.backend.generate_recovery_code(self.rec_email.text())
        if ok:
            QMessageBox.information(self, "Восстановление", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def handle_reset_password(self):
        ok, msg = self.backend.reset_password_with_code(
            self.rec_email.text(),
            self.rec_code.text(),
            self.rec_new_pass.text()
        )
        if ok:
            QMessageBox.information(self, "Пароль обновлён", msg)
            self.auth_stack.setCurrentIndex(0)
        else:
            QMessageBox.warning(self, "Ошибка", msg)


# =====================================================================
# ЭКРАН 2: ГЛАВНОЕ РАБОЧЕЕ ОКНО ПРИЛОЖЕНИЯ (8 ПОЛНОЦЕННЫХ МОДУЛЕЙ)
# =====================================================================
class MainWorkspace(QWidget):
    def __init__(self, backend: ExpertSystemBackend, user_data: dict, on_logout):
        super().__init__()
        self.backend = backend
        self.user_data = user_data
        self.is_demo_session = bool(user_data.get("_demo_session"))
        self.on_logout = on_logout
        self.nav_buttons = []
        self.location = backend.search_city(user_data["email"])
        self.init_ui()

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- БОКОВАЯ ПАНЕЛЬ НАВИГАЦИИ ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(202)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(16, 20, 16, 20)
        sb_layout.setSpacing(4)

        sb_layout.addLayout(brand())
        sb_layout.addSpacing(18)
        self.is_admin = self.user_data.get("role") == "admin"
        sections = [
            ("Главная", "home"), ("Вакансии", "work"), ("Расписание", "calendar"),
            ("Аналитика", "chart"), ("Профиль", "user"),
        ]
        if self.is_admin:
            sections.append(("Управление", "settings"))
        for idx, (title, glyph) in enumerate(sections):
            btn = tool_button("  " + title, glyph, "NavBtnActive" if idx == 0 else "NavBtn")
            btn.clicked.connect(lambda checked=False, i=idx: self.switch_page(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)
        sb_layout.addStretch()
        helper = tool_button("  Помощник", "chat", "NavBtn")
        helper.clicked.connect(self.open_assistant)
        sb_layout.addWidget(helper)
        sb_layout.addWidget(ThemeButton())
        sb_layout.addSpacing(18)
        self.user_badge = QLabel(self.user_data["full_name"].removesuffix(" (Администратор)"))
        self.user_badge.setWordWrap(True)
        self.user_badge.setToolTip(self.user_data["email"])
        sb_layout.addWidget(self.user_badge)
        sb_layout.addWidget(label("Администратор" if self.is_admin else "Студент", "MutedText"))
        sb_layout.addSpacing(6)
        logout_btn = QPushButton("Выйти")
        logout_btn.setObjectName("SecondaryBtn")
        logout_btn.clicked.connect(self.on_logout)
        sb_layout.addWidget(logout_btn)

        main_layout.addWidget(sidebar)

        # --- ПРАВАЯ РАБОЧАЯ ОБЛАСТЬ ---
        right_container = QWidget()
        right_container.setObjectName("WorkspaceBody")
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(66)
        tb_layout = QHBoxLayout(topbar)
        tb_layout.setContentsMargins(24, 0, 24, 0)

        self.header_title = label("", "PageTitle")
        date = QLocale("ru_RU").toString(QDate.currentDate(), "dddd, d MMMM")
        self.header_status = label(date.capitalize(), "MutedText")
        tb_layout.addWidget(self.header_title, 1)
        tb_layout.addWidget(self.header_status)
        tb_layout.addSpacing(12)
        self.city = city_box(self.location, self.backend.catalog_cities(), search=True)
        self.city.setFixedWidth(188)
        self.city.setAccessibleName("Город поиска")
        self.city.activated.connect(self.apply_city)
        self.city.lineEdit().editingFinished.connect(self.apply_city)
        tb_layout.addWidget(self.city)
        right_layout.addWidget(topbar)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_dashboard_page())
        self.pages.addWidget(self._build_shifts_page())
        self.pages.addWidget(self._build_schedule_page())
        analytics = QTabWidget()
        analytics.addTab(self._build_expert_page(), "Сравнение смен")
        analytics.addTab(self._build_export_page(), "Отчёты")
        self.pages.addWidget(analytics)
        profile = QTabWidget()
        profile.addTab(self._build_profile_page(), "Резюме")
        profile.addTab(self._build_history_page(), "История")
        profile.addTab(self._build_help_page(), "О проекте")
        self.pages.addWidget(profile)
        if self.is_admin:
            self.pages.addWidget(self._build_admin_page())
        self.fade = QGraphicsOpacityEffect(self.pages)
        self.pages.setGraphicsEffect(self.fade)
        self.fade.setOpacity(1)
        self.animation = QPropertyAnimation(self.fade, b"opacity", self)
        self.animation.setDuration(175)
        self.animation.setStartValue(.45)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.finished.connect(lambda: self.fade.setEnabled(False))
        self.fade.setEnabled(False)
        right_layout.addWidget(self.pages)
        main_layout.addWidget(right_container)

        for table in self.findChildren(QTableWidget):
            table.verticalHeader().hide()
            table.verticalHeader().setDefaultSectionSize(44)
            table.setShowGrid(False)
            table.setWordWrap(True)
            table.horizontalHeader().sectionResized.connect(table.resizeRowsToContents)
        for spin in self.findChildren(QSpinBox):
            spin.setButtonSymbols(QSpinBox.PlusMinus)
        self.refresh_all_views()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "pages"):
            self.update_title()

    def update_title(self):
        index = self.pages.currentIndex()
        name = self.user_data["full_name"].split(" (")[0].strip()
        if self.user_data["email"] in ("demo@shift.invalid", "sample@shift.invalid") and name:
            name = name.split()[-1]
        heading = f"Здравствуйте, {name}" if index == 0 else self.nav_buttons[index].text().strip()
        self.city.setVisible(index in (0, 1))
        show_date = self.width() >= 1120
        self.header_status.setVisible(show_date)
        available = self.width() - 254 - (200 if self.city.isVisibleTo(self) else 0) - (186 if show_date else 0)
        self.header_title.setText(self.header_title.fontMetrics().elidedText(heading, Qt.ElideRight, max(150, available)))

    def apply_city(self):
        city = normalize_city(self.city.currentText())
        if not city:
            self.city.setCurrentText(self.location)
            return
        if city != self.location:
            self.backend.set_search_city(self.user_data["email"], city)
            self.location = city
            self.sources.delay.start(800)
            self.city.setCurrentText(city)
            self.refresh_all_views()

    def open_assistant(self):
        if not hasattr(self, "assistant"):
            self.assistant = Assistant(self, ShiftDetailDialog)
        self.assistant.exec()

    def switch_page(self, index):
        changed = self.pages.currentIndex() != index
        self.pages.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setObjectName("NavBtnActive" if i == index else "NavBtn")
            refresh_icon(button)
            button.style().unpolish(button)
            button.style().polish(button)
        self.refresh_all_views()
        if changed:
            self.animation.stop()
            self.fade.setEnabled(True)
            self.animation.start()

    @staticmethod
    def segmented(options, parent=None):
        frame = QFrame(parent)
        frame.setObjectName("Segment")
        row = QHBoxLayout(frame)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        group = QButtonGroup(frame)
        for index, text in enumerate(options):
            button = QPushButton(text)
            button.setCheckable(True)
            group.addButton(button, index)
            row.addWidget(button, 1)
        group.button(0).setChecked(True)
        return frame, group

    def _build_dashboard_page(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        hero = QFrame()
        hero.setObjectName("DashboardHero")
        hero_layout = QGridLayout(hero)
        hero_layout.setContentsMargins(24, 18, 24, 18)
        hero_layout.setHorizontalSpacing(20)
        hero_layout.setVerticalSpacing(6)
        hero_layout.setColumnStretch(0, 1)
        self.window_day = label("", "HeroContext")
        self.window_hours = label("", "HeroTitle")
        self.window_hours.setWordWrap(True)
        self.find_shift = QPushButton()
        self.find_shift.setObjectName("HeroButton")
        self.find_shift.clicked.connect(self.open_jobs)
        self.income_value = label("", "HeroStat")
        self.income_value.setToolTip("Сумма за запланированные смены")
        hero_layout.addWidget(self.window_day, 0, 0)
        hero_layout.addWidget(label("Доход по плану", "HeroContext"), 0, 1, Qt.AlignRight)
        hero_layout.addWidget(self.window_hours, 1, 0)
        hero_layout.addWidget(self.income_value, 1, 1, Qt.AlignTop | Qt.AlignRight)
        hero_layout.setRowMinimumHeight(2, 46)
        hero_layout.addWidget(self.find_shift, 2, 0, Qt.AlignBottom | Qt.AlignLeft)
        layout.addWidget(hero)

        heading = QHBoxLayout()
        heading.addWidget(label("Смены по расписанию", "SectionTitle"))
        self.matches_count = label("", "MutedText")
        heading.addWidget(self.matches_count)
        heading.addStretch()
        calendar = tool_button(" Расписание", "calendar", "LinkBtn")
        calendar.clicked.connect(lambda: self.switch_page(2))
        heading.addWidget(calendar)
        layout.addLayout(heading)
        days, self.dashboard_days = self.segmented(("Все дни", *SHORT_DAYS))
        for idx, name in enumerate(DAYS, 1):
            self.dashboard_days.button(idx).setAccessibleName(name)
        self.dashboard_days.idClicked.connect(self.select_day)
        layout.addWidget(days)
        self.recommendations = QVBoxLayout()
        self.recommendations.setSpacing(8)
        layout.addLayout(self.recommendations)
        layout.addStretch()
        scroll.setWidget(body)
        return scroll

    @staticmethod
    def jobs_on_day(jobs, index):
        if not index:
            return jobs
        day = DAYS[index - 1]
        return [dict(job, matched_free_days=[day]) for job in jobs if day in job["matched_free_days"]]

    def select_day(self, index):
        today = QDate.currentDate().dayOfWeek() - 1
        day = index - 1 if index else today
        if not index:
            ordered_days = ((today + offset) % 7 for offset in range(7))
            day = next((candidate for candidate in ordered_days if self.week_plan.days[candidate].available()), today)
        prefix = "Сегодня · " if day == today else ""
        self.window_day.setText(f"{prefix}{DAYS[day].lower() if prefix else DAYS[day]} · Время для работы")
        windows = self.week_plan.days[day].available()
        hours = "  ·  ".join(format_time(window) for window in windows[:2])
        if len(windows) > 2:
            hours += f"  ·  +{len(windows) - 2}"
        self.hero_day = day + 1 if windows else 0
        self.find_shift.setText("Подобрать смену  →" if windows else "Открыть вакансии  →")
        self.window_hours.setText(hours or "Свободных окон нет")
        self.window_hours.setToolTip("\n".join(map(format_time, windows)))
        jobs = self.jobs_on_day(self.matches, index)
        self.matches_count.setText(str(len(jobs)) if jobs else "")
        preview = jobs[:4]
        empty = ("Выберите другой день или откройте каталог, чтобы найти вакансии с уточняемым графиком."
                 if index else "Добавьте время для работы в расписании или проверьте вакансии в каталоге.")
        self.fill_jobs(self.recommendations, preview, empty)

    def open_jobs(self):
        self.reset_filters(refresh=False)
        self.job_modes.button(1 if self.hero_day else 0).setChecked(True)
        self.job_day.setCurrentIndex(self.hero_day)
        self.switch_page(1)

    def _build_shifts_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 18)
        layout.setSpacing(10)
        modes, self.job_modes = self.segmented(("Все вакансии", "По расписанию", "Избранное"))
        mode_row = QHBoxLayout()
        mode_row.addWidget(modes)
        mode_row.addStretch()
        self.job_day = QComboBox()
        self.job_day.addItems(["Любой день", *DAYS])
        self.job_day.setAccessibleName("День смены")
        self.job_day.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.job_day.currentIndexChanged.connect(self.queue_job_refresh)
        self.job_day.hide()
        mode_row.addWidget(self.job_day)
        self.job_modes.idClicked.connect(self.switch_job_mode)
        layout.addLayout(mode_row)

        bar = QHBoxLayout()
        self.shift_search_input = QLineEdit()
        self.shift_search_input.setClearButtonEnabled(True)
        self.shift_search_input.setPlaceholderText("Профессия или компания")
        self.shift_search_input.setAccessibleName("Поиск по вакансиям")
        self.shift_search_input.textChanged.connect(self.queue_job_refresh)
        self.shift_search_input.returnPressed.connect(self.refresh_shifts_view)
        bar.addWidget(self.shift_search_input, 1)
        self.job_refresh = QTimer(page)
        self.job_refresh.setSingleShot(True)
        self.job_refresh.setInterval(180)
        self.job_refresh.timeout.connect(self.refresh_shifts_view)
        self.filters_button = tool_button(" Фильтры", "filter", "SecondaryBtn")
        self.filters_button.setCheckable(True)
        bar.addWidget(self.filters_button)
        if self.is_admin:
            add = QPushButton("+ Вакансия")
            add.setObjectName("PrimaryBtn")
            add.clicked.connect(self.handle_add_shift)
            bar.addWidget(add)
        layout.addLayout(bar)

        self.filters = QFrame()
        self.filters.setObjectName("Filters")
        fields = QHBoxLayout(self.filters)
        self.shift_platform_combo = QComboBox()
        self.shift_platform_combo.addItems(["Все платформы", "hh.kz", "OLX.kz", "Kaspi.kz (Работа)", "SHIFT"])
        self.shift_cat_combo = QComboBox()
        self.shift_cat_combo.addItems(["Все категории", "HoReCa", "Доставка", "IT и дизайн", "Retail и промо",
                                       "Events и клубы", "Другое"])
        self.shift_sort_combo = QComboBox()
        self.shift_sort_combo.addItems(["По совпадению", "По оплате (убыв.)", "По оплате (возр.)", "По гибкости (убыв.)"])
        for combo, name in ((self.shift_cat_combo, "Категория"), (self.shift_platform_combo, "Источник"),
                            (self.shift_sort_combo, "Сортировка")):
            combo.setAccessibleName(name)
            combo.currentIndexChanged.connect(self.queue_job_refresh)
            fields.addWidget(combo, 1)
        reset = QPushButton("Сбросить")
        reset.setObjectName("LinkBtn")
        reset.clicked.connect(lambda: self.reset_filters())
        fields.addWidget(reset)
        self.filters.hide()
        self.filters_button.toggled.connect(self.filters.setVisible)
        layout.addWidget(self.filters)

        self.result_count = label("", "MutedText")
        self.sources = SourceStatus(self)
        results_bar = QHBoxLayout()
        results_bar.addWidget(self.result_count, 1)
        results_bar.addWidget(self.sources)
        layout.addLayout(results_bar)
        self.shifts_scroll = QScrollArea()
        self.shifts_scroll.setWidgetResizable(True)
        self.shifts_scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        self.shifts_grid = QVBoxLayout(body)
        self.shifts_grid.setContentsMargins(0, 0, 4, 0)
        self.shifts_grid.setSpacing(8)
        self.shifts_grid.setAlignment(Qt.AlignTop)
        self.shifts_scroll.setWidget(body)
        layout.addWidget(self.shifts_scroll, 1)
        return page

    def queue_job_refresh(self):
        self.job_refresh.start()

    def reset_filters(self, *, refresh=True):
        self.shift_search_input.clear()
        self.shift_platform_combo.setCurrentIndex(0)
        self.shift_cat_combo.setCurrentIndex(0)
        self.shift_sort_combo.setCurrentIndex(0)
        self.job_day.setCurrentIndex(0)
        if refresh:
            self.refresh_shifts_view()

    def switch_job_mode(self, index):
        self.reset_filters(refresh=False)
        self.refresh_shifts_view()

    def refresh_shifts_view(self, *, keep_position=False):
        self.job_refresh.stop()
        mode = self.job_modes.checkedId()
        saved = mode == 2
        available = mode == 1
        self.job_day.setVisible(available)
        previous_size = getattr(self, "jobs_visible", 0) if keep_position else 0
        scrollbar = self.shifts_scroll.verticalScrollBar()
        offset = scrollbar.value() if keep_position else 0
        shifts = self.backend.search_shifts(
            query=self.shift_search_input.text(), category=self.shift_cat_combo.currentText(),
            platform=self.shift_platform_combo.currentText(), sort_by=self.shift_sort_combo.currentText(),
            user_skills=self.user_data["skills"], user_email=self.user_data["email"],
            include_unavailable=not available, plan=self.week_plan,
            city=ALL_CITIES if saved else self.location, favorites_only=saved,
        )
        if not self.is_demo_session:
            shifts = [s for s in shifts if not s["is_demo"]]
        self.catalog_jobs = self.jobs_on_day(shifts, self.job_day.currentIndex()) if available else shifts
        summary = "Все города" if saved else self.location
        if not saved and self.location not in (ALL_CITIES, REMOTE):
            summary += " и удалённо"
        self.result_count.setText(f"{summary}   ·   Найдено {len(self.catalog_jobs)}")
        empty = ("Нажмите сердечко в карточке, чтобы сохранить вакансию."
                 if saved else "Попробуйте другой запрос, день или город.")
        self.jobs_visible = min(len(self.catalog_jobs), max(24, previous_size))
        self.fill_jobs(self.shifts_grid, self.catalog_jobs[:self.jobs_visible], empty)
        self.add_more_button()
        self.shifts_grid.activate()
        scrollbar.setValue(offset)

    def add_more_button(self):
        left = len(self.catalog_jobs) - self.jobs_visible
        if left:
            self.more_jobs = QPushButton(f"Показать ещё {min(24, left)}")
            self.more_jobs.clicked.connect(self.show_more_jobs)
            self.shifts_grid.addWidget(self.more_jobs, 0, Qt.AlignHCenter)

    def show_more_jobs(self):
        self.shifts_grid.removeWidget(self.more_jobs)
        self.more_jobs.hide()
        self.more_jobs.deleteLater()
        more = self.catalog_jobs[self.jobs_visible:self.jobs_visible + 24]
        for job in more:
            self.shifts_grid.addWidget(self.job_row(job))
        self.jobs_visible += len(more)
        self.add_more_button()

    def fill_jobs(self, layout, shifts, empty):
        while layout.count():
            widget = layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        if not shifts:
            placeholder = QFrame()
            placeholder.setObjectName("Card")
            content = QVBoxLayout(placeholder)
            content.setContentsMargins(20, 18, 20, 18)
            title = "Ничего не найдено"
            if layout is self.recommendations:
                title = "На выбранные дни смен пока нет"
            elif self.job_modes.checkedId() == 2:
                title = "Избранное пока пусто"
            content.addWidget(label(title, "EmptyTitle"))
            message = label(empty, "MutedText")
            message.setWordWrap(True)
            content.addWidget(message)
            layout.addWidget(placeholder)
        for shift in shifts:
            layout.addWidget(self.job_row(shift))

    def job_row(self, shift):
        card = QFrame()
        card.setObjectName("ShiftCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(14)
        row.addWidget(company_mark(shift))
        details = QVBoxLayout()
        details.setSpacing(5)
        title = label(shift["title"], "JobTitle")
        title.setWordWrap(True)
        details.addWidget(title)
        demo = "  ·  Демо" if shift["is_demo"] else ""
        employer = shift["company"]
        if shift["live"] and employer != shift["platform"]:
            employer += "  ·  " + shift["platform"]
        meta = label(f"{employer}  ·  {shift['city']}{demo}", "MutedText")
        meta.setWordWrap(True)
        details.addWidget(meta)
        hours = label(shift_hours(shift), "MutedText")
        hours.setWordWrap(True)
        details.addWidget(hours)
        row.addLayout(details, 1)
        numbers = QVBoxLayout()
        pay = label(f"{shift['salary_num']:,} ₸".replace(",", " "), "JobTitle")
        if shift["live"]:
            amount = shift["salary_text"].split(", на руки")[0].split(", до вычета")[0]
            pay.setText(amount.replace(" - ", " – ").replace(" 000", "\u00a0000").replace(" за ", "\nза "))
            pay.setMaximumWidth(194)
            pay.setWordWrap(True)
        pay.setToolTip(shift["salary_text"])
        numbers.addWidget(pay, 0, Qt.AlignRight)
        if shift["live"]:
            if shift["matched_free_days"]:
                score = label("Согласовать" if shift["flexible"] else "По расписанию", "Match")
            else:
                score = label("Уточнить" if not shift["time_window"] else "Занято", "Unavailable")
        elif shift["matched_free_days"]:
            score = label(f"{shift['match_pct']}%", "Match")
            score.setToolTip("Совпадение с профилем и расписанием")
        else:
            score = label("Занято", "Unavailable")
        numbers.addWidget(score, 0, Qt.AlignRight)
        row.addLayout(numbers)
        heart = tool_button("", "heart-filled" if shift["favorite"] else "heart")
        heart.setFixedSize(34, 36)
        heart.setCheckable(True)
        heart.setChecked(shift["favorite"])
        refresh_icon(heart)
        action = "Убрать из избранного" if shift["favorite"] else "В избранное"
        heart.setToolTip(action)
        heart.setAccessibleName(f"{action} · {shift['title']}")
        heart.clicked.connect(lambda checked: self.toggle_saved(shift["id"], checked))
        row.addWidget(heart)
        detail = QPushButton("Подробнее")
        detail.clicked.connect(lambda: ShiftDetailDialog(shift, self).exec())
        row.addWidget(detail)
        if self.is_admin:
            remove = tool_button("", "delete")
            remove.setToolTip("Удалить вакансию")
            remove.clicked.connect(lambda: self.handle_delete_shift_by_id(shift["id"]))
            row.addWidget(remove)
        return card

    def toggle_saved(self, shift_id, enabled):
        self.backend.set_favorite(self.user_data["email"], shift_id, enabled)
        self.refresh_all_views(keep_jobs_position=True)

    def handle_add_shift(self):
        dlg = AddShiftDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        city = normalize_city(dlg.job_city.currentText())
        ok, msg = self.backend.add_shift_to_catalog(
            dlg.title_edit.text(), dlg.company_edit.text(), dlg.cat_combo.currentText(),
            dlg.platform_combo.currentText(), dlg.url_edit.text(), dlg.contact_person_edit.text(),
            dlg.contact_phone_edit.text(), dlg.salary_spin.value(), dlg.time_edit.text(),
            dlg.day_edit.text(), dlg.flex_spin.value(), dlg.load_spin.value(), dlg.rel_spin.value(),
            dlg.desc_edit.toPlainText(), self.user_data["email"], city=city, logo=dlg.logo
        )
        if not ok:
            QMessageBox.warning(self, "Вакансия", msg)
            return
        if self.city.findText(city) < 0:
            self.city.addItem(city)
        self.city.setCurrentText(city)
        self.apply_city()
        self.job_modes.button(0).setChecked(True)
        self.reset_filters()
        self.switch_page(1)

    def handle_delete_shift_by_id(self, shift_id):
        if QMessageBox.question(self, "Удаление", "Удалить вакансию из каталога?") == QMessageBox.Yes:
            self.backend.delete_shift_from_catalog(shift_id, self.user_data["email"])
            self.refresh_all_views()

    def import_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Фото расписания", "", "Изображения (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            PhotoReview(self, path).exec()

    def _build_schedule_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        self.schedule_hint = label("", "MutedText")
        self.schedule_hint.setWordWrap(True)
        heading.addWidget(self.schedule_hint, 1)
        photo = tool_button(" Импорт фото", "photo", "SecondaryBtn")
        photo.clicked.connect(self.import_photo)
        heading.addWidget(photo)
        add = QPushButton("+ Событие")
        add.setObjectName("PrimaryBtn")
        add.clicked.connect(lambda: self.edit_schedule_event())
        heading.addWidget(add)
        layout.addLayout(heading)

        self.schedule_tabs = QTabWidget()
        week = QWidget()
        week_layout = QVBoxLayout(week)
        week_layout.setContentsMargins(16, 12, 16, 12)
        legend = QHBoxLayout()
        for title, (bg, fg) in WeekTimeline.COLORS.items():
            badge = QLabel(title if title != "Свободно" else "Для работы")
            badge.setStyleSheet(f"background: {bg}; color: {fg}; padding: 4px 10px; border-radius: 9px; font-size: 13px;")
            legend.addWidget(badge)
        legend.addStretch()
        self.schedule_count = label("", "MutedText")
        legend.addWidget(self.schedule_count)
        week_layout.addLayout(legend)
        self.week_view = WeekTimeline()
        week_layout.addWidget(self.week_view, 1)
        self.schedule_tabs.addTab(week, "Неделя")

        events = QWidget()
        event_layout = QVBoxLayout(events)
        event_layout.setContentsMargins(12, 10, 12, 12)
        controls = QHBoxLayout()
        self.event_filter = QComboBox()
        self.event_filter.addItem("Все события", None)
        for event_type, name in (("Учёба", "Учёба"), ("Работа", "Работа"),
                                 ("Свободно", "Время для работы"), ("Отдых", "Отдых")):
            self.event_filter.addItem(name, event_type)
        self.event_filter.setAccessibleName("Тип события")
        self.event_filter.currentIndexChanged.connect(self.refresh_schedule_table)
        controls.addWidget(self.event_filter)
        controls.addStretch()
        self.edit_event_btn = QPushButton("Изменить")
        self.edit_event_btn.clicked.connect(self.edit_selected_event)
        controls.addWidget(self.edit_event_btn)
        self.delete_event_btn = QPushButton("Удалить")
        self.delete_event_btn.setObjectName("DangerBtn")
        self.delete_event_btn.clicked.connect(self.delete_selected_event)
        controls.addWidget(self.delete_event_btn)
        event_layout.addLayout(controls)
        self.events_empty = label("В этом разделе ещё нет событий.", "MutedText")
        event_layout.addWidget(self.events_empty)
        self.events_table = QTableWidget(0, 5)
        self.events_table.setHorizontalHeaderLabels(["День", "Время", "Тип", "Событие", "Примечание"])
        header = self.events_table.horizontalHeader()
        for column in (0, 1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        for column in (3, 4):
            header.setSectionResizeMode(column, QHeaderView.Stretch)
        self.events_table.setAlternatingRowColors(True)
        self.events_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.events_table.setSelectionMode(QTableWidget.SingleSelection)
        self.events_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.events_table.itemSelectionChanged.connect(self.update_event_actions)
        self.events_table.cellDoubleClicked.connect(lambda *_: self.edit_selected_event())
        event_layout.addWidget(self.events_table, 1)
        self.schedule_tabs.addTab(events, "События")
        layout.addWidget(self.schedule_tabs, 1)
        return page

    def selected_event(self):
        selected = self.events_table.selectedItems()
        if selected:
            return self.event_rows[selected[0].row()]
        return None

    def update_event_actions(self):
        record = self.selected_event()
        self.edit_event_btn.setEnabled(record is not None and record[3] != "Работа")
        self.delete_event_btn.setEnabled(record is not None)

    def refresh_schedule_table(self):
        selection = self.selected_event()
        rows = self.backend.get_schedule_by_tab(self.user_data["email"], self.event_filter.currentData())
        rows.sort(key=lambda row: (parse_days(row[1]) or [7], parse_time(row[2]) or (0, 0)))
        self.events_table.blockSignals(True)
        self.events_table.clearSelection()
        self.events_table.setRowCount(len(rows))
        self.event_rows = rows
        for index, record in enumerate(rows):
            item_id, day, slot, kind, title, details = record
            interval = parse_time(slot)
            hours = format_time(interval) if interval else slot or "Уточните время"
            for column, value in enumerate((day, hours, kind, title, details)):
                item = QTableWidgetItem(value or "")
                item.setToolTip(value or "")
                self.events_table.setItem(index, column, item)
            if selection and item_id == selection[0]:
                self.events_table.selectRow(index)
        self.events_table.blockSignals(False)
        self.events_table.resizeRowsToContents()
        self.events_empty.setVisible(not rows)
        self.update_event_actions()

    def show_schedule_events(self, kind=None):
        filter_index = self.event_filter.findData(kind)
        self.event_filter.setCurrentIndex(max(0, filter_index))
        self.schedule_tabs.setCurrentIndex(1)

    def edit_selected_event(self):
        record = self.selected_event()
        if record and record[3] != "Работа":
            self.edit_schedule_event(record)

    def edit_schedule_event(self, record=None):
        dialog = QDialog(self)
        dialog.setWindowTitle("Изменить событие" if record else "Новое событие")
        dialog.setMinimumWidth(455)
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(18, 18, 18, 18)
        form = QFormLayout()
        outer.addLayout(form)
        kind = QComboBox()
        kind.addItems(["Учёба", "Свободно", "Отдых"])
        day = QComboBox()
        day.addItems(DAYS)
        day.setCurrentIndex(QDate.currentDate().dayOfWeek() - 1)
        time_range = TimeRange((14, 0), (18, 0))
        title = QLineEdit()
        title.setPlaceholderText("Например, математика")
        details = QLineEdit()
        details.setPlaceholderText("Аудитория или заметка")
        error = label("", "Unavailable")
        error.setWordWrap(True)
        error.hide()
        item_id = None
        if record:
            item_id, saved_day, saved_slot, saved_kind, saved_title, saved_details = record
            if not parse_time(saved_slot):
                error.setText("Уточните время в этой записи.")
                error.show()
            else:
                time_range.set_interval(parse_time(saved_slot))
            if saved_day not in DAYS:
                day.addItem(saved_day)
            day.setCurrentText(saved_day)
            kind.setCurrentText(saved_kind)
            title.setText(saved_title)
            details.setText(saved_details)
        elif self.schedule_tabs.currentIndex() == 1 and self.event_filter.currentData() not in (None, "Работа"):
            kind.setCurrentText(self.event_filter.currentData())

        for name, widget in (("Название", title), ("Тип", kind), ("День", day),
                             ("Время", time_range), ("Примечание", details)):
            form.addRow(name, widget)
        outer.addWidget(error)
        buttons = QDialogButtonBox()
        save = buttons.addButton("Сохранить", QDialogButtonBox.AcceptRole)
        save.setObjectName("PrimaryBtn")
        buttons.addButton("Отмена", QDialogButtonBox.RejectRole)
        buttons.rejected.connect(dialog.reject)

        def submit():
            ok, message = self.backend.add_schedule_item(
                self.user_data["email"], day.currentText(), time_range.text(),
                kind.currentText(), title.text(), details.text(), item_id=item_id,
            )
            if ok:
                dialog.accept()
            else:
                error.setText(message)
                error.show()

        buttons.accepted.connect(submit)
        outer.addWidget(buttons)
        title.setFocus()
        if dialog.exec() == QDialog.Accepted:
            if self.schedule_tabs.currentIndex() == 1 and self.event_filter.currentData():
                self.show_schedule_events(kind.currentText())
            self.refresh_all_views()

    def delete_selected_event(self):
        record = self.selected_event()
        if record is None:
            return
        if QMessageBox.question(self, "Удалить событие", f"Удалить «{record[4]}» из расписания?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.backend.delete_schedule_item(record[0], self.user_data["email"])
            self.refresh_all_views()

    # -----------------------------------------------------------------
    # ВКЛАДКА 3: ЭКСПЕРТНАЯ ОЦЕНКА (WSM) И ПРАВИЛА «ЕСЛИ–ТО»
    # -----------------------------------------------------------------
    def _build_expert_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(12)

        input_card = QFrame()
        input_card.setObjectName("Card")
        in_layout = QVBoxLayout(input_card)

        lbl = QLabel("Оцените смену от 1 до 5")
        lbl.setObjectName("SectionTitle")
        in_layout.addWidget(lbl)

        form_row = QHBoxLayout()
        self.exp_name_input = QLineEdit(self.user_data["full_name"])
        self.exp_name_input.setPlaceholderText("Имя эксперта")

        self.exp_alt_combo = QComboBox()
        self.exp_alt_combo.addItem("Смена велокурьера (Kaspi.kz / Яндекс)", 1)
        self.exp_alt_combo.addItem("Смена бариста HoReCa (hh.kz / Coffee Boom)", 2)
        self.exp_alt_combo.addItem("Junior Web-дизайнер (hh.kz / IT-студия)", 3)

        self.spin_sal = QSpinBox()
        self.spin_sal.setRange(1, 5)
        self.spin_sal.setValue(4)
        self.spin_sal.setPrefix("Оплата: ")

        self.spin_flex = QSpinBox()
        self.spin_flex.setRange(1, 5)
        self.spin_flex.setValue(5)
        self.spin_flex.setPrefix("Гибкость: ")

        self.spin_load = QSpinBox()
        self.spin_load.setRange(1, 5)
        self.spin_load.setValue(2)
        self.spin_load.setToolTip("1 — лёгкая работа, 5 — высокая утомляемость")
        self.spin_load.setPrefix("Нагрузка: ")

        self.spin_rel = QSpinBox()
        self.spin_rel.setRange(1, 5)
        self.spin_rel.setValue(4)
        self.spin_rel.setPrefix("Профиль: ")
        self.spin_rel.setToolTip("Соответствие специальности")

        calc_btn = QPushButton("Рассчитать WSM")
        calc_btn.setObjectName("PrimaryBtn")
        calc_btn.clicked.connect(self.handle_expert_calc)

        form_row.addWidget(self.exp_name_input)
        form_row.addWidget(self.exp_alt_combo)
        in_layout.addLayout(form_row)
        scores = QHBoxLayout()
        for field in (self.spin_sal, self.spin_flex, self.spin_load, self.spin_rel, calc_btn):
            scores.addWidget(field)
        in_layout.addLayout(scores)
        layout.addWidget(input_card)

        self.expert_table = QTableWidget(0, 3)
        self.expert_table.setHorizontalHeaderLabels(["Рейтинг", "Альтернатива (Вакансия)", "Взвешенный балл (WSM)"])
        self.expert_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.expert_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.expert_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.expert_table.setAlternatingRowColors(True)
        layout.addWidget(self.expert_table, 1)
        self.chart_title = label("", "MutedText")
        layout.addWidget(self.chart_title)
        self.bars = []
        chart = QHBoxLayout()
        for tag in ("Велокурьер", "Бариста", "Веб-дизайнер"):
            col = QVBoxLayout()
            caption = label(tag, "MutedText")
            bar = QProgressBar()
            bar.setRange(0, 500)
            bar.setTextVisible(False)
            bar.setFixedHeight(9)
            bar.setStyleSheet("QProgressBar {border:0; background:#d8d9ea; border-radius:4px;} QProgressBar::chunk {background:#7761ef; border-radius:4px;}")
            col.addWidget(caption)
            col.addWidget(bar)
            chart.addLayout(col)
            self.bars.append((caption, bar))
        layout.addLayout(chart)

        rules_card = QFrame()
        rules_card.setObjectName("HighlightCard")
        r_layout = QVBoxLayout(rules_card)
        r_lbl = QLabel("Как получен результат")
        r_lbl.setObjectName("SectionTitle")
        self.rules_output = QTextEdit()
        self.rules_output.setReadOnly(True)
        self.rules_output.setPlaceholderText(
            "WSM — сумма средних оценок по критериям с учётом их весов. "
            "Рейтинг сравнивает условия работы. Вакансии дополнительно проходят проверку по времени."
        )
        self.rules_output.setMaximumHeight(130)
        r_layout.addWidget(r_lbl)
        r_layout.addWidget(self.rules_output)
        layout.addWidget(rules_card)

        return page

    def handle_expert_calc(self):
        expert = self.exp_name_input.text().strip() or self.user_data["full_name"]
        alt_id = self.exp_alt_combo.currentData()
        alt_name = self.exp_alt_combo.currentText()

        s_sal = self.spin_sal.value()
        s_flex = self.spin_flex.value()
        s_load = self.spin_load.value()
        s_rel = self.spin_rel.value()

        self.backend.save_expert_score(expert, alt_id, 1, s_sal)
        self.backend.save_expert_score(expert, alt_id, 2, s_flex)
        self.backend.save_expert_score(expert, alt_id, 3, s_load)
        self.backend.save_expert_score(expert, alt_id, 4, s_rel)
        result = dict(self.backend.calculate_weighted_scores()).get(alt_name, 0)
        self.backend.log_action(self.user_data["email"], "Экспертная оценка", f"{alt_name} — WSM {result:.2f} / 5")

        rules = self.backend.evaluate_expert_system_rules(alt_name, s_flex, s_load, s_sal, s_rel)
        self.rules_output.setPlainText("\n".join(f"• {r}" for r in rules))
        self.refresh_all_views()

    def refresh_expert_table(self):
        rankings = self.backend.chart_data()
        stats = self.backend.get_expert_statistics()
        self.chart_title.setText(f"Оценок — {stats['total_records']}     Экспертов — {stats['total_experts']}     Чем ниже нагрузка, тем выше балл")
        for (caption, bar), (name, score) in zip(self.bars, rankings):
            caption.setText(f"{name.split(' (')[0]}   {score:.2f}")
            bar.setValue(round(score * 100))
        self.expert_table.setRowCount(len(rankings))
        for idx, (name, score) in enumerate(rankings):
            rank_item = QTableWidgetItem(f"#{idx + 1}")
            name_item = QTableWidgetItem(name)
            score_item = QTableWidgetItem(f"{score:.2f} / 5.00")
            if idx == 0:
                score_item.setFont(QFont("Inter", 10, QFont.DemiBold))
            self.expert_table.setItem(idx, 0, rank_item)
            self.expert_table.setItem(idx, 1, name_item)
            self.expert_table.setItem(idx, 2, score_item)

    # -----------------------------------------------------------------
    # ВКЛАДКА 4: ПРОФИЛЬ-РЕЗЮМЕ В СТИЛЕ HEADHUNTER (HH.KZ) + РЕКОМЕНДАЦИИ
    # -----------------------------------------------------------------
    def _build_profile_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(14)

        # Верхняя HH-шапка резюме
        hh_header = QFrame()
        hh_header.setObjectName("HighlightCard")
        hh_top = QHBoxLayout(hh_header)
        hh_top.setSpacing(16)

        initials = "".join(part[0] for part in self.user_data["full_name"].split()[:2])
        self.avatar = QLabel(initials.upper())
        self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setFixedSize(64, 64)
        self.avatar.setObjectName("Avatar")
        hh_top.addWidget(self.avatar)
        title_col = QVBoxLayout()
        self.hh_name_title = QLabel(f"{self.user_data['full_name']}")
        self.hh_name_title.setObjectName("SectionTitle")

        self.hh_pos_title = QLabel(f"{self.user_data.get('desired_position', 'Junior Web-дизайнер / Гибкая подработка')}  •  {self.user_data.get('desired_salary', 'от 6 500 тг/смена')}")
        self.hh_pos_title.setObjectName("AccentText")

        self.hh_meta_lbl = QLabel(f"{self.user_data['specialty']} ({self.user_data['group_name']})  |  г. {self.user_data.get('city', 'Астана')}  |  {self.user_data.get('job_search_status', 'Активно ищу подработку')}")
        self.hh_meta_lbl.setObjectName("MutedText")

        title_col.addWidget(self.hh_name_title)
        title_col.addWidget(self.hh_pos_title)
        title_col.addWidget(self.hh_meta_lbl)
        title_col.addWidget(label(self.user_data["email"], "MutedText"))
        hh_top.addLayout(title_col, 1)

        self.hh_pos_title.setWordWrap(True)
        self.hh_meta_lbl.setWordWrap(True)
        hh_top.addWidget(label(f"Рейтинг  {self.user_data['rating']} / 5", "Match"), 0, Qt.AlignVCenter)
        layout.addWidget(hh_header)

        prof_card = QFrame()
        prof_card.setObjectName("Card")
        p_layout = QVBoxLayout(prof_card)
        p_layout.setSpacing(8)

        p_title = QLabel("Моё резюме")
        p_title.setObjectName("SectionTitle")
        profile_heading = QHBoxLayout()
        profile_heading.addWidget(p_title, 1)
        edit_profile = QPushButton("Редактировать профиль")
        edit_profile.setObjectName("LinkBtn")
        profile_heading.addWidget(edit_profile)
        p_layout.addLayout(profile_heading)

        self.prof_name = QLineEdit(self.user_data["full_name"])
        self.prof_desired_pos = QLineEdit(self.user_data.get("desired_position", ""))
        self.prof_desired_sal = QLineEdit(self.user_data.get("desired_salary", ""))
        self.prof_city = city_box(self.user_data.get("city") or "Астана")
        self.prof_group = QLineEdit(self.user_data["group_name"])
        self.prof_spec = QLineEdit(self.user_data["specialty"])

        self.prof_status = QComboBox()
        self.prof_status.addItems(["Активно ищу подработку", "Рассматриваю предложения", "Ищу только по выходным"])
        self.prof_status.setCurrentText(self.user_data.get("job_search_status", "Активно ищу подработку"))

        self.prof_window = QLineEdit(self.user_data["free_window"])
        self.prof_window.setPlaceholderText("Например, 14:00–20:00")
        self.prof_window.setToolTip("Действуют ежедневно, если не добавлено ни одного свободного окна. Пары и отдых всегда исключаются.")
        self.prof_skills = QLineEdit(self.user_data["skills"])
        self.prof_about = QTextEdit(self.user_data.get("about_me", ""))
        self.prof_about.setMaximumHeight(65)

        fields = QGridLayout()
        fields.setHorizontalSpacing(22)
        for index, (caption, field) in enumerate([
            ("Имя и фамилия", self.prof_name), ("Город", self.prof_city),
            ("Желаемая должность", self.prof_desired_pos), ("Ожидаемая оплата", self.prof_desired_sal),
            ("Группа", self.prof_group), ("Специальность", self.prof_spec),
            ("Часы работы по умолчанию", self.prof_window), ("Статус поиска", self.prof_status),
        ]):
            row, col = divmod(index, 2)
            fields.addWidget(label(caption, "MutedText"), row * 2, col)
            fields.addWidget(field, row * 2 + 1, col)
        p_layout.addLayout(fields)
        p_layout.addWidget(label("Навыки", "MutedText"))
        p_layout.addWidget(self.prof_skills)
        p_layout.addWidget(label("О себе", "MutedText"))
        p_layout.addWidget(self.prof_about)

        for field in prof_card.findChildren(QLineEdit):
            field.setCursorPosition(0)
        save_prof_btn = QPushButton("Сохранить резюме")
        save_prof_btn.setObjectName("SuccessBtn")
        save_prof_btn.clicked.connect(self.handle_save_profile)
        p_layout.addWidget(save_prof_btn)
        def start_edit():
            scroll.ensureWidgetVisible(self.prof_name)
            self.prof_name.setFocus()
            self.prof_name.selectAll()
        edit_profile.clicked.connect(start_edit)

        # Смена пароля
        p_layout.addSpacing(8)
        pw_lbl = QLabel("Безопасность и смена пароля")
        pw_lbl.setObjectName("SectionTitle")
        p_layout.addWidget(pw_lbl)

        pw_row = QHBoxLayout()
        self.old_pw_input = QLineEdit()
        self.old_pw_input.setEchoMode(QLineEdit.Password)
        self.old_pw_input.setPlaceholderText("Текущий пароль")

        self.new_pw_input = QLineEdit()
        self.new_pw_input.setEchoMode(QLineEdit.Password)
        self.new_pw_input.setPlaceholderText("Новый пароль (от 6 симв.)")

        change_pw_btn = QPushButton("Обновить пароль")
        change_pw_btn.setObjectName("PrimaryBtn")
        change_pw_btn.clicked.connect(self.handle_change_password)

        pw_row.addWidget(self.old_pw_input)
        pw_row.addWidget(self.new_pw_input)
        pw_row.addWidget(change_pw_btn)
        p_layout.addLayout(pw_row)

        layout.addWidget(prof_card)
        scroll.setWidget(container)
        return scroll

    def handle_save_profile(self):
        ok, msg = self.backend.update_user_profile(
            self.user_data["email"],
            self.prof_name.text(),
            self.prof_group.text(),
            self.prof_spec.text(),
            self.prof_desired_pos.text(),
            self.prof_desired_sal.text(),
            self.prof_city.currentText(),
            self.prof_about.toPlainText(),
            self.prof_skills.text(),
            self.prof_window.text(),
            self.prof_status.currentText()
        )
        if ok:
            self.user_data = self.backend.get_user_profile(self.user_data["email"])
            self.location = self.backend.search_city(self.user_data["email"])
            self.sources.delay.start(800)
            self.city.setCurrentText(self.location)
            self.hh_name_title.setText(f"{self.user_data['full_name']}")
            self.hh_pos_title.setText(f"{self.user_data['desired_position']}  •  {self.user_data['desired_salary']}")
            self.hh_meta_lbl.setText(f"{self.user_data['specialty']} ({self.user_data['group_name']})  |  г. {self.user_data['city']}  |  {self.user_data['job_search_status']}")
            self.avatar.setText("".join(part[0] for part in self.user_data["full_name"].split()[:2]).upper())
            self.user_badge.setText(self.user_data["full_name"].removesuffix(" (Администратор)"))
            self.refresh_all_views()
            QMessageBox.information(self, "Профиль обновлён", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def handle_change_password(self):
        ok, msg = self.backend.change_password(
            self.user_data["email"],
            self.old_pw_input.text(),
            self.new_pw_input.text()
        )
        if ok:
            self.old_pw_input.clear()
            self.new_pw_input.clear()
            QMessageBox.information(self, "Успешно", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    # -----------------------------------------------------------------
    # ВКЛАДКА 5: ИСТОРИЯ ДЕЙСТВИЙ ПОЛЬЗОВАТЕЛЯ
    # -----------------------------------------------------------------
    def _build_history_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(12)

        filter_card = QFrame()
        filter_card.setObjectName("Card")
        fl = QHBoxLayout(filter_card)

        self.hist_search = QLineEdit()
        self.hist_search.setPlaceholderText("Поиск по истории")
        self.hist_search.textChanged.connect(self.refresh_history_table)

        self.hist_type = QComboBox()
        self.hist_type.addItems([
            "Все действия", "Вход в систему", "Экспертная оценка",
            "Расписание", "Каталог смен", "Обновление профиля",
            "Экспорт отчёта", "Отправка Email"
        ])
        self.hist_type.currentIndexChanged.connect(self.refresh_history_table)

        refresh_btn = QPushButton("Обновить журнал")
        refresh_btn.setObjectName("SecondaryBtn")
        refresh_btn.clicked.connect(self.refresh_history_table)

        fl.addWidget(self.hist_search, 2)
        fl.addWidget(self.hist_type, 1)
        fl.addWidget(refresh_btn)
        layout.addWidget(filter_card)

        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(["ID", "Дата и время", "Пользователь", "Тип события", "Описание действия"])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.history_table.setColumnHidden(0, True)
        self.history_table.setColumnHidden(2, not self.is_admin)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.history_table)
        return page

    def refresh_history_table(self):
        rows = self.backend.get_action_history(
            self.hist_search.text(), self.hist_type.currentText(),
            user_email=None if self.is_admin else self.user_data["email"]
        )
        self.history_table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                self.history_table.setItem(r_idx, c_idx, QTableWidgetItem(str(val)))

    # -----------------------------------------------------------------
    # ВКЛАДКА 6: ФОРМИРОВАНИЕ ОТЧЁТОВ И ОТПРАВКА НА EMAIL
    # -----------------------------------------------------------------
    def _build_export_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(14)

        preview_card = QFrame()
        preview_card.setObjectName("Card")
        pv_l = QVBoxLayout(preview_card)
        pv_title = QLabel("Предпросмотр отчёта")
        pv_title.setObjectName("SectionTitle")
        self.report_preview = QTextEdit()
        self.report_preview.setReadOnly(True)
        pv_l.addWidget(pv_title)
        pv_l.addWidget(self.report_preview)
        layout.addWidget(preview_card, 1)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        exp_card = QFrame()
        exp_card.setObjectName("Card")
        ex_l = QVBoxLayout(exp_card)
        ex_l.addWidget(QLabel("<b>Сохранение отчёта на диск</b>"))
        self.export_format_combo = QComboBox()
        self.export_format_combo.addItems(["Текстовый отчёт (*.txt)", "Таблица CSV (*.csv)", "HTML Отчёт (*.html)"])
        export_btn = QPushButton("Экспортировать в файл...")
        export_btn.setObjectName("SuccessBtn")
        export_btn.clicked.connect(self.handle_export_file)
        ex_l.addWidget(self.export_format_combo)
        ex_l.addWidget(export_btn)
        ex_l.addStretch()

        mail_card = QFrame()
        mail_card.setObjectName("Card")
        ml = QVBoxLayout(mail_card)
        ml.addWidget(QLabel("<b>Отправка отчёта на электронную почту</b>"))
        self.mail_to_input = QLineEdit(self.user_data["email"])
        self.mail_to_input.setPlaceholderText("Email получателя")
        self.mail_subj_input = QLineEdit("Аналитический отчёт SHIFT — подбор смен и WSM-оценка")

        smtp_row = QHBoxLayout()
        self.smtp_host_input = QLineEdit()
        self.smtp_host_input.setPlaceholderText("Сервер SMTP")
        self.smtp_user_input = QLineEdit()
        self.smtp_user_input.setPlaceholderText("Логин SMTP")
        self.smtp_pass_input = QLineEdit()
        self.smtp_pass_input.setEchoMode(QLineEdit.Password)
        self.smtp_pass_input.setPlaceholderText("Пароль SMTP")
        smtp_row.addWidget(self.smtp_host_input)
        smtp_row.addWidget(self.smtp_user_input)
        smtp_row.addWidget(self.smtp_pass_input)

        send_mail_btn = QPushButton("Отправить отчёт по Email")
        send_mail_btn.setObjectName("PrimaryBtn")
        send_mail_btn.clicked.connect(self.handle_send_email)

        ml.addWidget(self.mail_to_input)
        ml.addWidget(self.mail_subj_input)
        ml.addLayout(smtp_row)
        ml.addWidget(send_mail_btn)

        bottom_row.addWidget(exp_card, 1)
        bottom_row.addWidget(mail_card, 2)
        layout.addLayout(bottom_row)
        return page

    def handle_export_file(self):
        fmt = self.export_format_combo.currentText()
        default_ext = ".csv" if "CSV" in fmt else (".html" if "HTML" in fmt else ".txt")
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Сохранить отчёт SHIFT", f"SHIFT_Report{default_ext}",
            "Text Files (*.txt);;CSV Files (*.csv);;HTML Files (*.html)"
        )
        if filepath:
            ok, msg = self.backend.export_report_to_file(filepath, fmt, self.user_data)
            if ok:
                QMessageBox.information(self, "Экспорт завершён", msg)
                self.refresh_history_table()
            else:
                QMessageBox.warning(self, "Ошибка экспорта", msg)

    def handle_send_email(self):
        ok, msg = self.backend.send_report_email(
            self.mail_to_input.text(),
            self.mail_subj_input.text(),
            self.user_data,
            self.smtp_host_input.text(),
            587,
            self.smtp_user_input.text(),
            self.smtp_pass_input.text()
        )
        if ok:
            QMessageBox.information(self, "Отчёт", msg)
            self.refresh_history_table()
        else:
            QMessageBox.warning(self, "Ошибка отправки", msg)

    # -----------------------------------------------------------------
    # ВКЛАДКА 7: О ПРОЕКТЕ И СПРАВКА
    # -----------------------------------------------------------------
    def _build_help_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)

        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        help_text = QTextEdit()
        help_text.setReadOnly(True)
        help_text.setHtml("""
        <h2>SHIFT · Подбор смен для студентов</h2>
        <p>Учебный проект SHIFT</p>
        <p>Системный анализ и теория принятия решений</p>
        <h3>Как подобрать смену</h3>
        <p>Заполните профиль и укажите навыки. В расписании отметьте занятия, свободное время и отдых.</p>
        <p>Смена должна полностью помещаться в свободное окно. Даже одна минута пересечения с учёбой или отдыхом исключает этот день.
        Если свободные окна не указаны, ежедневно действуют часы из профиля. Значок «+1» означает окончание на следующий день.</p>
        <p>В разделе «Вакансии» можно отобрать предложения по сфере, площадке и дню недели.
        Нажмите «Подробнее», чтобы увидеть условия, контакты и объяснение подбора.</p>
        <p>Выберите город сверху. Удалённые вакансии доступны из любого города. Отметка «Демо» означает учебный пример.
        Сердце сохраняет вакансию в избранное. В подробностях выберите день и нажмите «В расписание».
        Сумма на главной складывается из оплаты запланированных смен без чаевых и премий.</p>
        <h3>Как сравнить варианты</h3>
        <p>В разделе «Аналитика» оцените оплату, гибкость, нагрузку и релевантность.
        Система рассчитает взвешенную сумму средних оценок (WSM) и покажет сработавшие правила.
        Оценка условий и проверка времени выполняются отдельно. Высокий балл не отменяет ограничений расписания.</p>
        <p>На вкладке «Отчёты» результат можно сохранить в TXT, CSV или HTML.</p>
        """)
        cl.addWidget(help_text)
        layout.addWidget(card)
        return page


    # -----------------------------------------------------------------
    # ВКЛАДКА 8 (ТОЛЬКО ДЛЯ АДМИНА): УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ И КАТАЛОГОМ
    # -----------------------------------------------------------------
    def _build_admin_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)

        header_card = QFrame()
        header_card.setObjectName("Card")
        hl = QHBoxLayout(header_card)
        info_lbl = label("Пользователи", "SectionTitle")
        hl.addWidget(info_lbl)
        hl.addStretch()

        add_vac_btn = QPushButton("Добавить вакансию")
        add_vac_btn.setObjectName("SuccessBtn")
        add_vac_btn.clicked.connect(self.handle_add_shift)
        hl.addWidget(add_vac_btn)

        refresh_btn = QPushButton("Обновить список")
        refresh_btn.setObjectName("PrimaryBtn")
        refresh_btn.clicked.connect(self.refresh_admin_users_table)
        hl.addWidget(refresh_btn)

        layout.addWidget(header_card)

        self.admin_users_table = QTableWidget(0, 7)
        self.admin_users_table.setHorizontalHeaderLabels([
            "ID", "ФИО", "Email", "Роль", "Группа", "Город", "Дата регистрации"
        ])
        self.admin_users_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.admin_users_table.horizontalHeader().setStretchLastSection(True)
        self.admin_users_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.admin_users_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.admin_users_table)

        bottom_row = QHBoxLayout()
        del_user_btn = QPushButton("Удалить пользователя")
        del_user_btn.setObjectName("DangerBtn")
        del_user_btn.clicked.connect(self.handle_admin_delete_user)
        bottom_row.addStretch()
        bottom_row.addWidget(del_user_btn)
        layout.addLayout(bottom_row)

        return page

    def refresh_admin_users_table(self):
        if not hasattr(self, "admin_users_table"):
            return
        users = self.backend.get_all_users_for_admin()
        self.admin_users_table.setRowCount(len(users))
        for r_idx, row in enumerate(users):
            for c_idx, val in enumerate(row):
                text = "Админ" if (c_idx == 3 and val == "admin") else ("Пользователь" if c_idx == 3 else str(val or ""))
                self.admin_users_table.setItem(r_idx, c_idx, QTableWidgetItem(text))

    def handle_admin_delete_user(self):
        row = self.admin_users_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Выбор пользователя", "Выберите пользователя в таблице.")
            return
        user_id = int(self.admin_users_table.item(row, 0).text())
        email = self.admin_users_table.item(row, 2).text()
        ok, msg = self.backend.delete_user_by_admin(user_id, self.user_data["email"])
        if ok:
            QMessageBox.information(self, "Готово", msg)
            self.refresh_admin_users_table()
            self.refresh_history_table()
        else:
            QMessageBox.warning(self, "Ограничение", msg)

    # -----------------------------------------------------------------
    # ОБНОВЛЕНИЕ ВСЕХ ПРЕДСТАВЛЕНИЙ ИЗ БАЗЫ ДАННЫХ
    # -----------------------------------------------------------------
    def refresh_all_views(self, *, keep_jobs_position=False):
        self.update_title()
        self.week_plan = self.backend.get_week_plan(self.user_data["email"])
        shifts = self.backend.search_shifts(
            user_skills=self.user_data["skills"], user_email=self.user_data["email"],
            plan=self.week_plan, city=self.location,
        )
        self.week_view.set_plan(self.week_plan)
        income = self.backend.weekly_pay(self.user_data["email"])
        pay = f"{income:,} ₸".replace(",", " ")
        self.schedule_count.setText(f"За неделю  {pay}")
        source = "План на типовую неделю"
        if self.week_plan.uses_profile:
            hours = parse_time(self.user_data.get("free_window"))
            source = (f"Время для работы из профиля · {format_time(hours)} ежедневно"
                      if hours else "Добавьте время для работы, чтобы получать подходящие смены.")
        self.schedule_hint.setText(source)
        actual = [shift for shift in shifts if not shift["is_demo"]]
        self.matches = (actual or shifts) if self.is_demo_session else actual
        self.select_day(self.dashboard_days.checkedId())
        self.income_value.setText(pay)
        self.refresh_shifts_view(keep_position=keep_jobs_position)
        self.refresh_schedule_table()
        self.refresh_expert_table()
        self.refresh_history_table()
        if self.is_admin:
            self.refresh_admin_users_table()
        for table in self.findChildren(QTableWidget):
            table.verticalHeader().setMinimumSectionSize(42)
            table.resizeRowsToContents()
        self.report_preview.setPlainText(self.backend.generate_report_content(self.user_data))


# =====================================================================
# ГЛАВНОЕ ОКНО КОНТЕЙНЕРА (ПЕРЕКЛЮЧЕНИЕ АВТОРИЗАЦИИ И РАБОЧЕЙ СРЕДЫ)
# =====================================================================
class ShiftMainApplication(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(icon("bolt"))
        self.setWindowTitle("SHIFT · Вакансии и расписание")
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1240, screen.width() - 36), min(780, screen.height() - 52))
        self.setMinimumSize(960, 600)

        self.backend = ExpertSystemBackend()
        self.root_stack = QStackedWidget()
        self.root_stack.setObjectName("RootContainer")
        self.setCentralWidget(self.root_stack)

        self.auth_screen = AuthScreen(self.backend, self.enter_workspace)
        self.root_stack.addWidget(self.auth_screen)

    def enter_workspace(self, user_data: dict):
        self.workspace = MainWorkspace(self.backend, user_data, self.logout_to_auth)
        self.root_stack.addWidget(self.workspace)
        self.root_stack.setCurrentWidget(self.workspace)

    def logout_to_auth(self):
        if hasattr(self, "workspace"):
            if hasattr(self.workspace, "assistant"):
                self.workspace.assistant.reset()
                self.workspace.assistant.close()
            self.backend.end_session(self.workspace.user_data["email"])
            self.workspace.sources.timer.stop()
            self.workspace.sources.delay.stop()
            self.root_stack.removeWidget(self.workspace)
            self.workspace.deleteLater()
            del self.workspace
        for field in (self.auth_screen.login_pass, self.auth_screen.reg_pass, self.auth_screen.confirm_pass,
                      self.auth_screen.rec_code, self.auth_screen.rec_new_pass, self.auth_screen.login_email):
            field.clear()
        self.auth_screen.auth_stack.setCurrentIndex(0)
        self.root_stack.setCurrentWidget(self.auth_screen)


def main():
    app = QApplication(sys.argv)
    setup_app(app)
    def handle_error(kind, error, tb):
        if issubclass(kind, sqlite3.Error):
            QMessageBox.warning(None, "База данных", "Операция не завершена. Проверьте доступ к файлу базы и повторите попытку.")
        sys.__excepthook__(kind, error, tb)
    sys.excepthook = handle_error
    try:
        window = ShiftMainApplication()
        window.show()
        sys.exit(app.exec())
    except Exception:
        err_msg = traceback.format_exc()
        QMessageBox.critical(None, "Критическая ошибка запуска SHIFT", err_msg)
        sys.exit(1)


if __name__ == "__main__":
    main()

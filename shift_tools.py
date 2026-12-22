"""Local assistant, background sync and timetable review."""
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, QTextEdit, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog,
)
from shift_design import label, shift_hours
from shift_schedule import DAYS, format_time
from bs4 import BeautifulSoup
from shift_sources import sync, links, OLX, extract, store_jobs

POOL = ThreadPoolExecutor(3)


def background(owner, task, done):
    future = POOL.submit(task)
    timer = QTimer(owner)
    def check():
        if future.done():
            timer.stop()
            timer.deleteLater()
            done(future)
    timer.timeout.connect(check)
    timer.start(180)


class SourceStatus(QPushButton):
    def __init__(self, workspace):
        super().__init__("Источники")
        self.workspace = workspace
        self.setObjectName("LinkBtn")
        self.busy = False
        self.status = {}
        self.clicked.connect(self.show_sources)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.offline = os.getenv("SHIFT_OFFLINE") == "1"
        if not self.offline:
            self.timer.start(30 * 60 * 1000)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.refresh)
        if not self.offline:
            self.delay.start(700)
        else:
            self.setText("Источники · офлайн")

    def refresh(self):
        if self.busy or self.offline:
            return
        city = self.workspace.location
        db = self.workspace.backend.db_path
        self.busy = True
        self.setText("Обновление…")
        def finished(future):
            self.busy = False
            if city != self.workspace.location:
                self.refresh()
                return
            self.status = future.result() if not future.exception() else {}
            ok = sum(value.isdigit() for value in self.status.values())
            self.setText(f"Источники {ok}/3 · {datetime.now():%H:%M}")
            self.setToolTip("\n".join(f"{key} — {value}" for key, value in self.status.items()))
            self.workspace.refresh_all_views()
        background(self, lambda: sync(db, city), finished)

    def show_sources(self):
        dialog = QDialog(self.workspace)
        dialog.setWindowTitle("Источники вакансий")
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("Демо без сети. Для обновления запустите start.cmd." if self.offline else "Обновление каждые 30 минут при открытом профиле", "MutedText"))
        for source, url in links(self.workspace.location).items():
            row = QHBoxLayout()
            link = QPushButton(source + " ↗")
            link.clicked.connect(lambda checked=False, address=url: QDesktopServices.openUrl(QUrl(address)))
            row.addWidget(link)
            value = self.status.get(source, "Ожидание")
            row.addWidget(QLabel(f"Загружено {value}" if value.isdigit() else value))
            layout.addLayout(row)
        load = QPushButton("Импорт сохранённой страницы OLX")
        load.clicked.connect(self.import_html)
        layout.addWidget(load)
        refresh = QPushButton("Обновить сейчас")
        refresh.setEnabled(not self.busy and not self.offline)
        refresh.clicked.connect(dialog.accept)
        layout.addWidget(refresh)
        if dialog.exec():
            self.refresh()

    def import_html(self):
        path, _ = QFileDialog.getOpenFileName(self, "Страница поиска OLX", "", "HTML (*.html *.htm)")
        if not path:
            return
        try:
            jobs = extract(BeautifulSoup(Path(path).read_bytes(), "html.parser"), OLX, self.workspace.location)
            store_jobs(self.workspace.backend.db_path, OLX, jobs)
            self.workspace.refresh_all_views()
            QMessageBox.information(self, "OLX", f"Распознано объявлений для выбранного города — {len(jobs)}")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "OLX", str(error))


class PhotoReview(QDialog):
    def __init__(self, workspace, path):
        super().__init__(workspace)
        self.setWindowTitle("Импорт расписания")
        self.resize(720, 580)
        layout = QVBoxLayout(self)
        self.note = label("Распознаём на этом компьютере…", "SectionTitle")
        layout.addWidget(self.note)
        preview = QLabel()
        preview.setPixmap(QPixmap(path).scaled(640, 175, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        preview.setAlignment(Qt.AlignCenter)
        layout.addWidget(preview)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["День недели", "Время", "Предмет"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)
        controls = QHBoxLayout()
        for title, callback in [("+ Строка", lambda: self.add(["", "", ""])),
                                ("Убрать строку", lambda: self.table.removeRow(self.table.currentRow()))]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            controls.addWidget(button)
        self.save = QPushButton("Добавить пары")
        self.save.setEnabled(False)
        self.save.setObjectName("PrimaryBtn")
        self.save.clicked.connect(self.commit)
        controls.addWidget(self.save)
        layout.addLayout(controls)
        def recognize():
            command = [str(Path(sys.executable).with_name("python.exe")), str(Path(__file__).with_name("shift_ocr.py")), path]
            return json.loads(subprocess.check_output(command, timeout=45, creationflags=subprocess.CREATE_NO_WINDOW))
        background(self, recognize, self.review)

    def review(self, future):
        self.save.setEnabled(True)
        if future.exception():
            self.note.setText("Ошибка Windows OCR. Попробуйте чёткий снимок.")
            return
        rows, raw = future.result()
        self.note.setText(f"Найдено пар — {len(rows)}. Проверьте дни и часы.")
        self.note.setToolTip(raw)
        if not rows:
            self.note.setText("Пары не найдены. Попробуйте более чёткое фото с днями и часами.")
        for row in rows:
            self.add(row)

    def add(self, row):
        index = self.table.rowCount()
        self.table.insertRow(index)
        for col, value in enumerate(row):
            self.table.setItem(index, col, QTableWidgetItem(value))

    def commit(self):
        rows = [[self.table.item(i, j).text().strip() for j in range(3)] for i in range(self.table.rowCount())]
        if not rows:
            return
        try:
            count = self.parent().backend.import_classes(self.parent().user_data["email"], rows)
        except ValueError as error:
            QMessageBox.warning(self, "Проверьте расписание", str(error))
            return
        self.parent().refresh_all_views()
        self.parent().show_schedule_events("Учёба")
        self.accept()
        QMessageBox.information(self.parent(), "Расписание", f"Добавлено пар — {count}. Повторы пропущены.")


# Nearest-example intent classification using character trigrams.
EXAMPLES = {
    "pay": ["сколько я заработаю за неделю", "мой доход", "зарплата", "деньги", "сколько получу"],
    "free": ["свободные окна", "когда я свободен", "моё расписание", "когда могу работать", "сколько времени"],
    "jobs": ["найди работу", "подбери смену", "какие есть вакансии", "что мне подходит", "подработка"],
    "why": ["почему подходит", "как считается рейтинг", "оценка wsm", "как работает подбор"],
}


def grams(text):
    text = " " + text.lower().replace("ё", "е") + " "
    return {text[i:i+3] for i in range(len(text) - 2)}


def answer(ws, question):
    query = grams(question)
    score, intent = max((len(query & grams(sample)) / len(query | grams(sample)), key)
                        for key, samples in EXAMPLES.items() for sample in samples)
    day = next((i for i, name in enumerate(DAYS) if name[:4].lower() in question.lower()), None)
    if score < .1 and day is None:
        return "Спросите про смены, свободные окна, доход или оценку вариантов."
    if intent == "pay" and score >= .1:
        total = ws.backend.weekly_pay(ws.user_data["email"])
        pay = f"{total:,}".replace(",", " ")
        return f"План на неделю — {pay} ₸. Учитываю только известную ставку за смену, без премий."
    if intent == "why" and score >= .1:
        return ("Сначала проверяю график и исключаю пересечения с парами, отдыхом и работой. "
                "Для учебных смен веса такие: гибкость 35%, оплата 30%, лёгкость 20%, профиль 15%. "
                "Для внешних объявлений проверяю доступные часы без оценки неизвестных условий.")
    if intent == "free" or score < .1:
        lines = [DAYS[i] + " — " + (", ".join(map(format_time, plan.available())) or "нет окон")
                 for i, plan in enumerate(ws.week_plan.days) if day is None or i == day]
        return "\n".join(lines)
    jobs = ws.backend.search_shifts(user_email=ws.user_data["email"], city=ws.location, plan=ws.week_plan)
    matches = [j for j in jobs if not j["is_demo"] and (day is None or DAYS[day] in j["matched_free_days"])]
    if day is not None:
        matches = [dict(job, matched_free_days=[DAYS[day]]) for job in matches]
    return "\n\n".join(f"{job['title']} · {job['platform']}\n{shift_hours(job)}" +
                       (" · согласуйте время" if job["flexible"] else "") for job in matches[:3]) or (
        "Нет смен с подходящими часами. В вакансиях можно посмотреть предложения с неуточнённым графиком.")


class Assistant(QDialog):
    def __init__(self, ws):
        super().__init__(ws)
        self.setWindowTitle("Помощник SHIFT")
        self.resize(550, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(label("Чем помочь?", "PageTitle"))
        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        layout.addWidget(self.chat)
        choices = QHBoxLayout()
        for title in ("Подбери смену", "Свободные окна", "Мой доход"):
            chip = QPushButton(title)
            chip.clicked.connect(lambda checked=False, q=title: self.ask(q))
            choices.addWidget(chip)
        layout.addLayout(choices)
        self.question = QLineEdit()
        self.question.setPlaceholderText("Например, когда я свободен в пятницу?")
        self.question.returnPressed.connect(lambda: self.ask(self.question.text()))
        layout.addWidget(self.question)

    def ask(self, question):
        if not question.strip():
            return
        self.chat.append("")
        self.chat.insertPlainText(question + "\n\n" + answer(self.parent(), question) + "\n")
        self.chat.ensureCursorVisible()
        self.question.clear()


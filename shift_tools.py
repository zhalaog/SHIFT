"""Local assistant, background sync and timetable review."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog,
)
from shift_design import label
from shift_chat import Assistant
from shift_assistant import answer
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
        self.offline = workspace.is_demo_session or os.getenv("SHIFT_OFFLINE") == "1"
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
        layout.addWidget(label("Автообновление выключено. Для поиска в сети откройте свой профиль в обычном режиме." if self.offline else "Обновление каждые 30 минут при открытом профиле", "MutedText"))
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
            if getattr(sys, "frozen", False):
                command = [sys.executable, "--ocr", path]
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

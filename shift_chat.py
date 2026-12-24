"""Chat UI. Model output is display-only and is never executed as an action."""

import queue
import sqlite3
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from shift_assistant import Conversation, demo_mode, summary
from shift_design import icon, label, shift_hours
from shift_local_ai import LocalModel, available
from shift_schedule import DAYS


def generate(model, history, context, cancelled, events):
    try:
        for piece in model.stream(history, context, cancelled):
            if cancelled.is_set():
                return
            events.put(("text", piece))
    except Exception:
        events.put(
            ("error", "Локальная модель не ответила. Повтори вопрос или воспользуйся подбором смен.")
        )
    finally:
        events.put(("done", ""))


def button(title, callback, style=""):
    btn = QPushButton(title)
    btn.setAutoDefault(False)
    btn.setCursor(Qt.PointingHandCursor)
    if style:
        btn.setObjectName(style)
    btn.clicked.connect(callback)
    return btn


class Assistant(QDialog):
    def __init__(self, ws, detail_factory=None):
        super().__init__(ws)
        self.workspace = ws
        self.detail_factory = detail_factory
        self.setWindowTitle("Помощник SHIFT")
        self.setObjectName("AssistantDialog")
        self.setMinimumWidth(552)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(720, screen.width() - 50), min(745, screen.height() - 72))
        self.model = LocalModel()
        self.pending = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._flush)
        self.timer.setInterval(42)
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.setInterval(150000)
        self.idle.timeout.connect(self.model.stop)
        self.destroyed.connect(self.model.stop)
        QApplication.instance().aboutToQuit.connect(self.model.stop)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = QFrame()
        header.setObjectName("TopBar")
        top = QHBoxLayout(header)
        top.setContentsMargins(21, 15, 21, 15)
        mark = label("", "BotLogo")
        mark.setPixmap(icon("chat", "#ffffff").pixmap(23, 23))
        mark.setAlignment(Qt.AlignCenter)
        mark.setFixedSize(42, 42)
        mark.setStyleSheet("background:#5945d9;border-radius:14px;")
        top.addWidget(mark)
        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(label("Помощник SHIFT", "SectionTitle"))
        self.status = label("", "MutedText")
        head.addWidget(self.status)
        top.addLayout(head, 1)
        top.addWidget(button("Новый чат", self.reset))
        outer.addWidget(header)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = QWidget()
        # Use actual line wrapping, not the minimum width of all labels combined.
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        policy.setHeightForWidth(True)
        self.body.setSizePolicy(policy)
        self.feed = QVBoxLayout(self.body)
        self.feed.setContentsMargins(20, 18, 20, 16)
        self.feed.setSpacing(11)
        self.feed.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.body)
        outer.addWidget(self.scroll, 1)
        self.bottom = QFrame()
        self.bottom.setObjectName("Card")
        box = QVBoxLayout(self.bottom)
        box.setSpacing(10)
        box.setContentsMargins(18, 13, 18, 13)
        chips = QHBoxLayout()
        self.chips = []
        for title in ("Подбери смену", "Свободные окна", "Мой доход", "Ещё"):
            chip = button(title, lambda checked=False, q=title: self.ask(q))
            self.chips.append(chip)
            chips.addWidget(chip)
        chips.addStretch()
        box.addLayout(chips)
        entry = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setMaxLength(1200)
        self.question.setAccessibleName("Сообщение помощнику")
        self.question.setPlaceholderText("Напиши вопрос или уточни условия…")
        self.question.returnPressed.connect(self.submit)
        self.send = button("Отправить", self.submit, "PrimaryBtn")
        entry.addWidget(self.question, 1)
        entry.addWidget(self.send)
        box.addLayout(entry)
        hint = label("История хранится до выхода из профиля. Проверяй советы ИИ.", "MutedText")
        hint.setWordWrap(True)
        box.addWidget(hint)
        outer.addWidget(self.bottom)
        self.reset()

    def showEvent(self, event):
        super().showEvent(event)
        self._state(False)
        self.question.setFocus()
        self._scroll()

    def _state(self, waiting):
        mode = "Демо" if demo_mode(self.workspace) else "Личный профиль"
        llm = "Qwen3 · на устройстве" if available() else "Подбор без нейросети"
        self.status.setText(mode + "   ·   " + ("Пишет ответ…" if waiting else llm))
        self.send.setText("Стоп" if waiting else "Отправить")
        self.question.setEnabled(not waiting)
        for chip in self.chips:
            chip.setEnabled(not waiting)
        self.chips[-1].setVisible(self.dialogue.mode == "jobs" and self.dialogue.has_more)

    def reset(self):
        self._stop(False)
        self.idle.stop()
        self.model.stop()
        self.dialogue = Conversation()
        self.history = []
        self.question.clear()
        while self.feed.count():
            widget = self.feed.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        self._state(False)
        self._welcome()
        self.question.setFocus()

    def _welcome(self):
        self.intro = intro = QFrame()
        intro.setObjectName("Card")
        box = QVBoxLayout(intro)
        box.setContentsMargins(20, 19, 20, 18)
        box.setSpacing(9)
        box.addWidget(label("Когда тебе удобно работать?", "SectionTitle"))
        welcome = label(
            "Сверю часы с парами, сравню смены по оплате и покажу, сколько получится за неделю.",
            "MutedText",
        )
        welcome.setWordWrap(True)
        box.addWidget(welcome)
        for title in (
            "Найди смену на понедельник от 7 000 ₸",
            "Что есть удалённо?",
            "Как считается рейтинг?",
        ):
            box.addWidget(
                button(title, lambda checked=False, q=title: self.ask(q), "LinkBtn"), 0, Qt.AlignLeft
            )
        if available():
            box.addWidget(
                button(
                    "Помоги подготовиться к собеседованию",
                    lambda: self.ask("Дай три совета перед первым собеседованием."),
                    "LinkBtn",
                ),
                0,
                Qt.AlignLeft,
            )
        else:
            note = label(
                "Для свободного диалога закрой SHIFT и запусти setup_ai.cmd один раз.", "MutedText"
            )
            note.setWordWrap(True)
            box.addWidget(note)
        self.feed.addWidget(intro)

    def _scroll(self):
        QTimer.singleShot(0, self, self._bottom)
        QTimer.singleShot(45, self, self._bottom)

    def _bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _bubble(self, text, mine=False):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(44 if mine else 0, 0, 0 if mine else 34, 0)
        if mine:
            row.addStretch(1)
        bubble = QFrame()
        bubble.setObjectName("Mine" if mine else "Card")
        bubble.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        box = QVBoxLayout(bubble)
        box.setSpacing(6)
        box.setContentsMargins(15, 11, 15, 11)
        if mine:
            bubble.setMaximumWidth(min(415, max(130, self.fontMetrics().horizontalAdvance(text) + 55)))
            bubble.setStyleSheet(
                "#Mine {background:#5945d9;border-radius:15px;} #Mine QLabel {color:white;}"
            )
        else:
            box.addWidget(label("SHIFT", "AccentText"))
        content = label(text, "AnswerText")
        content.setWordWrap(True)
        content.setTextInteractionFlags(Qt.TextSelectableByMouse)
        content.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        box.addWidget(content)
        row.addWidget(bubble, 5)
        self.feed.addWidget(holder)
        self._scroll()
        return content

    def _card(self, job, index):
        card = QFrame()
        card.setObjectName("ShiftCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(15, 12, 15, 12)
        col = QVBoxLayout()
        col.setSpacing(4)
        title = label(f"{index}. {job['title']}", "JobTitle")
        title.setWordWrap(True)
        col.addWidget(title)
        times = label(shift_hours(job), "MutedText")
        times.setWordWrap(True)
        col.addWidget(times)
        details = label(
            job["salary_text"]
            + "  ·  "
            + ("Демо" if job["is_demo"] else job["platform"])
            + "  ·  "
            + job["city"],
            "AccentText",
        )
        details.setWordWrap(True)
        col.addWidget(details)
        row.addLayout(col, 1)
        days = tuple(DAYS.index(d) for d in job["matched_free_days"])
        open_btn = button("Подробнее", lambda: self.open_job(job["id"], days))
        open_btn.setAccessibleName("Открыть " + job["title"])
        row.addWidget(open_btn)
        self.feed.addWidget(card)

    def open_job(self, job_id, days):
        if self.pending:
            self._stop(True)
        try:
            self.workspace.refresh_all_views()
            job = self.dialogue.lookup(self.workspace, job_id, days)
            if not job:
                self._reply("Эти часы уже заняты или смена недоступна. Подберём другой вариант?")
                return
            dialog = self.detail_factory(job, self.workspace)
            accepted = dialog.exec() == QDialog.Accepted
            dialog.deleteLater()
            if accepted:
                self.workspace.refresh_all_views()
                self._reply(
                    "Смена добавлена в твой план. Отклик работодателю не отправлялся.\n"
                    + self.dialogue.respond(self.workspace, "Мой доход").text
                )
                self.dialogue = Conversation()
                self._state(False)
        except sqlite3.Error:
            self._reply("Не удалось прочитать расписание. Повтори попытку.")
        self._scroll()

    def submit(self):
        if self.pending:
            self._stop(True)
        else:
            self.ask(self.question.text())

    def _reply(self, text, jobs=()):
        self._bubble(text)
        for i, job in enumerate(jobs, 1):
            self._card(job, i)
        self.history.append(("assistant", "\n".join([text] + [summary(j) for j in jobs])))
        self.history = self.history[-16:]
        self._scroll()

    def ask(self, question):
        question = question.strip()
        if not question or self.pending:
            return
        self.question.clear()
        self.intro.hide()
        self._bubble(question, True)
        self.history.append(("user", question))
        while self.feed.count() > 65:
            old = self.feed.takeAt(1).widget()
            old.hide()
            old.deleteLater()
        try:
            result = self.dialogue.respond(self.workspace, question)
        except sqlite3.Error:
            self._reply("Не удалось прочитать данные профиля. Проверь доступ к базе и повтори вопрос.")
            return
        if result.generate and available():
            self.idle.stop()
            self.pending = threading.Event()
            self.events = queue.Queue()
            self.stream_text = ""
            self.output = self._bubble("Готовлю ответ на этом компьютере…")
            self._state(True)
            threading.Thread(
                target=generate,
                args=(self.model, self.history.copy(), result.context, self.pending, self.events),
                daemon=True,
            ).start()
            self.timer.start()
        else:
            self._reply(result.text, result.jobs)
            self._state(False)
            self.question.setFocus()

    def _flush(self):
        finished = False
        while not self.events.empty():
            kind, data = self.events.get_nowait()
            if kind == "done":
                finished = True
                break
            if kind == "error":
                self.stream_text += "\n" + data
            else:
                self.stream_text += data
        bar = self.scroll.verticalScrollBar()
        follow = bar.maximum() - bar.value() < 55
        if self.stream_text:
            self.output.setText(self.stream_text.strip())
        if finished:
            self.timer.stop()
            self.pending = None
            text = self.stream_text.strip() or "Ответ пуст. Попробуй переформулировать вопрос."
            self.output.setText(text)
            self.history.append(("assistant", text))
            self.history = self.history[-16:]
            self._state(False)
            self.question.setFocus()
            self.idle.start()
        if follow:
            self._scroll()

    def _stop(self, show):
        if self.pending:
            self.timer.stop()
            self.pending.set()
            self.pending = None
            self.model.stop()
            if show:
                text = (self.stream_text.strip() + "\n\nОтвет остановлен.").strip()
                self.output.setText(text)
                self.history.append(("assistant", text))
                self._state(False)
                self.question.setFocus()

    def done(self, result):
        self._stop(True)
        self.idle.stop()
        self.model.stop()
        super().done(result)

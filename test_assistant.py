"""Offline regression tests with a disposable database and real Qt widgets."""

import os
import tempfile
import unittest
from unittest.mock import patch

from main_shift_app import (
    QApplication,
    ShiftDetailDialog,
    ShiftMainApplication,
    setup_app,
)
from PySide6.QtCore import QTimer
from shift_assistant import Conversation, days_in, minimum
from shift_chat import Assistant
from shift_local_ai import messages


class ChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        setup_app(cls.app)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        env = patch.dict(os.environ, SHIFT_OFFLINE="1", SHIFT_DEMO="0")
        env.start()
        self.addCleanup(env.stop)
        self.win = ShiftMainApplication()
        self.addCleanup(self.win.close)
        self.win.auth_screen.login_demo()
        self.ws = self.win.workspace
        self.c = Conversation()

    def ask(self, text):
        return self.c.respond(self.ws, text)

    def test_demo_session(self):
        self.assertTrue(self.ws.is_demo_session)
        page = self.ask("Подбери смену")
        self.assertTrue(page.jobs and all(j["is_demo"] for j in page.jobs))
        self.assertIn("Демо", page.text)

    def test_regular_profile(self):
        self.ws.is_demo_session = False
        self.assertFalse(self.ask("Подбери смену").jobs)

    def test_filter_followup(self):
        self.ask("Подбери смену")
        self.ask("А в пятницу?")
        jobs = self.ask("Только от 7 000").jobs
        self.assertEqual(len(jobs), 3)
        self.assertTrue(
            all(j["salary_num"] >= 7000 and j["matched_free_days"] == ["Пятница"] for j in jobs)
        )
        self.assertFalse(self.c.has_more)
        self.assertFalse(self.ask("Ещё").jobs)
        self.assertIn("8 000", self.ask("Сравни варианты").text)

    def test_paging(self):
        seen = [j["id"] for j in self.ask("Подбери смену").jobs]
        for _ in range(3):
            seen.extend(j["id"] for j in self.ask("Ещё").jobs)
        self.assertEqual(len(set(seen)), 10)
        self.assertFalse(self.c.has_more)

    def test_projection(self):
        self.ask("Подбери смену на понедельник")
        self.assertIn("7 000", self.ask("Сколько заработаю, если выберу вторую?").text)
        self.assertIn(" 0 ₸", self.ask("Мой доход").text)

    def test_time_and_conflict(self):
        jobs = self.ask("В понедельник после 14:30 до 18:30 от 7 тыс").jobs
        self.assertEqual(len(jobs), 1)
        self.assertIn("Figma", jobs[0]["title"])
        self.assertIn("Четверг", self.ask("Почему первая не подходит в четверг?").text)
        self.assertFalse(self.ask("А в четверг?").jobs)
        self.assertTrue(self.ask("Сбрось фильтры").jobs)

    def test_reply_and_general_chat(self):
        self.ask("Найди смену на понедельник")
        draft = self.ask("Меня зовут Арман. Напиши отклик на первую вакансию.")
        self.assertIn("Арман", draft.text)
        self.assertIn("Figma", draft.text)
        for q in (
            "Как стать дизайнером?",
            "Расскажи анекдот",
            "Как меня зовут?",
            "2+2?",
            "Почему небо голубое?",
        ):
            self.assertTrue(self.ask(q).generate, q)
        self.assertIn("Figma", self.ask("Как пройти собеседование на первую вакансию?").context)
        self.assertNotIn(self.ws.user_data["email"], str(messages([("user", "Привет")])))

    def test_schedule_followup(self):
        self.assertIn("14:00", self.ask("Свободные окна в пятницу").text)
        self.assertIn("Суббота", self.ask("А в субботу?").text)
        self.assertEqual(days_in("с пятницы по понедельник"), (4, 5, 6, 0))
        self.assertEqual(minimum("после 14:30 от 7к"), 7000)

    def test_card_to_calendar(self):
        a = Assistant(self.ws, ShiftDetailDialog)
        self.addCleanup(a.close)
        a.show()
        a.ask("Подбери смену на понедельник от 7 000")
        job = a.dialogue.shown[0]
        QTimer.singleShot(40, lambda: self.app.activeModalWidget().add_to_week())
        a.open_job(job["id"], (0,))
        self.assertIn("9 000", a.history[-1][1])
        self.assertIn("9 000", self.ws.income_value.text())
        self.assertIsNone(a.dialogue.lookup(self.ws, job["id"], (0,)))
        a.open_job(job["id"], (0,))
        self.assertIn("заняты", a.history[-1][1])
        a.reset()
        self.assertEqual(a.history, [])

    def test_without_model(self):
        a = Assistant(self.ws, ShiftDetailDialog)
        self.addCleanup(a.close)
        with patch("shift_chat.available", return_value=False):
            a.ask("Как подготовиться к собеседованию?")
            self.assertIn("модель", a.history[-1][1])
            a.ask("Что есть удалённо?")
            self.assertTrue(a.dialogue.shown)
            self.assertTrue(all("Удал" in j["city"] for j in a.dialogue.shown))

"""Проверки сдаваемой версии SHIFT. Используется временная БД, SMTP подменён."""
import os
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from types import SimpleNamespace
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from shift_expert_module import ExpertSystemBackend
from shift_tools import answer
from shift_ocr import parse_words
from main_shift_app import QApplication, QMessageBox, ShiftMainApplication, setup_app


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        setup_app(cls.app)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        env = patch.dict(os.environ, SHIFT_OFFLINE="1", SHIFT_DEMO="1",
                         SHIFT_SMTP_HOST="", SHIFT_SMTP_USER="", SHIFT_SMTP_PASSWORD="")
        env.start()
        self.addCleanup(env.stop)
        self.b = ExpertSystemBackend()
        self.email = "demo@shift.invalid"
        self.temp_pw = secrets.token_urlsafe(16)
        self.profile = self.b.get_user_profile(self.email)

    def window(self):
        win = ShiftMainApplication()
        self.addCleanup(win.close)
        return win

    def test_registration_unique(self):
        self.assertTrue(self.b.register_user("Student", "student@example.org", self.temp_pw)[0])
        self.assertFalse(self.b.register_user("Student", "STUDENT@example.org", self.temp_pw)[0])
        self.assertFalse(self.b.authenticate_user("student@example.org", "wrong")[0])
        self.assertTrue(self.b.authenticate_user("student@example.org", self.temp_pw)[0])

    def test_profile_roundtrip(self):
        args = (self.email, "Тест", "ИС", "ИС", "Курьер", "7000", "Алматы", "", "Python")
        self.assertFalse(self.b.update_user_profile(*args, "25:00-13:10", "Поиск")[0])
        self.assertTrue(self.b.update_user_profile(*args, "13:00-16:00", "Поиск")[0])
        self.assertEqual(ExpertSystemBackend().get_user_profile(self.email)["city"], "Алматы")

    def test_gui_input(self):
        win = self.window()
        a = win.auth_screen
        with patch.object(QMessageBox, "warning") as warning:
            a.handle_login()
            self.assertIn("Email", warning.call_args.args[2])
            a.reg_pass.setText(self.temp_pw)
            a.confirm_pass.setText(self.temp_pw+"x")
            a.handle_register()
            self.assertIn("не совпадают", warning.call_args.args[2])
        self.assertEqual(win.root_stack.count(), 1)

    def test_gui_plan_logout(self):
        win = self.window()
        a = win.auth_screen
        a.login_demo()
        ws = win.workspace
        self.assertEqual(len(ws.nav_buttons), 5)
        ws.dashboard_days.button(7).click()
        self.assertIn("нет", ws.window_hours.text())
        ws.dashboard_days.button(1).click()
        ws.find_shift.click()
        self.assertEqual(ws.pages.currentIndex(), 1)
        self.assertEqual(ws.job_day.currentText(), "Понедельник")
        ws.shift_search_input.setText("Figma")
        ws.refresh_shifts_view()
        self.assertEqual(len(ws.catalog_jobs), 1)
        self.assertTrue(ws.backend.plan_shift(self.email, ws.catalog_jobs[0]["id"], "Понедельник")[0])
        ws.refresh_all_views()
        self.assertIn("9 000", ws.income_value.text())
        self.assertEqual(ws.catalog_jobs, [])
        self.assertEqual(ws.bars[0][1].value(), 445)
        win.logout_to_auth()
        self.assertFalse(a.login_pass.text())
        self.assertEqual(win.root_stack.count(), 1)

    def test_history_crud(self):
        self.assertTrue(self.b.add_schedule_item(self.email, "Среда","08:00–08:30","Учёба","Физика")[0])
        row = next(r for r in self.b.get_schedule_by_tab(self.email,"Учёба") if "Физика" in r)
        self.assertTrue(self.b.add_schedule_item(self.email, "Среда","08:00–08:35","Учёба","Лекция",item_id=row[0])[0])
        self.assertTrue(self.b.delete_schedule_item(row[0],self.email))
        self.assertTrue(self.b.get_action_history("физика",user_email=self.email))
        self.assertFalse(self.b.get_action_history("физика",user_email="other@example.org"))

    def test_wsm_load(self):
        self.assertEqual([v for _, v in self.b.chart_data()], [4.45, 4.05, 3.5])
        self.b.save_expert_score("Тест",3,3,5)
        self.assertEqual(self.b.chart_data()[0][1], 4.15)
        with self.assertRaises(ValueError):
            self.b.save_expert_score("Тест",3,3,6)

    def test_code_and_old_password(self):
        self.assertFalse(self.b.change_password(self.email, "wrong", self.temp_pw)[0])
        self.assertTrue(self.b.generate_recovery_code(self.email)[0])
        code = self.b.recovery_codes[self.email][0]
        self.assertFalse(self.b.reset_password_with_code(self.email,"000000",self.temp_pw)[0])
        self.assertTrue(self.b.reset_password_with_code(self.email, code, self.temp_pw)[0])
        self.assertFalse(self.b.reset_password_with_code(self.email, code, self.temp_pw)[0])
        self.assertTrue(self.b.authenticate_user(self.email, self.temp_pw)[0])

    @patch("shift_expert_module.smtplib.SMTP")
    def test_mail(self, smtp):
        send = self.b.send_report_email
        self.assertFalse(send("abc","test",self.profile)[0])
        self.assertIn("не отправлено",send("abc@example.org","test",self.profile)[1])
        self.assertEqual(len(list(Path("sent_emails").glob("*.txt"))),1)
        smtp.assert_not_called()
        args = ("abc@example.org","test",self.profile,"smtp.example.org",587,"user",self.temp_pw)
        self.assertTrue(send(*args)[0])
        server = smtp.return_value.__enter__.return_value
        server.send_message.assert_called_once()
        server.send_message.side_effect = OSError("offline")
        self.assertFalse(send(*args)[0])

    @patch("shift_expert_module.smtplib.SMTP")
    def test_code_delivery(self, smtp):
        self.email = "student@example.org"
        self.assertTrue(self.b.register_user("Student", self.email, self.temp_pw)[0])
        with patch.dict(os.environ, SHIFT_SMTP_HOST="smtp.example.org",SHIFT_SMTP_USER="demo",SHIFT_SMTP_PASSWORD=self.temp_pw):
            self.assertTrue(self.b.generate_recovery_code(self.email)[0])
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
            self.b.end_session(self.email)
            self.assertNotIn(self.email,self.b.recovery_codes)

    def test_export(self):
        for ext in ("txt","html","csv"):
            name = "out."+ext
            self.assertTrue(self.b.export_report_to_file(name, "", self.profile)[0])
            self.assertIn("4.45",Path(name).read_text(encoding="utf-8-sig"))

    def test_assistant_and_db(self):
        ws = SimpleNamespace(backend=self.b, user_data=self.profile, week_plan=self.b.get_week_plan(self.email))
        self.assertIn("0 ₸", answer(ws, "Мой доход"))
        self.assertIn("Спросите", answer(ws, "xyz"))
        self.assertIn("14:00", answer(ws, "Свободные окна"))
        with closing(sqlite3.connect(self.b.db_path)) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone(),("ok",))
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_ocr_parser_and_rollback(self):
        rows = parse_words([(0,0,60,20,"Среда"),(0,40,110,20,"08:00-08:30"),(130,40,80,20,"Физика")])
        self.assertEqual(rows,[["Среда","08:00 - 08:30","Физика"]])
        with self.assertRaises(ValueError):
            self.b.import_classes(self.email,rows+[["Среда","25:00","Ошибка"]])
        self.assertEqual(self.b.import_classes(self.email,rows),1)
        self.assertEqual(self.b.import_classes(self.email,rows),0)


if __name__ == "__main__":
    unittest.main()

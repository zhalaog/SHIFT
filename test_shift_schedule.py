"""Regression checks for the time gate used by SHIFT recommendations."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from shift_expert_module import ExpertSystemBackend
from shift_schedule import WeekPlan, parse_time


class ScheduleTests(unittest.TestCase):
    def test_class_overrides_free_time_down_to_one_minute(self):
        plan = WeekPlan([
            ("Понедельник", "9:00–16:00", "Свободно"),
            ("Понедельник", "11:00 - 12:50", "Учёба"),
        ])
        for time in ("09:00–11:00", "12:50–16:00"):
            self.assertEqual(plan.match("Пн", time)[0], ["Понедельник"])
        for time in ("09:00–11:01", "12:49–14:00", "09:00–16:00", "11:30–12:00"):
            self.assertEqual(plan.match("Пн", time)[0], [])

    def test_adjacent_windows_merge_but_gaps_and_rest_block(self):
        plan = WeekPlan([
            ("Вторник", "09:00–12:00", "Свободно"),
            ("Вторник", "12:00–14:00", "Свободно"),
            ("Вторник", "14:01–18:00", "Свободно"),
            ("Вторник", "15:15–15:45", "Отдых"),
        ])
        self.assertTrue(plan.match("Вт", "09:00–14:00")[0])
        for time in ("08:59–11:00", "13:00–15:00", "14:30–16:00", "16:00–18:01"):
            self.assertFalse(plan.match("Вт", time)[0])

    def test_overnight_across_week_boundary(self):
        plan = WeekPlan([
            ("Воскресенье", "21:00—03:00", "Свободно"),
            ("Понедельник", "01:30–03:00", "Учёба"),
        ])
        self.assertEqual(plan.match("Ежедневно", "22:00–01:30")[0], ["Воскресенье"])
        self.assertFalse(plan.match("Вс", "22:00–01:31")[0])
        self.assertTrue(plan.match("Пн", "00:30–01:30")[0])

    def test_profile_fallback_and_legacy_data(self):
        plan = WeekPlan([
            ("Суббота", "Весь день", "Отдых"),
            ("Воскресенье", "утром", "Учёба"),
        ], "14:00–18:00")
        self.assertEqual(plan.match("Пт–Вс", "14:00–18:00")[0], ["Пятница"])
        self.assertFalse(plan.match("Пт", "12:00–15:00")[0])
        self.assertFalse(plan.match("Пт", "гибкий график")[0])
        for time in ("08:00–08:00", "24:01–04:00", "12:60–15:00", "10:00–24:10"):
            self.assertIsNone(parse_time(time))

    def test_catalog_and_report_follow_added_and_removed_class(self):
        with TemporaryDirectory() as folder:
            backend = ExpertSystemBackend(str(Path(folder) / "test.db"))
            email = "demo@shift.invalid"
            profile = backend.get_user_profile(email)
            job = backend.search_shifts(query="Figma", user_email=email)[0]
            self.assertEqual(job["matched_free_days"], ["Понедельник"])
            self.assertIn("20 мин", job["excluded_days"]["Четверг"])
            self.assertTrue(backend.add_schedule_item(email, "Понедельник", "14:00–14:31", "Учёба", "Лекция")[0])
            self.assertFalse(backend.search_shifts(query="Figma", user_email=email))
            self.assertNotIn(job["title"], backend.generate_report_content(profile))
            blocked = backend.search_shifts(query="Figma", user_email=email, include_unavailable=True)[0]
            self.assertEqual(blocked["match_pct"], 0)
            item_id = backend.get_schedule_by_tab(email, "Учёба")[-1][0]
            backend.delete_schedule_item(item_id, email)
            self.assertIn(job["title"], backend.generate_report_content(profile))


class MarketTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "market.db")
        self.backend = ExpertSystemBackend(self.path)
        self.email = "demo@shift.invalid"

    def test_locations_and_private_favorites_survive_restart(self):
        self.backend.set_search_city(self.email, "алматы")
        jobs = self.backend.search_shifts(user_email=self.email)
        self.assertEqual({job["city"] for job in jobs}, {"Алматы", "Удалённо"})
        job = next(job for job in jobs if job["city"] == "Алматы")
        self.backend.set_favorite(self.email, job["id"], True)
        self.backend.set_favorite(self.email, job["id"], True)
        reopened = ExpertSystemBackend(self.path)
        self.assertEqual(reopened.search_city(self.email), "Алматы")
        self.assertEqual(len(reopened.search_shifts(favorites_only=True, user_email=self.email)), 1)
        self.assertFalse(reopened.search_shifts(favorites_only=True, user_email="sample@shift.invalid"))
        reopened.delete_shift_from_catalog(job["id"])
        self.assertFalse(reopened.search_shifts(favorites_only=True, user_email=self.email))

    def test_planned_work_blocks_conflicts_and_pay_is_reversible(self):
        backend = self.backend
        job = backend.search_shifts(query="figma", user_email=self.email)[0]
        self.assertTrue(backend.plan_shift(self.email, job["id"], "Понедельник")[0])
        self.assertFalse(backend.plan_shift(self.email, job["id"], "Понедельник")[0])
        self.assertFalse(backend.add_schedule_item(self.email, "Понедельник", "14:29–14:31", "Учёба", "Пара")[0])
        self.assertEqual(backend.weekly_pay(self.email), job["salary_num"])
        self.assertFalse(backend.search_shifts(query="figma", user_email=self.email))
        item = backend.get_schedule_by_tab(self.email, "Работа")[0]
        backend.delete_schedule_item(item[0], self.email)
        self.assertEqual(backend.weekly_pay(self.email), 0)
        self.assertTrue(backend.search_shifts(query="figma", user_email=self.email))

    def test_custom_city_and_logo(self):
        result, message = self.backend.add_shift_to_catalog(
            "Проверка города", "Компания", "Доставка", "SHIFT", "", "", "",
            4000, "15:00–18:00", "Пн", 3, 2, 3, "", city="Аягоз", logo=b"logo"
        )
        self.assertTrue(result, message)
        jobs = self.backend.search_shifts(query="ПРОВЕРКА ГОРОДА", city="аягоз")
        self.assertEqual(jobs[0]["logo"], b"logo")
        self.assertFalse(self.backend.search_shifts(query="Проверка города", city="Астана"))


if __name__ == "__main__":
    unittest.main()

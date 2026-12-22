"""Weekly availability in minutes. Intervals include the start and exclude the end."""
import re
from dataclasses import dataclass, field

DAYS = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")
SHORT_DAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
DAY = 24 * 60
Interval = tuple[int, int]
TIME_ERROR = "Укажите время в формате 09:00–13:30 или «Весь день». Начало и конец должны различаться."


def parse_time(text: str) -> Interval | None:
    value = (text or "").strip().lower().replace("ё", "е")
    if value in ("весь день", "круглосуточно", "сутки"):
        return 0, DAY
    match = re.fullmatch(r"(\d{1,2})[:.](\d{2})\s*[-–—−]\s*(\d{1,2})[:.](\d{2})", value)
    if not match:
        return None
    h1, m1, h2, m2 = map(int, match.groups())
    if h1 >= 24 or h2 > 24 or m1 >= 60 or m2 >= 60 or (h2 == 24 and m2):
        return None
    start, end = h1 * 60 + m1, h2 * 60 + m2
    if start == end:
        return None
    return start, end + DAY if end < start else end


def format_time(interval: Interval) -> str:
    start, end = interval
    if interval == (0, DAY):
        return "Весь день"
    next_day = end > DAY
    if next_day:
        end -= DAY
    result = f"{start // 60:02}:{start % 60:02}–{end // 60:02}:{end % 60:02}"
    return result + (" (+1)" if next_day else "")


def parse_days(text: str) -> list[int]:
    value = (text or "").strip().lower()
    if value in ("ежедневно", "каждый день", "все дни"):
        return list(range(7))
    if value in ("будни", "по будням"):
        return list(range(5))
    if value in ("выходные", "по выходным"):
        return [5, 6]
    names = {name.lower(): i for names in (DAYS, SHORT_DAYS) for i, name in enumerate(names)}
    days = set()
    for part in re.split(r"[,;]", value):
        bounds = [names.get(name.strip().rstrip(".")) for name in re.split(r"[-–—]", part)]
        if None in bounds or len(bounds) > 2:
            return []
        start, end = bounds[0], bounds[-1]
        days.update((start + i) % 7 for i in range((end - start) % 7 + 1))
    return sorted(days)


def daily_parts(day: int, interval: Interval):
    start, end = interval
    yield day, (start, min(end, DAY))
    if end > DAY:
        yield (day + 1) % 7, (0, end - DAY)


def merge_intervals(intervals: list[Interval]) -> list[Interval]:
    result = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1] = result[-1][0], max(result[-1][1], end)
        else:
            result.append((start, end))
    return result


@dataclass
class DayPlan:
    free: list[Interval] = field(default_factory=list)
    busy: list[tuple[Interval, str]] = field(default_factory=list)

    def available(self) -> list[Interval]:
        """Subtract classes and rest before checking whether the entire shift fits."""
        windows = merge_intervals(self.free)
        for (start, end), _ in self.busy:
            remaining = []
            for left, right in windows:
                if right <= start or left >= end:
                    remaining.append((left, right))
                    continue
                if left < start:
                    remaining.append((left, start))
                if end < right:
                    remaining.append((end, right))
            windows = remaining
        return windows

    def conflict(self, interval: Interval) -> str:
        start, end = interval
        for (left, right), activity in self.busy:
            if start < right and left < end:
                overlap = min(end, right) - max(start, left)
                return f"{activity.lower()} {format_time((left, right))}, пересечение {overlap} мин"
        windows = self.available()
        if any(left <= start and end <= right for left, right in windows):
            return ""
        if windows:
            return "свободно " + ", ".join(map(format_time, windows))
        return "нет свободного окна"


class WeekPlan:
    def __init__(self, rows, profile_window=""):
        self.days = [DayPlan() for _ in DAYS]
        self.uses_profile = not any(kind == "Свободно" for _, _, kind in rows)
        if self.uses_profile and parse_time(profile_window):
            for day in DAYS:
                self.add(day, profile_window, "Свободно")
        for day, time, kind in rows:
            self.add(day, time, kind)
        for day in self.days:
            day.busy.sort()

    def add(self, day, time, kind):
        interval = parse_time(time)
        # Unknown legacy hours never count as free or permit a potentially conflicting shift.
        if not interval and kind == "Свободно":
            return
        if not interval:
            kind += " (уточните время)"
        for index in parse_days(day):
            for part_day, part in daily_parts(index, interval or (0, DAY)):
                plan = self.days[part_day]
                if kind == "Свободно":
                    plan.free.append(part)
                else:
                    plan.busy.append((part, kind))

    def match(self, day_hint: str, time_window: str) -> tuple[list[str], dict[str, str]]:
        interval = parse_time(time_window)
        indices = parse_days(day_hint)
        if not interval or not indices:
            return [], {"График": "уточните дни и время смены"}
        accepted = []
        excluded = {}
        for day in indices:
            for index, part in daily_parts(day, interval):
                reason = self.days[index].conflict(part)
                if reason:
                    prefix = f"{SHORT_DAYS[index]} — " if index != day else ""
                    excluded[DAYS[day]] = prefix + reason
                    break
            else:
                accepted.append(DAYS[day])
        return accepted, excluded


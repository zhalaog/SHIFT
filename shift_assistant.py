"""Schedule-aware dialogue. All numbers, matches and actions come from SHIFT."""

import os
import re
from dataclasses import dataclass, field
from datetime import date

from shift_design import shift_hours
from shift_market import REMOTE
from shift_schedule import DAYS, SHORT_DAYS, format_time, parse_time


def norm(text):
    return " ".join(text.casefold().replace("ё", "е").split())


def money(n):
    return f"{int(n):,} ₸".replace(",", " ")


def days_in(text):
    if re.search(r"\b(любой день|любые дни|на недел[юе]|все дни|всю неделю|каждый день)\b", text):
        return ()
    if re.search(r"\bвыходн", text):
        return (5, 6)
    if re.search(r"\bбудн", text):
        return tuple(range(5))
    names = ["понедельник", "вторник", "сред(?:у|а|ы|е|ам)", "четверг", "пятниц", "суббот", "воскресен"]
    indices = [
        (match.start(), i)
        for i, name in enumerate(names)
        if (match := re.search(rf"\b(?:{name}|{SHORT_DAYS[i].lower()}\b)", text))
    ]
    found = [i for _, i in sorted(indices)]
    if found:
        if len(found) == 2 and re.search(r"\bс .+ по\b", text):
            return tuple((found[0] + n) % 7 for n in range((found[1] - found[0]) % 7 + 1))
        return tuple(found)
    for offset, word in [(2, "послезавтра"), (1, "завтра"), (0, "сегодня")]:
        if re.search(rf"\b{word}\b", text):
            return ((date.today().weekday() + offset) % 7,)
    return None


def minimum(text):
    for m in re.finditer(
        r"\b(?:(от|минимум|не меньше|не ниже|выше|более)\s*)?"
        r"(\d{1,3}(?:[ .,]\d{3})+|\d{1,7})\s*(тыс\w*|[кk]\b|₸|тенге|тг)?",
        text,
    ):
        if not (m[1] or m[3] or re.fullmatch(r"\d{3,7}", text)):
            continue
        n = int(re.sub(r"\D", "", m[2]))
        if m[3] and m[3].startswith(("тыс", "к", "k")):
            n *= 1000
        if n >= 100 or m[3]:
            return n
    return None


def time_limits(text):
    values = {}
    for m in re.finditer(
        r"\b(не позже|не раньше|после|раньше|позже|с|до|к|начиная с)\s*([01]?\d|2[0-3])(?:[:.](\d\d))?(?!\d|[ .,]\d{3})",
        text,
    ):
        mins = int(m[2]) * 60 + int(m[3] or 0)
        if int(m[3] or 0) < 60:
            values["finish" if m[1] in ("до", "к", "не позже", "раньше") else "start"] = mins
    if re.search(r"\bвечер(ом|н\w*|а)?\b", text) and "start" not in values:
        values["start"] = 17 * 60
    if "утром" in text:
        values["finish"] = 12 * 60
    return values


TOPICS = {
    "дизайн": r"дизайн|figma|фигм",
    "доставка": r"курьер|доставк",
    "бариста": r"барист",
    "официант": r"официант|раннер",
    "стажировка QA": r"тестиров|стажер|\bqa\b",
    "поддержка": r"поддержк|оператор чата",
    "IT": r"\bit\b|айти|\bит\b",
    "промо": r"промо",
    "сборка": r"сборщик|сборк",
    "хостес": r"хостес",
    "кафе": r"кафе|horeca|ресторан|бариста|официант",
}


def ordinal(t):
    for i, s in enumerate(("перв", "втор(?:ой|ая|ую|ое|ого|ом|ым)", "трет")):
        if re.search(rf"\b{s}", t) or re.search(
            rf"(?:^|№|#|смен[ауы] |вариант |номер )\s*{i + 1}(?:$|[?!. ])", t
        ):
            return i
    return None


@dataclass
class Filters:
    days: tuple = ()
    pay: int = 0
    start: int = 0
    finish: int = 0
    topic: str = ""
    remote: bool = False
    best_pay: bool = False
    saved: bool = False

    def description(self):
        parts = [", ".join(SHORT_DAYS[i] for i in self.days), self.topic]
        if self.pay:
            parts.append("от " + money(self.pay))
        for name, v in (("с", self.start), ("до", self.finish)):
            if v:
                parts.append(f"{name} {v // 60:02}:{v % 60:02}")
        if self.remote:
            parts.append("удалённо")
        if self.saved:
            parts.append("избранное")
        if self.best_pay:
            parts.append("по оплате")
        return " · ".join(filter(None, parts))


@dataclass
class Reply:
    text: str = ""
    jobs: list = field(default_factory=list)
    generate: bool = False
    context: str = ""


def demo_mode(ws):
    return bool(getattr(ws, "is_demo_session", os.getenv("SHIFT_DEMO") == "1"))


def catalogue(ws, *, all_days=False, favorites=False):
    return ws.backend.search_shifts(
        user_email=ws.user_data["email"],
        user_skills=ws.user_data.get("skills", ""),
        city=getattr(ws, "location", None),
        plan=ws.week_plan,
        favorites_only=favorites,
        include_unavailable=all_days,
    )


def visible(ws, job):
    return not job["is_demo"] or demo_mode(ws)


def narrowed(job, filters):
    if filters.topic:
        keywords = norm(" ".join(job[k] or "" for k in ("title", "category", "company")))
        if not re.search(TOPICS[filters.topic], keywords):
            return None
    if filters.remote and job["city"] != REMOTE:
        return None
    if int(job.get("salary_num") or 0) < filters.pay:
        return None
    days = []
    for day in job["matched_free_days"]:
        if filters.days and DAYS.index(day) not in filters.days:
            continue
        hours = job.get("options", {}).get(day) or job.get("time_window", "")
        interval = parse_time(hours)
        if (filters.start or filters.finish) and (
            not interval
            or interval[0] < filters.start
            or (filters.finish and interval[1] > filters.finish)
        ):
            continue
        days.append(day)
    if not days:
        return None
    return dict(job, matched_free_days=days)


def summary(j):
    return f"{j['title']} · {shift_hours(j)} · {j['salary_text']}" + (" (демо)" if j["is_demo"] else "")


def similar_request(t):
    """Tolerate a typo in short, commonly used commands."""
    if not 6 <= len(t) <= 25:
        return t

    def grams(value):
        value = " " + value + " "
        return {value[i : i + 3] for i in range(len(value) - 2)}

    query = grams(t)
    samples = (
        "мой доход",
        "свободные окна",
        "подбери смену",
        "когда я свободен",
        "как считается рейтинг",
        "подработка",
        "найди работу",
    )
    score, sample = max((len(query & grams(s)) / len(query | grams(s)), s) for s in samples)
    return sample if score >= 0.46 and abs(len(t) - len(sample)) <= 2 else t


class Conversation:
    """State belongs to a single logged-in workspace, not a process-global chat."""

    def __init__(self):
        self.filters = Filters()
        self.shown = []
        self.index = 0
        self.offset = 0
        self.mode = ""
        self.has_more = False
        self.given_name = ""

    def _search(self, ws, more=False):
        self.mode = "jobs"
        f = self.filters
        matches = [
            item
            for j in catalogue(ws, favorites=f.saved)
            if visible(ws, j) and (item := narrowed(j, f)) is not None
        ]
        if f.best_pay:
            matches.sort(key=lambda job: job.get("salary_num") or 0, reverse=True)
        self.offset = self.offset + 3 if more else 0
        self.index = 0
        if self.offset >= len(matches):
            self.offset = 0
        self.shown = matches[self.offset : self.offset + 3]
        self.has_more = self.offset + 3 < len(matches)
        detail = f.description()
        if not matches:
            why = "По этим условиям смен нет" + (" (" + detail + ")" if detail else "") + "."
            if len(f.days) == 1 and not ws.week_plan.days[f.days[0]].available():
                why = f"{DAYS[f.days[0]]} · нет свободных окон по расписанию."
            if not demo_mode(ws) and not any(visible(ws, j) for j in catalogue(ws)):
                why += (
                    " В обычном профиле учебные вакансии скрыты. Проверь раздел «Вакансии» и источники."
                )
            return Reply(why + " Можно сменить день или написать «Сбрось фильтры».")
        count = len(matches)
        lead = f"Нашёл {count} " + (
            "вариант"
            if count % 10 == 1 and count % 100 != 11
            else "варианта"
            if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14
            else "вариантов"
        )
        lead += (" · " + detail if detail else "") + "."
        if count > 3:
            lead += f" Показываю {self.offset + 1}–{self.offset + len(self.shown)}."
            if self.has_more:
                lead += " Напиши «Ещё» для продолжения."
        if any(j["is_demo"] for j in self.shown):
            lead += "\n«Демо» означает учебную вакансию."
        return Reply(lead, self.shown)

    def _free(self, ws, days):
        self.mode = "free"
        lines = []
        for i in days or range(7):
            free = ws.week_plan.days[i].available()
            duration = sum(b - a for a, b in free)
            hours = ", ".join(map(format_time, free)) or "нет свободных окон"
            extra = (
                f" ({duration // 60} ч" + (f" {duration % 60} мин" if duration % 60 else "") + ")"
                if duration
                else ""
            )
            lines.append(f"{DAYS[i]} · {hours}{extra}")
        return Reply("\n".join(lines))

    def lookup(self, ws, job_id, days=()):
        for j in catalogue(ws):
            if j["id"] == job_id and visible(ws, j):
                return narrowed(j, Filters(days=days))
        return None

    def _explain(self, ws, j, days):
        current = next(
            (
                item
                for item in catalogue(ws, all_days=True)
                if item["id"] == j["id"] and visible(ws, item)
            ),
            None,
        )
        if not current:
            return Reply("Этой вакансии уже нет в каталоге. Обнови подбор.")
        lines = [j["title"]]
        for i in days or ():
            if DAYS[i] not in current["matched_free_days"]:
                lines.append(
                    DAYS[i]
                    + " · "
                    + current["excluded_days"].get(DAYS[i], "работодатель не указал этот день")
                )
        if len(lines) == 1:
            if current["matched_free_days"]:
                lines.append(shift_hours(current))
            lines.append(current["explanation"])
            if not current["live"] and current.get("score_detail"):
                lines.append(current["score_detail"])
            if not days:
                lines.extend(f"{d} · {r}" for d, r in list(current["excluded_days"].items())[:3])
        return Reply("\n".join(lines))

    def respond(self, ws, question):
        name = re.search(r"\bменя зовут\s+([а-яёәіғңүұқөһa-z-]{2,30})\b", question, re.I)
        if name:
            self.given_name = name[1].capitalize()
        t = norm(question).strip(" !?.")
        t = similar_request(t)
        day = days_in(t)
        idx = ordinal(t)
        min_pay = minimum(t)
        hours = time_limits(t)
        topic = next((name for name, pattern in TOPICS.items() if re.search(pattern, t)), "")
        remote = bool(re.search(r"удален|дистанцион|из дома", t))
        highest = bool(
            re.search(
                r"выгодн|дороже|больше плат|сам[а-я]+ оплачива|по оплате|высокооплач|лучшая оплата", t
            )
        )
        asks_for_job = bool(
            re.search(
                r"подбер[иу] (мне )?(смен|вариант|что|подход|работ)|подбир|подбор смен|подработ|ваканси|найди (мне )?(смен|работ)|найти (смен|работ)|покажи смен|ищу|посоветуй смен|смен[уыа] на|варианты|что (мне )?подходит|работ[уаы] (в |на |по )",
                t,
            )
        )
        if re.fullmatch(
            r"(привет|приветик|салам|салем|здравствуй(те)?|добрый (день|вечер)|хай|hello)(,? (shift|шифт))?",
            t,
        ):
            return Reply(
                "Привет! Подберём работу под пары? Назови день и желаемую оплату или задай свой вопрос."
            )
        if re.search(r"что (ты )?умеешь|^помощь$|^команды$|^как пользоваться", t):
            return Reply(
                "Подбираю смены по расписанию, сравниваю ставки и считаю доход. Попробуй «Смены на пятницу», затем «От 7 тысяч», «Почему первая?» или «Сравни варианты». Запись только с твоего подтверждения в карточке."
            )
        if re.search(r"сбро[сь]|очисти фильтр|сначала|без фильтр|все варианты", t) and len(t) < 45:
            self.filters = Filters()
            return self._search(ws)
        if (
            self.shown
            and re.search(r"\bотклик\b", t)
            and re.search(r"напиши|сделай|составь|подготовь|^отклик", t)
            and not re.search(r"англий|казах|переведи|перепиши|неформальн", t)
        ):
            target = self.index if idx is None else idx
            if target >= len(self.shown):
                return Reply("Такого номера в последнем списке нет.")
            self.index = target
            j = self.shown[target]
            job = self.lookup(ws, j["id"], tuple(DAYS.index(d) for d in j["matched_free_days"]))
            if not job:
                return Reply("Смена уже недоступна. Обнови подбор.")
            intro = f" Меня зовут {self.given_name}." if self.given_name else ""
            hours = job.get("options", {}).get(job["matched_free_days"][0]) or job["time_window"]
            schedule = f" Могу работать в часы {hours}." if hours else ""
            return Reply(
                f"Здравствуйте!{intro} Меня заинтересовала вакансия «{job['title']}».{schedule} Подскажите, свободна ли ещё смена и как пройти собеседование?"
            )
        if re.search(
            r"отклик|резюме|собеседован|сопроводительн|письмо работод|напиши|составь текст|мотивационн|переведи|объясни (что|как устроен)",
            t,
        ):
            return self._chat(t, idx)
        if re.search(
            r"^(?:а )?(?:как стать|как научиться|расскажи о |что такое|кто такой|как мне стать|объясни мне|помоги с |как начать|как (?:мне )?подготовиться|как устроиться|как найти|что делать|как заработать|какая погода)",
            t,
        ):
            return self._chat(t, idx)
        if (
            re.search(
                r"свобод|окн[оа]|когда (я )?могу|сколько (у меня )?(времени|часов)|мое расписание", t
            )
            and not asks_for_job
        ):
            return self._free(ws, day)
        if re.search(
            r"как (считается оценка|работает подбор|рассчитан балл)|рейтинг|\bwsm\b|метод взвеш", t
        ):
            return Reply(
                "Сначала проверяю, помещается ли вся смена между занятиями, отдыхом и работой. Для учебных вариантов учитываю график (35 %), оплату (30 %), лёгкость работы (20 %) и специальность (15 %). Добавляю баллы за навыки и расписание. Максимум 99 % — это совместимость, не вероятность найма."
            )
        projected = bool(
            re.search(
                r"если (я )?(возьм|выбер|добав|выйд|запиш)|сколько (получу|заработаю) (за|на) (?:перв|втор|трет)",
                t,
            )
        )
        if (
            not projected
            and re.search(
                r"доход|заработа(ю|л)|сколько (я )?(получу|денег)|зарплата$|^деньги$|заработок", t
            )
            and not asks_for_job
        ):
            total = ws.backend.weekly_pay(ws.user_data["email"])
            return Reply(
                f"План на неделю — {money(total)}. Учитываю только добавленные смены с известной ставкой, без премий."
            )
        if self.shown and re.search(r"сравни|чем отлича|разница|какая (из них )?лучше|какую выбрать", t):
            if len(self.shown) < 2:
                return Reply("В списке одна смена. Расширь поиск, чтобы сравнить несколько.")
            lines = []
            for i, j in enumerate(self.shown, 1):
                lines.append(f"{i}. {summary(j)}")
            known = [(j["salary_num"], i) for i, j in enumerate(self.shown, 1) if j["salary_num"]]
            if known:
                high = max(known)[0]
                ids = ", ".join(str(i) for v, i in known if v == high)
                lines.append(f"Максимум за смену среди известных ставок — {money(high)} (№ {ids}).")
            return Reply("\n\n".join(lines))
        action = bool(
            re.search(
                r"добавь|добавить|запиши|записаться|в расписание|открой|выбер[иу]|беру|подробнее|расскажи про",
                t,
            )
        )
        why = bool(re.search(r"почему|обоснуй|объясни выбор|за что|откуда.*%", t))
        if (
            (why or action)
            and idx is None
            and not topic
            and not re.search(
                r"смен|работ|подход|вариант|ваканс|запиши|расписание|подробнее|беру|^почему$|^открой$|оценк|выбор|балл|[0-9]+%",
                t,
            )
        ):
            return self._chat(t, idx)
        if why and not self.shown and not topic:
            return Reply(
                "Назови вакансию, например «Почему дизайнер не подходит в четверг?», или выбери смену из списка."
            )
        if why and topic:
            j = next(
                (
                    v
                    for v in catalogue(ws, all_days=True)
                    if visible(ws, v) and re.search(TOPICS[topic], norm(v["title"]))
                ),
                None,
            )
            if j:
                return self._explain(ws, j, day)
        if (
            projected
            or why
            or action
            or (idx is not None and self.shown and day is None and not asks_for_job and len(t) < 24)
        ):
            if not self.shown:
                return Reply("Сначала подберём смену. Напиши, например, «Подбери смену на пятницу».")
            target = self.index if idx is None else idx
            if target >= len(self.shown):
                return Reply("Такого номера в последнем списке нет. Выбери одну из показанных смен.")
            self.index = target
            j = self.shown[target]
            if why:
                return self._explain(ws, j, day)
            current = self.lookup(
                ws,
                j["id"],
                day if day is not None else tuple(DAYS.index(d) for d in j["matched_free_days"]),
            )
            if not current:
                return Reply("Эта смена уже занята или недоступна. Обнови подбор.")
            if projected:
                pay = current.get("salary_num")
                total = ws.backend.weekly_pay(ws.user_data["email"])
                if not pay:
                    return Reply("Ставка за смену неизвестна. Уточни её у работодателя.")
                return Reply(
                    f"Сейчас в плане {money(total)}. Если добавить одну такую смену за {money(pay)}, получится {money(total + pay)} за неделю. План пока не менялся."
                )
            return Reply("Открой карточку, выбери день и подтверди кнопкой «В расписание».", [current])
        if self.mode == "jobs" and (
            t in ("еще", "дальше", "другие", "покажи еще", "еще варианты", "следующие")
            or "другие варианты" in t
        ):
            if not self.has_more:
                return Reply(
                    "Больше подходящих вариантов нет. Можно поменять условия или написать «Сбрось фильтры»."
                )
            return self._search(ws, True)
        if (
            self.mode == "free"
            and day is not None
            and not (asks_for_job or topic or hours or min_pay or "смен" in t)
        ):
            return self._free(ws, day)
        if (
            asks_for_job
            or re.search(r"\bсмен[уыа]?\b", t)
            or day is not None
            or remote
            or topic
            or highest
            or hours
            or min_pay
            or "избранн" in t
            or t in ("работа", "смены", "смена", "только в офисе", "без ограничений по оплате")
        ):
            if t in ("подбери смену", "подбери смены", "найди работу", "все смены", "смены"):
                self.filters = Filters()
            f = self.filters
            if day is not None:
                f.days = day
            if "без ограничений по оплате" in t or "любой доход" in t:
                f.pay = 0
            if min_pay is not None:
                f.pay = min_pay
            if remote or "в офисе" in t:
                f.remote = remote
            if "избранн" in t:
                f.saved = True
            if highest:
                f.best_pay = True
            if topic or "любая работа" in t:
                f.topic = topic
            if hours and ("утром" in t or "вечер" in t):
                f.start = f.finish = 0
            for key, value in hours.items():
                setattr(f, key, value)
            return self._search(ws)
        if t in ("спасибо", "спс", "благодарю"):
            return Reply("Пожалуйста! Если планы поменяются, напиши новый день или время.")
        if not t:
            return Reply("Спросите про смены, свободные окна, доход или оценку вариантов.")
        return self._chat(t, idx)

    def _chat(self, t, idx):
        context = ""
        if self.shown and (
            idx is not None
            or re.search(r"отклик|резюме|работодател|ваканс|смен|письмо|про нее|собеседован", t)
        ):
            n = self.index if idx is None else idx
            if n < len(self.shown):
                j = self.shown[n]
                context = "Вариант из последнего подбора: " + summary(j)
        return Reply(
            "Для свободного разговора нужна локальная модель. Спросите про смены, свободные окна или доход.",
            generate=True,
            context=context,
        )


def answer(ws, question):
    """Text-only interface for tests and callers without a chat window."""
    result = Conversation().respond(ws, question)
    return "\n\n".join([result.text] + [summary(j) for j in result.jobs])

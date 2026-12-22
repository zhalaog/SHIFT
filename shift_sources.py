"""Read public vacancy cards. A missing or ambiguous schedule is never a match."""
import re
import time
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.parse import urljoin, urlsplit
import requests
from bs4 import BeautifulSoup
from shift_market import CENTERS, ALL_CITIES, REMOTE
from shift_schedule import parse_time, parse_days

SLUGS = dict(zip(CENTERS, "astana almaty shymkent aktau aktobe atyrau zhezkazgan karaganda kokshetau konaev kostanai kyzylorda pavlodar petropavlovsk semey taldykorgan taraz turkestan uralsk ust-kamenogorsk".split()))
HH, OLX, KASPI = "hh.kz", "OLX.kz", "Kaspi.kz (Работа)"
DOMAINS = {HH: "hh.kz", OLX: "olx.kz", KASPI: "jumys.kaspi.kz"}


def links(city):
    slug = SLUGS.get(city, "")
    return {
        HH: f"https://{slug + '.' if slug else ''}hh.kz/vacancies/podrabotka",
        OLX: "https://www.olx.kz/rabota/" + (slug + "/" if slug else ""),
        KASPI: "https://jumys.kaspi.kz/" + (slug + "/" if slug else "") + "rabota/vakansii/",
    }


def page(url):
    response = requests.get(url, headers={"User-Agent": "SHIFT/1.0 (student job planner)"}, timeout=(4, 9))
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def schedule(description):
    hours = set(re.findall(r"(?<!\d)(\d{1,2}:\d{2})\s*(?:[-–—]|до)\s*(\d{1,2}:\d{2})(?!\d)", description))
    days = re.findall(r"\b(?:пн\s*[-–—]\s*(?:пт|сб|вс)|сб\s*[-–—]\s*вс|ежедневно|по будням|по выходным)\b", description, re.I)
    if len(hours) != 1 or len(set(days)) != 1 or re.search(r"\b\d+/\d+\b", description):
        return "", ""
    slot = " - ".join(hours.pop())
    if not parse_time(slot) or not parse_days(days[0]):
        return "", ""
    return slot, days[0]


def extract(doc, source, city):
    selectors = {
        HH: ('article[data-qa="vacancy-serp__vacancy"]', 'a[href*="/vacancy/"]', '[data-qa="vacancy-serp__vacancy-employer-text"]',
             '[data-qa="vacancy-serp__vacancy-address"]', '', ''),
        KASPI: ('a.vacancy-listing-item', '.vacancy-listing-item__title', '', '.vacancy-listing-item__additional-info span',
                '.vacancy-listing-item__salary', '.vacancy-info__requirements'),
        OLX: ('[data-cy="l-card"]', 'h4,h6', '', '[data-testid="location-date"]', '[data-testid="ad-price"]', 'p'),
    }
    cards, title, employer, address, salary, description = selectors[source]
    jobs = {}
    for card in doc.select(cards):
        anchor = card if card.name == "a" else card.select_one('a[href]')
        if not anchor:
            continue
        url = urljoin(links(city)[source], anchor["href"]).split("?")[0]
        domain = (urlsplit(url).hostname or "").lower()
        if not url.startswith("https://") or not (domain == DOMAINS[source] or domain.endswith("." + DOMAINS[source])):
            continue
        name = text(card.select_one(title))
        place = text(card.select_one(address)).split(",")[0].split(" - ")[0]
        if not name or not place:
            continue
        if city == REMOTE:
            if source != HH or "Можно удалённо" not in text(card):
                continue
            place = REMOTE
        elif city != ALL_CITIES:
            if not re.match(re.escape(city) + r"(?:\s|$)", place, re.I):
                continue
            place = city
        company = text(card.select_one(employer)) if employer else ""
        pay = text(card.select_one(salary)) if salary else next(
            (text(s) for s in card.select("span") if "₸" in text(s) and len(text(s)) < 80), "")
        desc = text(card.select_one(description)) if description else ""
        jobs[url] = [name, company or source, place, pay or "Оплата не указана", desc]
    return jobs


def download(source, city):
    url = links(city)[source]
    jobs = extract(page(url), source, city)
    if source == KASPI and city in SLUGS:
        try:
            jobs.update(extract(page(url + "k--подработка/"), source, city))
        except requests.RequestException:
            pass
    if source == HH:
        for link in list(jobs)[:4]:
            try:
                jobs[link][4] = text(page(link).select_one('[data-qa="vacancy-description"]'))
            except requests.RequestException:
                break
    return jobs


def store_jobs(db, source, jobs):
    now = int(time.time())
    with closing(sqlite3.connect(db, timeout=12)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        for url, (name, employer, city, salary, desc) in jobs.items():
            row = conn.execute("SELECT shift_id FROM live_jobs WHERE url=?", (url,)).fetchone()
            hours, days = schedule(desc)
            if not hours and re.search(r"сами выбираете (?:дни и )?время|свободный график|сам решать, когда работать|сами выбираете дни", desc, re.I):
                days = "Гибко"
            # Only an explicit fixed amount per shift belongs in the plan.
            fixed = re.fullmatch(r"([\d ]+)\s*₸\s*за смену(?:, на руки)?", salary, re.I)
            pay = int(fixed[1].replace(" ", "")) if fixed else 0
            category = "Другое"
            for pattern, value in [(r"дизайн|разработчик|программист", "IT и дизайн"), (r"курьер|достав", "Доставка"),
                                   (r"бариста|повар|официант", "HoReCa"), (r"кассир|прода[вж]", "Retail и промо")]:
                if re.search(pattern, name, re.I):
                    category = value
                    break
            fields = (name, employer, city, salary, pay, desc[:600], hours, days, category)
            if row:
                conn.execute("""UPDATE shifts_catalog SET title=?,company=?,city=?,salary_text=?,salary_num=?,
                    description=?,time_window=?,day_hint=?,category=? WHERE id=?""", (*fields, row[0]))
                conn.execute("UPDATE live_jobs SET seen=? WHERE url=?", (now, url))
            else:
                key = conn.execute("""INSERT INTO shifts_catalog(title,company,city,salary_text,salary_num,
                    description,time_window,day_hint,category,platform,source_url,contact_person,contact_phone,
                    flexibility,load_level,relevance,banner_file) VALUES (?,?,?,?,?,?,?,?,?,?,?,'','',3,3,3,'')""",
                                   (*fields, source, url)).lastrowid
                conn.execute("INSERT INTO live_jobs VALUES(?,?,?)", (url, key, now))


def sync(db, city):
    def update(source):
        try:
            jobs = download(source, city)
            if jobs:
                store_jobs(db, source, jobs)
            return source, str(len(jobs)) if jobs else "нет карточек"
        except requests.HTTPError as error:
            return source, f"HTTP {error.response.status_code}"
        except (requests.RequestException, sqlite3.Error, ValueError) as error:
            return source, type(error).__name__
    with ThreadPoolExecutor(3) as pool:
        return dict(pool.map(update, DOMAINS))


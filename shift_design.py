"""Shared visual components for the SHIFT desktop client."""
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QPointF, QTime, QSettings, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QFontDatabase
from PySide6.QtWidgets import (
    QLabel, QFrame, QHBoxLayout, QCheckBox, QTimeEdit, QWidget, QToolTip,
    QComboBox, QApplication, QPushButton,
)
from shift_schedule import DAYS, SHORT_DAYS, DAY, format_time, parse_time
from shift_market import CITIES, ALL_CITIES, REMOTE

ASSETS = Path(__file__).resolve().parent / "assets"

# Each pair is the light and dark value of the same surface or text color.
PALETTE = {
    "canvas": ("#f5f6fa", "#10121b"), "paper": ("#ffffff", "#191c2a"),
    "ink": ("#1a2036", "#f2f3ff"), "muted": ("#606a81", "#b2b8ce"),
    "line": ("#e4e7f0", "#303548"), "input": ("#dce0ed", "#3b4159"),
    "accent": ("#5945d9", "#b3a7ff"), "soft": ("#eeebff", "#302952"),
    "hover": ("#f4f3fe", "#272a40"), "faint": ("#fafaff", "#202435"),
    "good": ("#126957", "#88e6c6"), "mint": ("#e3f8ef", "#163933"),
    "warning": ("#875321", "#fbd197"), "sand": ("#fff3e4", "#443124"),
    "red": ("#b23a54", "#ffa5b4"), "rose": ("#fff1f4", "#472734"),
    "thumb": ("#c8cde0", "#474e67"), "placeholder": ("#788097", "#9aa3bc"),
}


def dark_mode():
    return bool(QApplication.instance().property("night"))


def color(name):
    return PALETTE[name][dark_mode()]


def apply_theme(app, night):
    app.setProperty("night", night)
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark if night else Qt.ColorScheme.Light)
    sheet = STYLE.replace("$assets", ASSETS.as_posix())
    for name in PALETTE:
        sheet = sheet.replace("@" + name, color(name))
    app.setStyleSheet(sheet)
    for button in app.allWidgets():
        if isinstance(button, QPushButton) and button.property("glyph"):
            refresh_icon(button)


def setup_app(app):
    QFontDatabase.addApplicationFont(str(ASSETS / "Inter.ttf"))
    app.setStyle("Fusion")
    apply_theme(app, QSettings("SHIFT", "Desktop").value("dark", False, type=bool))


STYLE = """
QWidget { font: 14px 'Inter'; color: @ink; selection-background-color: #5945d9; selection-color: white; }
QMainWindow, QDialog, QMessageBox, #RootContainer, #WorkspaceBody, QScrollArea, QScrollArea > QWidget > QWidget { background: @canvas; }
QLabel, QStackedWidget { background: transparent; }
#Sidebar, #AuthCard { background: @paper; border-right: 1px solid @line; }
#TopBar { background: @paper; border-bottom: 1px solid @line; }
#Card, #HighlightCard, #ShiftCard, #JobList { background: @paper; border-radius: 17px; }
#ShiftCard { border: 1px solid @line; border-radius: 14px; }
#ShiftCard:hover { border-color: @input; background: @hover; }
#DashboardHero { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #231953, stop:0.63 #363082, stop:1 #25437f); border-radius: 20px; }
#DashboardHero #HeroTitle { color: #ffffff; font-size: 27px; font-weight: 700; }
#DashboardHero #HeroContext { color: #e2dfff; font-size: 14px; }
#DashboardHero #HeroStat { color: #f1efff; font-size: 22px; font-weight: 650; }
#HeroButton { background: #f3efff; border: 1px solid #f3efff; color: #32216d; }
#HeroButton:hover { background: #e1d9ff; border-color: #e1d9ff; }
#HeroButton:focus { border-color: #9aa7ff; }
#Segment { background: @paper; border-radius: 11px; }
#Segment QPushButton { background: transparent; border-color: transparent; color: @muted; padding: 6px 10px; }
#Segment QPushButton:hover, #Segment QPushButton:checked { background: @soft; color: @accent; }
#Segment QPushButton:focus { border-color: @accent; }
QPushButton:disabled { color: @muted; background: @faint; }
#EmptyTitle { font-size: 17px; font-weight: 650; }
#LogoTitle { font-size: 23px; font-weight: 800; letter-spacing: 1px; }
#PageTitle { font-size: 26px; font-weight: 700; }
#SectionTitle { font-size: 18px; font-weight: 650; }
#AuthCard #SectionTitle { font-size: 29px; font-weight: 700; padding-bottom: 12px; }
#MutedText { color: @muted; font-size: 13px; }
#AccentText { color: @accent; font-weight: 600; }
#Match, #Unavailable { background: @mint; color: @good; font-weight: 600; font-size: 12px; padding: 5px 9px; border-radius: 9px; }
#Unavailable { background: @sand; color: @warning; }
#Note { background: @soft; color: @accent; border-radius: 10px; padding: 12px; }
#JobTitle { font-size: 15px; font-weight: 650; }
#Avatar { background: @soft; color: @accent; border-radius: 32px; font-size: 22px; font-weight: 700; }
QPushButton { background: @paper; color: @ink; border: 1px solid @line; border-radius: 10px; padding: 8px 13px; min-height: 20px; font-weight: 550; }
QPushButton:hover { background: @soft; color: @accent; }
QPushButton:pressed, QPushButton:checked { background: @soft; color: @accent; }
QPushButton:focus { border-color: @accent; }
#PrimaryBtn, #SuccessBtn { background: #5945d9; color: white; border-color: #5945d9; }
#PrimaryBtn:hover, #SuccessBtn:hover { background: #4933c9; }
#PrimaryBtn:pressed, #SuccessBtn:pressed { background: #3825ae; }
#DangerBtn { color: @red; background: @rose; border: none; }
#DangerBtn:hover { border: 1px solid @red; }
#LinkBtn { color: @accent; border: none; background: transparent; padding: 4px 0; }
#LinkBtn:hover { text-decoration: underline; }
#NavBtn, #NavBtnActive { text-align: left; padding: 12px 14px; font-weight: 500; border: none; color: @muted; }
#NavBtn:hover { background: @hover; }
#NavBtnActive { background: @soft; color: @accent; font-weight: 650; }
#Day { border: none; background: @paper; padding: 7px 5px; border-radius: 11px; color: @muted; }
#Day:hover { background: @soft; color: @accent; }
#Day:checked { background: #5945d9; color: white; }
#IconBtn { padding: 5px; background: transparent; border: none; }
#IconBtn:hover { background: @soft; }
#Filters { background: @paper; border-radius: 12px; }
QTimeEdit, QLineEdit, QComboBox, QSpinBox, QTextEdit {
    background: @paper; border: 1px solid @input; border-radius: 10px;
    padding: 8px 10px; min-height: 20px; placeholder-text-color: @placeholder;
}
#AuthCard QLineEdit, #AuthCard #PrimaryBtn, #AuthCard #SuccessBtn { min-height: 27px; }
QTimeEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus { border-color: @accent; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 20px; border: none; }
QComboBox::down-arrow { image: url("$assets/chevron-down.png"); width: 13px; height: 13px; }
QComboBox QAbstractItemView { background: @paper; color: @ink; selection-color: white; border: 1px solid @line; }
QComboBox QLineEdit { padding: 0; border: none; }
QTextEdit:read-only { background: @paper; border: none; padding: 8px; }
QTableWidget { background: @paper; alternate-background-color: @faint; border: none; border-radius: 10px; gridline-color: @line; }
QTableWidget::item { padding: 4px; }
QHeaderView::section { background: @soft; color: @muted; font-weight: 600; padding: 10px 5px; border: none; }
QTabWidget::pane { background: @paper; border: none; border-radius: 14px; }
QTabBar::tab { padding: 11px 16px; background: transparent; color: @muted; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: @accent; border-color: @accent; font-weight: 600; }
QScrollBar:horizontal { background: transparent; height: 9px; }
QScrollBar::handle:horizontal { background: @thumb; border-radius: 4px; min-width: 32px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar:vertical { background: transparent; width: 9px; }
QScrollBar::handle:vertical { background: @thumb; border-radius: 4px; min-height: 32px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QToolTip { background: @ink; color: @paper; padding: 6px; border: none; }
"""


def city_box(current, extra=(), *, search=False, remote=False):
    box = QComboBox()
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.NoInsert)
    box.setMaxVisibleItems(12)
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    options = [ALL_CITIES] if search else []
    if remote or search:
        options.append(REMOTE)
    options += list(CITIES)
    options.extend(name for name in extra if name and name not in options)
    box.addItems(options)
    box.setCurrentText(current)
    box.lineEdit().setPlaceholderText("Введите город")
    box.completer().setFilterMode(Qt.MatchContains)
    box.setToolTip("Выберите город или введите название и нажмите Enter")
    return box


def refresh_icon(button):
    key = "accent" if button.objectName() == "NavBtnActive" or button.isChecked() else "muted"
    button.setIcon(icon(button.property("glyph"), color(key)))


def tool_button(text, glyph, name="IconBtn"):
    button = QPushButton(text)
    button.setObjectName(name)
    button.setProperty("glyph", glyph)
    button.setIconSize(QSize(22, 22))
    button.setCursor(Qt.PointingHandCursor)
    refresh_icon(button)
    return button


class ThemeButton(QPushButton):
    def __init__(self):
        super().__init__()
        self.setObjectName("NavBtn")
        self.clicked.connect(self.toggle_theme)
        self.update_title()

    def update_title(self):
        self.setText("  Светлая тема" if dark_mode() else "  Тёмная тема")
        self.setProperty("glyph", "sun" if dark_mode() else "moon")
        self.setIconSize(QSize(22, 22))
        refresh_icon(self)

    def toggle_theme(self):
        app = QApplication.instance()
        apply_theme(app, not dark_mode())
        QSettings("SHIFT", "Desktop").setValue("dark", dark_mode())
        for button in app.allWidgets():
            if isinstance(button, ThemeButton):
                button.update_title()


def company_mark(shift):
    company = shift["company"]
    mark = QLabel()
    mark.setFixedSize(46, 46)
    mark.setAlignment(Qt.AlignCenter)
    image = QPixmap()
    if shift["logo"]:
        image.loadFromData(shift["logo"])
    elif shift["is_demo"]:
        for key, path in [("Wolt", "wolt.png"), ("Coffee Boom", "coffee.png"),
                          ("Technodom", "technodom.ico"), ("Magnum", "magnum.ico")]:
            if key in company:
                image.load(str(ASSETS / path))
                break
    if not image.isNull():
        mark.setPixmap(image.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    else:
        palette = [("#e7e4ff", "#5041b0"), ("#ffe8d7", "#994e2a"), ("#dfedff", "#285a96"),
                   ("#dcf3ed", "#196957"), ("#f9e0ed", "#9b3a6d")]
        bg, fg = palette[sum(map(ord, company)) % len(palette)]
        words = company.replace("IT-студия ", "").split()
        letters = "".join(word[0] for word in words[:2] if word[0].isalpha())
        mark.setText((letters or "S").upper())
        mark.setStyleSheet(f"background: {bg}; color: {fg}; border-radius: 14px; font-size: 17px; font-weight: 750;")
    mark.setToolTip(company)
    return mark


def label(text, style):
    item = QLabel(text)
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(style)
    return item


def icon(name, color="#6651ea"):
    image = QPixmap(48, 48)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.scale(2, 2)
    painter.setRenderHint(QPainter.Antialiasing)
    ink = QColor(color)
    painter.setPen(QPen(ink, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

    def line(*points):
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(QPointF(*point))
        painter.drawPath(path)

    def box(x, y, width, height, radius=2):
        painter.drawRoundedRect(QRectF(x, y, width, height), radius, radius)

    match name:
        case "home":
            line((3, 11), (12, 4), (21, 11))
            line((5, 10), (5, 20), (10, 20), (10, 15), (14, 15), (14, 20), (19, 20), (19, 10))
        case "work":
            box(3, 8, 18, 12)
            line((9, 8), (9, 5), (15, 5), (15, 8))
            line((3, 13), (21, 13))
        case "calendar":
            box(3, 6, 18, 14)
            line((7, 4), (7, 8))
            line((17, 4), (17, 8))
            line((3, 11), (21, 11))
            line((8, 15), (10, 17), (15, 14))
        case "chart":
            line((4, 5), (4, 20), (21, 20))
            line((8, 16), (8, 12))
            line((12, 16), (12, 9))
            line((17, 16), (17, 5))
        case "user":
            painter.drawEllipse(QRectF(8, 4, 8, 8))
            painter.drawArc(QRectF(4, 14, 16, 12), 0, 180 * 16)
        case "settings":
            for y, x in ((6, 14), (12, 9), (18, 16)):
                line((4, y), (20, y))
                painter.setBrush(QColor(color))
                painter.drawEllipse(QRectF(x - 1.6, y - 1.6, 3.2, 3.2))
                painter.setBrush(Qt.NoBrush)
        case "chat":
            line((4, 5), (20, 5), (20, 16), (11, 16), (6, 20), (6, 16), (4, 16), (4, 5))
            line((8, 10), (16, 10))
        case "filter":
            line((3, 5), (21, 5), (15, 12), (15, 18), (9, 20), (9, 12), (3, 5))
        case "heart" | "heart-filled":
            if name == "heart-filled":
                painter.setBrush(ink)
            heart = QPainterPath(QPointF(12, 20))
            heart.cubicTo(9, 17, 3, 13, 3, 9)
            heart.cubicTo(3, 4, 9, 3, 12, 7)
            heart.cubicTo(15, 3, 21, 4, 21, 9)
            heart.cubicTo(21, 13, 15, 17, 12, 20)
            painter.drawPath(heart)
        case "delete":
            line((4, 7), (20, 7))
            line((7, 7), (8, 20), (16, 20), (17, 7))
            line((9, 7), (9, 4), (15, 4), (15, 7))
        case "photo":
            box(3, 5, 18, 14)
            painter.drawEllipse(QRectF(7, 8, 3, 3))
            line((4, 17), (9, 13), (12, 16), (16, 11), (21, 15))
        case "bolt":
            painter.setBrush(ink)
            line((13, 3), (6, 13), (11, 13), (10, 21), (18, 10), (13, 10), (13, 3))
        case "sun":
            painter.drawEllipse(QRectF(8, 8, 8, 8))
            for start, end in (((12, 3), (12, 5)), ((12, 19), (12, 21)), ((3, 12), (5, 12)),
                               ((19, 12), (21, 12)), ((5, 5), (7, 7)), ((17, 17), (19, 19)),
                               ((17, 7), (19, 5)), ((5, 19), (7, 17))):
                line(start, end)
        case "moon":
            moon = QPainterPath(QPointF(12, 4))
            moon.cubicTo(4, 4, 2, 15, 9, 19)
            moon.cubicTo(13, 22, 19, 19, 20, 15)
            moon.cubicTo(14, 17, 8, 10, 12, 4)
            painter.drawPath(moon)

    painter.end()
    return QIcon(image)


def brand():
    row = QHBoxLayout()
    row.setSpacing(10)
    mark = QLabel()
    mark.setFixedSize(38, 38)
    mark.setStyleSheet("background: #5945d9; border-radius: 12px;")
    mark.setAlignment(Qt.AlignCenter)
    mark.setPixmap(icon("bolt", "white").pixmap(29, 29))
    row.addWidget(mark)
    row.addWidget(label("SHIFT", "LogoTitle"))
    row.addStretch()
    return row


class TimeRange(QWidget):
    def __init__(self, start, end):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.start = QTimeEdit(QTime(*start))
        self.end = QTimeEdit(QTime(*end))
        self.separator = label("–", "MutedText")
        self.all_day = QCheckBox("Весь день")
        for field, title in [(self.start, "Начало"), (self.end, "Окончание")]:
            field.setDisplayFormat("HH:mm")
            field.setAccessibleName(title)
            field.setToolTip(title)
            field.timeChanged.connect(self.update_range)
            self.all_day.toggled.connect(field.setDisabled)
        row.addWidget(self.start)
        row.addWidget(self.separator)
        row.addWidget(self.end)
        row.addSpacing(4)
        row.addWidget(self.all_day)
        self.all_day.toggled.connect(self.update_range)

    def update_range(self):
        overnight = self.end.time() < self.start.time() and not self.all_day.isChecked()
        self.separator.setText("+1" if overnight else "–")
        self.separator.setToolTip("Окончание на следующий день" if overnight else "")

    def set_interval(self, interval):
        start, end = interval
        self.all_day.setChecked(interval == (0, DAY))
        self.start.setTime(QTime(start // 60, start % 60))
        end %= DAY
        self.end.setTime(QTime(end // 60, end % 60))

    def text(self):
        if self.all_day.isChecked():
            return "Весь день"
        return f"{self.start.text()} - {self.end.text()}"


def shift_hours(shift):
    if shift.get("live") and not shift["time_window"]:
        return "Уточните дни и часы у работодателя"
    if shift.get("options"):
        day = shift["matched_free_days"][0]
        return f"Возможное окно · {day} · {shift['options'][day]}"
    days = shift["matched_free_days"]
    names = ", ".join(SHORT_DAYS[DAYS.index(day)] for day in days)
    if len(days) == 7:
        names = "Ежедневно"
    time = parse_time(shift["time_window"])
    hours = format_time(time) if time else shift["time_window"]
    prefix = ""
    return f"{prefix}{names or shift['offered_days']}   ·   {hours}"


class WeekTimeline(QWidget):
    """A shared time axis shows the actual time left after subtracting busy periods."""
    COLORS = {
        "Учёба": ("#e2edfc", "#305d94"),
        "Свободно": ("#ccefe6", "#086357"),
        "Отдых": ("#fcecd7", "#92511a"),
        "Работа": ("#e6dfff", "#5032b7"),
    }

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(238)
        self.setMouseTracking(True)
        self.blocks = []
        self.hits = []

    def set_plan(self, plan):
        self.blocks = []
        for index, day in enumerate(plan.days):
            for span in day.available():
                self.blocks.append((index, span, "Свободно"))
            for span, activity in day.busy:
                self.blocks.append((index, span, activity))
        self.update()

    def mouseMoveEvent(self, event):
        for rect, text in reversed(self.hits):
            if rect.contains(event.position()):
                QToolTip.showText(event.globalPosition().toPoint(), text, self)
                return
        QToolTip.hideText()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self.hits = []
        left, right = 50, self.width() - 32
        row_height = (self.height() - 34) / 7
        scale = (right - left) / DAY
        font = QFont("Inter")
        font.setPixelSize(12)
        painter.setFont(font)
        for hour in range(0, 25, 3):
            x = left + hour * 60 * scale
            painter.setPen(QColor(color("muted")))
            painter.drawText(QRectF(x - 24, 0, 48, 25), Qt.AlignCenter, f"{hour:02}:00")
            painter.setPen(QColor(color("line")))
            painter.drawLine(QPointF(x, 30), QPointF(x, self.height() - 4))
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        for index, day in enumerate(SHORT_DAYS):
            y = 30 + index * row_height
            painter.setPen(QColor(color("ink")))
            painter.drawText(QRectF(0, y, 35, row_height), Qt.AlignCenter, day)
            painter.setPen(QColor(color("line")))
            painter.drawLine(QPointF(left, y), QPointF(right, y))
        for index, (start, end), kind in self.blocks:
            background, foreground = self.COLORS.get(kind, ("#f6efe5", "#84531d"))
            y = 30 + index * row_height
            height = min(38, row_height - 6)
            rect = QRectF(left + start * scale, y + (row_height - height) / 2,
                          max(2, (end - start) * scale - 1), height)
            painter.setPen(Qt.NoPen)
            if dark_mode():
                background, foreground = QColor(foreground).darker(170), background
            painter.setBrush(QColor(background))
            painter.drawRoundedRect(rect, 7, 7)
            hours = format_time((start, end))
            self.hits.append((rect, f"{DAYS[index]} · {kind} · {hours}"))
            painter.setPen(QColor(foreground))
            for text in (f"{kind}   {hours}", hours, kind):
                if painter.fontMetrics().horizontalAdvance(text) + 8 <= rect.width():
                    painter.drawText(rect, Qt.AlignCenter, text)
                    break
        painter.end()


class Landscape(QFrame):
    """Layered foothills for the sign-in screen, drawn at the display resolution."""
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        bounds = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 24, 24)
        painter.setClipPath(clip)
        sky = QLinearGradient(0, 0, self.width() * .3, self.height())
        sky.setColorAt(0, QColor("#191843" if dark_mode() else "#493fd1"))
        sky.setColorAt(.54, QColor("#6456c7" if dark_mode() else "#9185ff"))
        sky.setColorAt(.85, QColor("#f3a8af"))
        painter.fillRect(bounds, sky)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#ffe3c9"))
        radius = min(self.width(), self.height()) * .116
        painter.drawEllipse(QPointF(self.width() * .71, self.height() * .62), radius, radius)
        painter.scale(self.width() / 600, self.height() / 720)
        ridges = [
            ("#a693ea", [(0,475),(70,393),(145,460),(263,359),(384,490),(500,436),(600,390)]),
            ("#7766d4", [(0,446),(105,527),(190,468),(330,565),(410,500),(600,412)]),
            ("#5744b6", [(0,470),(130,530),(320,620),(500,517),(600,485)]),
            ("#3a328c", [(0,600),(115,553),(305,630),(468,577),(600,558)]),
            ("#22205c", [(0,601),(130,639),(260,673),(460,625),(600,593)]),
        ]
        for shade, points in ridges:
            path = QPainterPath(QPointF(*points[0]))
            for x, y in points[1:]:
                path.lineTo(x, y)
            path.lineTo(600, 720)
            path.lineTo(0, 720)
            painter.fillPath(path, QColor(shade))
        painter.end()

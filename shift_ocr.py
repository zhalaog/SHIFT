"""Offline Windows OCR. The helper runs separately so a slow OCR service can time out."""
import asyncio
import json
import re
import sys
from statistics import median
from shift_schedule import DAYS, SHORT_DAYS, parse_time

CLOCK = re.compile(r"(?<!\d)([012]?\d)(?:[:.](\d\d))?\s*(?:[-–—−]|до)\s*([012]?\d)[:.](\d\d)(?!\d)")
WEEK = {day.lower(): i for names in (DAYS, SHORT_DAYS) for i, day in enumerate(names)}
WEEK.update({day: i for i, day in enumerate("дүйсенбі сейсенбі сәрсенбі бейсенбі жұма сенбі жексенбі".split())})


def parse_words(words):
    if not words:
        return []
    height = median(w[3] for w in words)
    rows = []
    for word in sorted(words, key=lambda w: w[1]):
        if not rows or word[1] - rows[-1][0][1] > height * .65:
            rows.append([])
        rows[-1].append(word)
    result = []
    headers = []
    day = None
    for row in rows:
        row.sort()
        tokens = [(x, WEEK.get(t.lower().strip(".,:"))) for x, y, width, h, t in row]
        days = [(x, d) for x, d in tokens if d is not None]
        if len(days) > 1:
            headers = days
            continue
        if days and not headers:
            day = days[0][1]
        text = " ".join(w[4] for w in row)
        match = CLOCK.search(text)
        if not match:
            continue
        h, m, end_h, end_m = match.groups()
        time = f"{int(h):02}:{m or '00'} - {int(end_h):02}:{end_m}"
        if not parse_time(time):
            continue
        if headers:
            cells = {}
            for x, y, width, _, token in row:
                if x < headers[0][0] - height * 2 or re.fullmatch(r"[\d:.,–—-]+", token):
                    continue
                _, index = min(headers, key=lambda col: abs(col[0] - x))
                cells.setdefault(index, []).append(token)
            for index, content in cells.items():
                result.append([DAYS[index], time, " ".join(content)])
        else:
            title = text[match.end():].strip(" -—:") or text[:match.start()].strip()
            result.append([DAYS[day] if day is not None else "", time, title or "Пара"])
    return result


async def recognize(path):
    from PySide6.QtGui import QImage
    from PySide6.QtCore import Qt
    from winrt.windows.storage.streams import DataWriter
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from PySide6.QtGui import QImageReader
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError("Не удалось прочитать изображение")
    side = max(image.width(), image.height())
    target = min(3000, OcrEngine.max_image_dimension, side * 2)
    image = image.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGB32)
    writer = DataWriter()
    writer.write_bytes(bytes(image.constBits()))
    bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                    image.width(), image.height(), BitmapAlphaMode.IGNORE)
    engine = OcrEngine.try_create_from_language(Language("ru-RU"))
    if not engine:
        raise ValueError("Установите русский язык распознавания Windows.")
    result = await engine.recognize_async(bitmap)
    words = []
    for line in result.lines:
        for word in line.words:
            box = word.bounding_rect
            words.append((box.x, box.y + box.height / 2, box.width, box.height, word.text))
    return parse_words(words), result.text


if __name__ == "__main__":
    print(json.dumps(asyncio.run(recognize(sys.argv[1]))))


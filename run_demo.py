"""Запуск для защиты. Рабочая база и сетевые настройки не изменяются."""
import os
import runpy
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    os.environ.update(SHIFT_OFFLINE="1", SHIFT_DEMO="1")
    for key in ("SHIFT_SMTP_USER", "SHIFT_SMTP_PASSWORD", "SHIFT_SMTP_HOST"):
        os.environ.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="shift-show-") as demo:
        # В новой папке база заполняется автоматически при инициализации.
        old_dir = os.getcwd()
        try:
            os.chdir(demo)
            runpy.run_path(str(root / "main_shift_app.py"), run_name="__main__")
        finally:
            os.chdir(old_dir)


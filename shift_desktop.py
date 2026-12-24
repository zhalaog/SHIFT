"""Entry point for the portable Windows build. Keep data outside the application."""

import asyncio
import json
import os
import sys
import tempfile
import threading
from pathlib import Path


def check():
    """Smoke test for the packaged build. No production profile or network access."""
    from main_shift_app import (
        QApplication,
        ShiftDetailDialog,
        ShiftMainApplication,
        setup_app,
    )
    from shift_chat import Assistant
    from shift_local_ai import LocalModel

    app = QApplication([])
    setup_app(app)
    win = ShiftMainApplication()
    win.auth_screen.login_demo()
    dialog = Assistant(win.workspace, ShiftDetailDialog)
    dialog.show()
    dialog.ask("Подбери смену на понедельник от 7000")
    app.processEvents()
    if not any("Figma" in j["title"] for j in dialog.dialogue.shown):
        raise RuntimeError("Demo search failed")
    dialog.close()
    m = LocalModel()
    try:
        reply = "".join(
            m.stream(
                [("user", "Сколько будет два плюс два? Ответь одной цифрой.")], "", threading.Event()
            )
        ).strip()
        if not reply:
            raise RuntimeError("Empty model reply")
    finally:
        m.stop()
    win.close()


def run():
    if len(sys.argv) == 3 and sys.argv[1] == "--ocr":
        from shift_ocr import recognize

        os.write(1, json.dumps(asyncio.run(recognize(sys.argv[2]))).encode("ascii"))
        return
    if "--check" in sys.argv:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if "--demo" in sys.argv or "--check" in sys.argv:
        os.environ.update(SHIFT_DEMO="1", SHIFT_OFFLINE="1")
        for key in ("SHIFT_SMTP_USER", "SHIFT_SMTP_PASSWORD", "SHIFT_SMTP_HOST"):
            os.environ.pop(key, None)
        old = Path.cwd()
        with tempfile.TemporaryDirectory(prefix="shift-demo-") as temp:
            os.chdir(temp)
            try:
                if "--check" in sys.argv:
                    check()
                else:
                    from main_shift_app import main

                    main()
            finally:
                os.chdir(old)
    else:
        home = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "SHIFT"
        home.mkdir(parents=True, exist_ok=True)
        os.chdir(home)
        from main_shift_app import main

        main()


if __name__ == "__main__":
    if "--check" in sys.argv:
        try:
            run()
        except Exception:
            import traceback

            (Path(tempfile.gettempdir()) / "shift-check-error.txt").write_text(
                traceback.format_exc(), encoding="utf-8"
            )
            sys.exit(1)
    else:
        run()

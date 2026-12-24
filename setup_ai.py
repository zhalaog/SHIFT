"""Download the optional model and CPU runtime into this project on Windows x64."""

import hashlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from shift_local_ai import MODEL

HF = "https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/d7f544eead698dbd1f15126ef60b45a1e1933222/"
ENGINE = "https://github.com/ggml-org/llama.cpp/releases/download/b8328/llama-b8328-bin-win-cpu-x64.zip"
MODEL_SHA = "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897"
ENGINE_SHA = "9c74a8bcea1c50b4d104fdfef0eee1e70e74e242211028772c63708657c59c85"


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def download(url, path, digest):
    if valid(path, digest):
        return
    part = path.with_suffix(path.suffix + ".part")
    print("Downloading", path.name, flush=True)
    with urllib.request.urlopen(url, timeout=180) as src, part.open("wb") as dest:
        if not src.url.startswith("https://"):
            raise ValueError("HTTPS required")
        for block in iter(lambda: src.read(1024 * 1024), b""):
            dest.write(block)
            print(f"\r{dest.tell() // 1048576} MiB", end="", flush=True)
    print()
    if not valid(part, digest):
        raise ValueError("SHA-256 mismatch: " + path.name)
    part.replace(path)


def extract_engine(archive, folder):
    if not valid(archive, ENGINE_SHA):
        raise ValueError("Invalid runtime archive")
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory(dir=folder) as temp:
        for entry in z.namelist():
            name = Path(entry).name
            if name == "llama-server.exe" or (name.endswith(".dll") and name != "ggml-rpc.dll"):
                item = Path(temp) / name
                with z.open(entry) as src, item.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                item.replace(folder / name)


def main():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise RuntimeError("Windows x64 required")
    target = Path(__file__).resolve().parent / "SHIFT_AI"
    target.mkdir(exist_ok=True)
    if not valid(target / MODEL, MODEL_SHA) and shutil.disk_usage(target).free < 1350000000:
        raise RuntimeError("Free at least 1.35 GB first.")
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        archive = Path(tmp) / "llama.zip"
        download(ENGINE, archive, ENGINE_SHA)
        extract_engine(archive, target / "runtime")
    download(HF + MODEL + "?download=true", target / MODEL, MODEL_SHA)
    print("Ready. Reopen SHIFT.")


if __name__ == "__main__":
    main()

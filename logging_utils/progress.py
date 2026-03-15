from __future__ import annotations

import sys
from datetime import datetime


def _timestamp() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def _write(prefix: str, message: str) -> None:
    sys.stdout.write(f"[{_timestamp()}] {prefix} {message}\n")
    sys.stdout.flush()


def log_stage(message: str) -> None:
    _write("[STAGE]", message)


def log_info(message: str) -> None:
    _write("[INFO ]", message)


def log_error(message: str) -> None:
    _write("[ERROR]", message)


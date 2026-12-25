from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from flask import request
from typing import Any

def _normalise(value: Any) -> str:
    text = str(value or "").replace("\xa0", " ").strip().lower()
    text = re.sub(
        r"^\s*(woj(?:ew[oó]dztwo|\.)?|pow(?:iat|\.)?|miasto|m\.|gm\.?|gmina)\s*[:\-]?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text).strip()

def _parse_date(value: Any, fallback: date | None = None) -> date | None:
    text = str(value or "").strip()
    if not text:
        return fallback
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return fallback

def _requested_date(argument_name: str, label: str) -> date | None:
    raw = str(request.args.get(argument_name) or "").strip()
    if not raw:
        return None
    parsed = _parse_date(raw)
    if parsed is None:
        raise ValueError(f"Nieprawidłowa data „{label}”.")
    return parsed

"""MedSecure protects its own logs.

A logging filter runs the fast pattern layer of the detection engine over
every log line (and every audit detail) and replaces identifiers before they
are written. Request bodies are never logged.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from ..core.normalize import digit_view
from ..detection.patterns import run_patterns

_SKIP = {"AGE", "DATE", "BED_WARD", "PIN_CODE", "URL", "IP_ADDRESS"}
_NAME_AFTER_LABEL = re.compile(
    r"(?i)\b(patient(?:\s+name)?|name|pt|regarding\s+patient|case\s+of)\s*[:=\s]\s*([A-Za-z\u0900-\u0D7F]+(?:\s+[A-Za-z\u0900-\u0D7F]+){0,3})"
)


def scrub(text: str) -> str:
    if not text:
        return text
    if len(text) > 20000:
        cutoff = text[:20000].rfind(" ")
        text = text[:cutoff if cutoff > 19500 else 20000] + " ... [TRUNCATED]"
    cands = [c for c in run_patterns(text, digit_view(text)) if c.entity_type.value not in _SKIP]
    out = text
    for c in sorted(cands, key=lambda c: -c.start):
        out = out[: c.start] + f"[{c.entity_type.value}]" + out[c.end :]
    return _NAME_AFTER_LABEL.sub(lambda m: m.group(1) + ": [NAME]", out)


def scrub_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return scrub(obj)
    if isinstance(obj, dict):
        return {k: scrub_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [scrub_obj(v) for v in obj]
    return obj


class ScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        clean = scrub(msg)
        if clean != msg:
            record.msg, record.args = clean, ()
        if getattr(record, "exc_text", None):
            record.exc_text = scrub(record.exc_text)
        if record.exc_info and len(record.exc_info) == 3 and record.exc_info[1] is not None:
            try:
                exc_str = str(record.exc_info[1])
                clean_exc = scrub(exc_str)
                if clean_exc != exc_str:
                    record.exc_info = (
                        record.exc_info[0],
                        type(record.exc_info[1])(clean_exc),
                        record.exc_info[2],
                    )
            except Exception:
                pass
        return True


def install() -> None:
    f = ScrubFilter()
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "medshield", "fastapi"):
        logger = logging.getLogger(name)
        if not any(isinstance(x, ScrubFilter) for x in logger.filters):
            logger.addFilter(f)
        for h in logger.handlers:
            if not any(isinstance(x, ScrubFilter) for x in h.filters):
                h.addFilter(f)

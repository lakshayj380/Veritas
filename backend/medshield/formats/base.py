"""Format handler contract.

Every structured format turns into *records* of :class:`Segment` objects; a
record is the unit within which names are propagated (one CSV row, one FHIR
bundle, one HL7 message). Handlers rebuild the original format from protected
segment texts, so output stays valid CSV / JSON / FHIR / HL7.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from ..core.models import Segment


class UnsupportedFormat(ValueError):
    pass


@dataclass
class Parsed:
    records: list[list[Segment]]
    profile: dict | None = None
    meta: dict = field(default_factory=dict)

    @property
    def segments(self) -> list[Segment]:
        return [s for r in self.records for s in r]


class TextFamilyHandler(ABC):
    kind: str = ""
    media_type: str = "text/plain"
    extension: str = ".txt"

    @abstractmethod
    def parse(self, data: bytes) -> Parsed: ...

    @abstractmethod
    def rebuild(self, data: bytes, parsed: Parsed, texts: dict[str, str]) -> bytes: ...


def decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(enc)
            if enc == "utf-16" and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return text
        except UnicodeDecodeError:
            continue
    return data.decode("cp1252", errors="replace")

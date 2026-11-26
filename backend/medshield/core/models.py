"""Core data model shared by every MedSecure layer.

A :class:`Finding` is a span of text (or a region of a page) that MedSecure
believes is personally identifying. Findings never leave the protected
processing boundary with their raw value attached unless a caller explicitly
asks for it (see ``Finding.public_dict``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EntityType(str, Enum):
    # People
    PATIENT_NAME = "PATIENT_NAME"
    RELATIVE_NAME = "RELATIVE_NAME"
    PERSON = "PERSON"
    CLINICIAN_NAME = "CLINICIAN_NAME"
    # Government / national identifiers
    AADHAAR = "AADHAAR"
    AADHAAR_MASKED = "AADHAAR_MASKED"
    AADHAAR_VID = "AADHAAR_VID"
    PAN = "PAN"
    ABHA_NUMBER = "ABHA_NUMBER"
    ABHA_ADDRESS = "ABHA_ADDRESS"
    VOTER_ID = "VOTER_ID"
    DRIVING_LICENCE = "DRIVING_LICENCE"
    PASSPORT = "PASSPORT"
    VEHICLE_REG = "VEHICLE_REG"
    # Contact
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    URL = "URL"
    IP_ADDRESS = "IP_ADDRESS"
    ADDRESS = "ADDRESS"
    PIN_CODE = "PIN_CODE"
    # Healthcare
    MEDICAL_RECORD_NUMBER = "MEDICAL_RECORD_NUMBER"
    INSURANCE_ID = "INSURANCE_ID"
    CLINICIAN_ID = "CLINICIAN_ID"
    BED_WARD = "BED_WARD"
    # Financial
    BANK_ACCOUNT = "BANK_ACCOUNT"
    IFSC = "IFSC"
    UPI_ID = "UPI_ID"
    # Time / demographics
    DATE = "DATE"
    DATE_OF_BIRTH = "DATE_OF_BIRTH"
    AGE = "AGE"
    # Visual
    QR_CODE = "QR_CODE"
    FACE = "FACE"
    HANDWRITTEN_FIELD = "HANDWRITTEN_FIELD"


#: Coarse categories used for colour-coding in the UI and for policy defaults.
CATEGORY: dict[EntityType, str] = {
    EntityType.PATIENT_NAME: "name",
    EntityType.RELATIVE_NAME: "name",
    EntityType.PERSON: "name",
    EntityType.CLINICIAN_NAME: "clinician",
    EntityType.CLINICIAN_ID: "clinician",
    EntityType.AADHAAR: "government_id",
    EntityType.AADHAAR_MASKED: "government_id",
    EntityType.AADHAAR_VID: "government_id",
    EntityType.PAN: "government_id",
    EntityType.ABHA_NUMBER: "health_id",
    EntityType.ABHA_ADDRESS: "health_id",
    EntityType.VOTER_ID: "government_id",
    EntityType.DRIVING_LICENCE: "government_id",
    EntityType.PASSPORT: "government_id",
    EntityType.VEHICLE_REG: "government_id",
    EntityType.PHONE: "contact",
    EntityType.EMAIL: "contact",
    EntityType.URL: "contact",
    EntityType.IP_ADDRESS: "contact",
    EntityType.ADDRESS: "location",
    EntityType.PIN_CODE: "location",
    EntityType.MEDICAL_RECORD_NUMBER: "health_id",
    EntityType.INSURANCE_ID: "health_id",
    EntityType.BED_WARD: "quasi",
    EntityType.BANK_ACCOUNT: "financial",
    EntityType.IFSC: "financial",
    EntityType.UPI_ID: "financial",
    EntityType.DATE: "date",
    EntityType.DATE_OF_BIRTH: "date",
    EntityType.AGE: "quasi",
    EntityType.QR_CODE: "visual",
    EntityType.FACE: "visual",
    EntityType.HANDWRITTEN_FIELD: "visual",
}

NAME_TYPES = frozenset(
    {EntityType.PATIENT_NAME, EntityType.RELATIVE_NAME, EntityType.PERSON}
)


class Route(str, Enum):
    """What happens to a finding after fusion."""

    AUTO = "auto"  # high confidence: protected without human input
    REVIEW = "review"  # uncertain: a human reviewer must decide
    SUGGEST = "suggest"  # low confidence: shown, not acted on


class ReviewStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    NOT_REQUIRED = "not_required"


@dataclass(frozen=True)
class BBox:
    """A rectangle on a rendered page, in PDF points (or pixels for images)."""

    page: int
    x0: float
    y0: float
    x1: float
    y1: float

    def as_list(self) -> list[float]:
        return [int(self.page), round(float(self.x0), 2), round(float(self.y0), 2), round(float(self.x1), 2), round(float(self.y1), 2)]


@dataclass
class Finding:
    entity_type: EntityType
    start: int
    end: int
    text: str
    score: float
    sources: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    segment: str = "body"
    route: Route = Route.AUTO
    review: ReviewStatus = ReviewStatus.NOT_REQUIRED
    #: For names: the canonical token list of the person this span refers to.
    canonical: tuple[str, ...] | None = None
    bbox: list[BBox] = field(default_factory=list)
    id: str = ""

    @property
    def category(self) -> str:
        return CATEGORY.get(self.entity_type, "other")

    def overlaps(self, other: "Finding") -> bool:
        return self.segment == other.segment and self.start < other.end and other.start < self.end

    def public_dict(self, include_text: bool = False) -> dict:
        data = {
            "id": self.id,
            "entity_type": self.entity_type.value,
            "category": self.category,
            "start": self.start,
            "end": self.end,
            "segment": self.segment,
            "score": round(self.score, 3),
            "sources": sorted(set(self.sources)),
            "reasons": self.reasons,
            "route": self.route.value,
            "review": self.review.value,
            "bbox": [b.as_list() for b in self.bbox],
        }
        if include_text:
            data["text"] = self.text
        return data


@dataclass
class Segment:
    """A unit of text inside a record.

    Free text is one segment. A CSV cell, a JSON value or an HL7 field is a
    segment whose ``label`` carries the column, key or field meaning.
    """

    id: str
    text: str
    label: str | None = None
    #: Optional hint from a structural parser (e.g. HL7 PID-5 is a name).
    type_hint: EntityType | None = None

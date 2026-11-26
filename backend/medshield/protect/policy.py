"""Purpose-bound de-identification policies.

A policy maps every entity type to an action. The three presets mirror the
purposes a hospital actually shares data for; tenants can derive their own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..core.models import EntityType as E


class Action(str, Enum):
    REDACT = "redact"  # [PATIENT_NAME]
    MASK = "mask"  # R** S*****, XXXX XXXX 1234
    SURROGATE = "surrogate"  # consistent realistic fake value
    TOKEN = "token"  # consistent opaque token, e.g. MRN-7F3A21
    SHIFT = "shift"  # per-patient date shift
    YEAR = "year"  # keep only the year
    GENERALIZE = "generalize"  # age band, PIN prefix, district
    KEEP = "keep"


NAMES = (E.PATIENT_NAME, E.RELATIVE_NAME, E.PERSON)
GOV_IDS = (E.AADHAAR, E.AADHAAR_MASKED, E.AADHAAR_VID, E.PAN, E.VOTER_ID, E.DRIVING_LICENCE, E.PASSPORT, E.VEHICLE_REG)
HEALTH_IDS = (E.ABHA_NUMBER, E.ABHA_ADDRESS, E.MEDICAL_RECORD_NUMBER, E.INSURANCE_ID)
CONTACT = (E.PHONE, E.EMAIL, E.URL, E.IP_ADDRESS)
FINANCIAL = (E.BANK_ACCOUNT, E.IFSC, E.UPI_ID)
VISUAL = (E.QR_CODE, E.FACE, E.HANDWRITTEN_FIELD)


def _all(types, action) -> dict[E, Action]:
    return {t: action for t in types}


@dataclass(frozen=True)
class Policy:
    key: str
    title: str
    purpose: str
    actions: dict[E, Action] = field(default_factory=dict)
    #: Embed a per-recipient fingerprint in surrogate choice (leak tracing).
    fingerprint: bool = False

    def action(self, etype: E) -> Action:
        return self.actions.get(etype, Action.REDACT)

    def removes(self, etype: E) -> bool:
        return self.action(etype) is not Action.KEEP

    def describe(self) -> dict:
        return {
            "key": self.key,
            "title": self.title,
            "purpose": self.purpose,
            "fingerprint": self.fingerprint,
            "actions": {k.value: v.value for k, v in sorted(self.actions.items(), key=lambda kv: kv[0].value)},
        }


RESEARCH = Policy(
    "research",
    "Research",
    "Cohort studies and model training: identities removed, timelines and linkage preserved.",
    {
        **_all(NAMES, Action.SURROGATE),
        E.CLINICIAN_NAME: Action.KEEP,
        E.CLINICIAN_ID: Action.TOKEN,
        **_all(GOV_IDS, Action.TOKEN),
        **_all(HEALTH_IDS, Action.TOKEN),
        E.PHONE: Action.SURROGATE,
        E.EMAIL: Action.SURROGATE,
        E.URL: Action.REDACT,
        E.IP_ADDRESS: Action.REDACT,
        **_all(FINANCIAL, Action.REDACT),
        E.ADDRESS: Action.GENERALIZE,
        E.PIN_CODE: Action.GENERALIZE,
        E.DATE: Action.SHIFT,
        E.DATE_OF_BIRTH: Action.SHIFT,
        E.AGE: Action.GENERALIZE,
        E.BED_WARD: Action.REDACT,
        **_all(VISUAL, Action.REDACT),
    },
    fingerprint=True,
)

PUBLIC = Policy(
    "public",
    "Public / Safe Harbor",
    "Publication and case reports: every direct identifier removed, dates reduced to year.",
    {
        **_all(NAMES, Action.REDACT),
        E.CLINICIAN_NAME: Action.REDACT,
        E.CLINICIAN_ID: Action.REDACT,
        **_all(GOV_IDS, Action.REDACT),
        **_all(HEALTH_IDS, Action.REDACT),
        **_all(CONTACT, Action.REDACT),
        **_all(FINANCIAL, Action.REDACT),
        E.ADDRESS: Action.REDACT,
        E.PIN_CODE: Action.REDACT,
        E.DATE: Action.YEAR,
        E.DATE_OF_BIRTH: Action.YEAR,
        E.AGE: Action.GENERALIZE,
        E.BED_WARD: Action.REDACT,
        **_all(VISUAL, Action.REDACT),
    },
)

INTERNAL = Policy(
    "internal",
    "Internal share",
    "Billing and cross-department hand-offs: values masked for display, dates kept.",
    {
        **_all(NAMES, Action.MASK),
        E.CLINICIAN_NAME: Action.KEEP,
        E.CLINICIAN_ID: Action.KEEP,
        **_all(GOV_IDS, Action.MASK),
        **_all(HEALTH_IDS, Action.MASK),
        **_all(CONTACT, Action.MASK),
        **_all(FINANCIAL, Action.MASK),
        E.ADDRESS: Action.GENERALIZE,
        E.PIN_CODE: Action.KEEP,
        E.DATE: Action.KEEP,
        E.DATE_OF_BIRTH: Action.MASK,
        E.AGE: Action.KEEP,
        E.BED_WARD: Action.KEEP,
        **_all(VISUAL, Action.REDACT),
    },
)

PRESETS: dict[str, Policy] = {p.key: p for p in (RESEARCH, PUBLIC, INTERNAL)}


def get_policy(key: str) -> Policy:
    try:
        return PRESETS[key]
    except KeyError as exc:
        raise ValueError(f"Unknown policy '{key}'. Choose one of: {', '.join(PRESETS)}") from exc

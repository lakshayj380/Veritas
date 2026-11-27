"""Structural validators for Indian identifiers.

A passing checksum means the value is *well formed*; it never proves the
identifier belongs to a real person. Validators exist to cut false positives
(a 12-digit lab accession number rarely passes Verhoeff by chance: ~10%).
"""

from __future__ import annotations

from .normalize import digits_only

# Verhoeff tables (dihedral group D5)
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_valid(number: str) -> bool:
    digits = digits_only(number)
    if not digits:
        return False
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def verhoeff_check_digit(number: str) -> str:
    digits = digits_only(number)
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return str(_INV[c])


def is_aadhaar(value: str) -> bool:
    d = digits_only(value)
    return len(d) == 12 and d[0] not in "01" and verhoeff_valid(d)


def is_vid(value: str) -> bool:
    d = digits_only(value)
    return len(d) == 16 and verhoeff_valid(d)


def is_abha_number(value: str) -> bool:
    d = digits_only(value)
    return len(d) == 14 and (d.startswith("14") or d.startswith("91") or d.startswith("21"))


#: 4th character of a PAN encodes the holder type.
PAN_HOLDER_TYPES = {
    "P": "individual",
    "C": "company",
    "H": "hindu undivided family",
    "F": "firm",
    "A": "association of persons",
    "T": "trust",
    "B": "body of individuals",
    "L": "local authority",
    "J": "artificial juridical person",
    "G": "government",
}


def pan_holder_type(pan: str) -> str | None:
    pan = pan.strip().upper()
    if len(pan) != 10:
        return None
    return PAN_HOLDER_TYPES.get(pan[3])


def indian_mobile(value: str) -> str | None:
    """Return the 10-digit subscriber number if ``value`` is an Indian mobile."""
    d = digits_only(value)
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    elif len(d) == 11 and d.startswith("0"):
        d = d[1:]
    if len(d) == 10 and d[0] in "6789":
        return d
    return None


STATE_CODES = {
    "AN", "AP", "AR", "AS", "BR", "CH", "CG", "CT", "DD", "DL", "DN", "GA", "GJ", "HP", "HR", "JH",
    "JK", "KA", "KL", "LA", "LD", "MH", "ML", "MN", "MP", "MZ", "NL", "OD", "OR", "PB", "PY", "RJ",
    "SK", "TG", "TN", "TR", "TS", "UK", "UP", "UA", "WB", "BH",
}


def valid_state_code(code: str) -> bool:
    return code.upper() in STATE_CODES


def plausible_licence_year(year: str) -> bool:
    try:
        y = int(year)
    except ValueError:
        return False
    return 1950 <= y <= 2030

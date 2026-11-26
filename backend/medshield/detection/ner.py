"""Optional statistical NER layer (spaCy).

spaCy's models are small *discriminative* token classifiers: they label spans,
they do not generate text. The layer is optional; when spaCy or a model is not
installed MedSecure runs on its deterministic layers alone.
"""

from __future__ import annotations

import logging
import os
import re
from functools import lru_cache

from ..core.models import EntityType as E
from .gazetteer import gazetteer
from .patterns import Candidate

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _nlp():
    if os.environ.get("MEDSHIELD_DISABLE_NER") == "1":
        return None
    try:
        import spacy

        model = os.environ.get("MEDSHIELD_SPACY_MODEL", "en_core_web_sm")
        return spacy.load(model, disable=["lemmatizer", "textcat"])
    except Exception as exc:  # pragma: no cover - depends on environment
        log.info("spaCy NER layer disabled: %s", exc)
        return None


def ner_available() -> bool:
    return _nlp() is not None


def detect_ner(text: str) -> list[Candidate]:
    nlp = _nlp()
    if nlp is None or not text.strip():
        return []
    g = gazetteer()
    out: list[Candidate] = []
    for ent in nlp(text).ents:
        if ent.label_ != "PERSON":
            continue
        words = [w for w in ent.text.replace("\n", " ").split() if w]
        if not words or any(ch.isdigit() for ch in ent.text):
            continue
        alpha = [w for w in words if w.isalpha()]
        if not alpha or (any(g.is_clinical(w) for w in alpha) and not any(g.kind(w) for w in alpha)):
            continue
        if "\n" in ent.text:
            continue
        # trim trailing words that are not name-like ("Priya Verma ko OPD" -> "Priya Verma")
        from .names import STOP_WORDS
        parts = list(re.finditer(r"\S+", ent.text))
        while parts and (parts[-1].group(0).lower() in STOP_WORDS or g.is_clinical(parts[-1].group(0))
                         or (parts[-1].group(0).isupper() and not g.kind(parts[-1].group(0)))):
            parts.pop()
        while parts and (parts[0].group(0).lower() in STOP_WORDS or g.is_clinical(parts[0].group(0))):
            parts.pop(0)
        if not parts:
            continue
        start, end = ent.start_char + parts[0].start(), ent.start_char + parts[-1].end()
        words = [p.group(0) for p in parts]
        support = any(g.kind(w) for w in words)
        if support:
            score = 0.82
        elif len(words) >= 2:
            score = 0.66  # two capitalised unknown words: worth a reviewer's look
        else:
            score = 0.45  # a single unknown word ("Thrombolysed", "Wristband"): suggestion only
        out.append(Candidate(E.PERSON, start, end, score, "ner:spacy",
                             "spaCy PERSON entity" + (" with gazetteer support" if support else "")))
    return out

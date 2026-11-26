from medshield.core.models import EntityType as E
from medshield.core.models import Route, Segment
from medshield.detection.engine import DetectionEngine, EngineConfig

NOTE = """Patient Name: Ram Kumar Sharma   Age/Sex: 54/M
S/o Late Shri Mohan Lal Sharma
Pt SHARMA, RAM K. admitted with chest pain. Known case of Parkinson disease.
राम शर्मा जी को ECG के लिए भेजा।
Seen by Dr. Anita Rao (Cardiology).
Mr Sharma advised Tab Ecosprin 75 mg OD.
Signed: R.K.S."""


def findings(text, **cfg):
    return DetectionEngine(EngineConfig(**cfg)).analyze_text(text)


def by_text(fs):
    return {f.text: f for f in fs}


def test_anchor_and_every_variant_is_found():
    got = by_text(findings(NOTE))
    for variant in ["Ram Kumar Sharma", "SHARMA, RAM K.", "राम शर्मा", "Sharma", "R.K.S."]:
        assert variant in got, variant
        assert got[variant].entity_type is E.PATIENT_NAME
        assert got[variant].route is Route.AUTO


def test_relative_is_typed_as_relative():
    got = by_text(findings(NOTE))
    assert got["Mohan Lal Sharma"].entity_type is E.RELATIVE_NAME


def test_clinician_is_kept_separate():
    got = by_text(findings(NOTE))
    assert got["Anita Rao"].entity_type is E.CLINICIAN_NAME


def test_eponymous_disease_and_drug_not_redacted():
    texts = {f.text for f in findings(NOTE)}
    assert not any("Parkinson" in t for t in texts)
    assert not any("Ecosprin" in t for t in texts)


def test_last_name_first_without_any_label_after_anchor():
    text = "Name: Neha Gupta\nFollow-up: GUPTA NEHA reviewed. Gupta, N. stable."
    got = by_text(findings(text))
    assert got["GUPTA NEHA"].entity_type is E.PATIENT_NAME
    assert got["Gupta, N."].entity_type is E.PATIENT_NAME


def test_ocr_misspelling_is_propagated():
    got = by_text(findings("Patient Name: Rajesh Srivastava\nRajesh Srivastva tolerated diet."))
    assert "Rajesh Srivastva" in got


def test_devanagari_anchor_and_latin_mention():
    got = by_text(findings("नाम: सुनीता देवी\nSunita Devi ko bukhar hai, Sunita ji ko dawa di."))
    assert "सुनीता देवी" in got
    assert "Sunita Devi" in got
    assert got["Sunita Devi"].entity_type is E.PATIENT_NAME


def test_hinglish_unlabelled_name_with_gazetteer():
    got = by_text(findings("aaj Priya Verma ko OPD mein dekha, BP normal tha"))
    assert "Priya Verma" in got


def test_doctor_sharing_patient_surname_goes_to_review():
    fs = findings("Patient Name: Ram Kumar Sharma\nSeen by Dr. Sharma in OPD.")
    clin = [f for f in fs if f.entity_type is E.CLINICIAN_NAME]
    assert clin and any(f.route is Route.REVIEW for f in clin)


def test_address_label_and_structure():
    got = by_text(findings("Address: H.No 12, Gali No 4, Indira Nagar, Lucknow - 226016\nMob: 9876543210"))
    addr = [f for f in got.values() if f.entity_type is E.ADDRESS]
    assert addr and "Indira Nagar" in addr[0].text and "226016" in addr[0].text
    assert not any(f.entity_type is E.PERSON for f in got.values())


def test_structured_segments_column_order_does_not_matter():
    segs = [Segment("r1.c3", "Sharma Ram", label="col_3", type_hint=E.PATIENT_NAME),
            Segment("r1.c1", "Ram Sharma ko dard", label="notes")]
    fs = DetectionEngine().analyze_segments(segs)
    assert {f.segment for f in fs} == {"r1.c3", "r1.c1"}


def test_alternate_config_has_no_propagation():
    eng = DetectionEngine(EngineConfig.alternate())
    assert "propagation" not in eng.layers and "ner:spacy" not in eng.layers


def test_tenant_custom_pattern():
    eng = DetectionEngine(EngineConfig(custom_patterns=[("MEDICAL_RECORD_NUMBER", r"\bKGMU-\d{6}\b", 0.95)]))
    assert any(f.entity_type is E.MEDICAL_RECORD_NUMBER for f in eng.analyze_text("ref KGMU-123456 today"))

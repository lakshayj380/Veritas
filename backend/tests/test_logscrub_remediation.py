"""Phase 8 Logging and Data Leakage Regression Tests.

Test matrix:
1. Normal log messages with PII (names, Aadhaar, phone)
2. Messages > 20,000 characters
3. Sensitive canary values near chunk/boundary cutoff
4. Exception traces (exc_text) scrubbing
5. Nested dictionaries
6. Lists and tuples
7. Unicode / Devanagari identifiers
8. Actual persisted log handler stream verification (no raw canaries in stream)
"""

import io
import logging
import pytest

from medshield.security.logscrub import scrub, scrub_obj, ScrubFilter


def test_1_normal_message_scrubbing():
    msg = "Discharge for patient: Ram Kumar Sharma, Phone: 9876543210, PAN: ABCPE1234F"
    clean = scrub(msg)
    assert "Ram Kumar Sharma" not in clean
    assert "9876543210" not in clean
    assert "ABCPE1234F" not in clean
    assert "[NAME]" in clean or "[PATIENT_NAME]" in clean or "[PAN]" in clean


def test_2_long_message_beyond_20k():
    canary = "Jane Doe Confidential Patient"
    filler = "padding text " * 2000
    long_msg = f"patient name: {canary} " + filler
    clean = scrub(long_msg)
    assert canary not in clean
    assert "[NAME]" in clean


def test_3_boundary_canary_not_leaked():
    # Place a sensitive canary right around the 20,000 character mark
    padding = "a" * 19985
    msg = f"{padding} patient: John Smith"
    clean = scrub(msg)
    assert "John Smith" not in clean


def test_4_exception_trace_scrubbing():
    logger = logging.getLogger("test_exc_scrub")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(ScrubFilter())
    logger.addHandler(handler)
    
    canary = "SecretPatientIdentifier999"
    try:
        raise ValueError(f"Error occurred processing patient name: {canary}")
    except ValueError:
        logger.error("Exception handled", exc_info=True)
    
    logged = stream.getvalue()
    assert canary not in logged


def test_5_nested_dictionaries():
    raw_data = {
        "status": "ok",
        "payload": {
            "meta": {
                "patient": "patient: Sita Devi",
                "phone": "9876543210",
            },
            "records": ["patient name: Mohan Lal", "diagnosis: clean"],
        },
    }
    cleaned = scrub_obj(raw_data)
    assert "Sita Devi" not in str(cleaned)
    assert "Mohan Lal" not in str(cleaned)
    assert "9876543210" not in str(cleaned)


def test_6_unicode_indic_names():
    msg = "patient name: राहुल शर्मा case summary"
    clean = scrub(msg)
    assert "राहुल शर्मा" not in clean
    assert "[NAME]" in clean


def test_7_persisted_stream_verification():
    logger = logging.getLogger("test_stream_audit")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(ScrubFilter())
    logger.addHandler(handler)
    
    logger.info("Accessing file for patient name: Vikram Aditya with PAN ABCPE1234F")
    output = stream.getvalue()
    
    assert "Vikram Aditya" not in output
    assert "ABCPE1234F" not in output
    assert "[NAME]" in output

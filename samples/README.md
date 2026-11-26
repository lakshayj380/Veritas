# Synthetic demo samples

Every person, number and address in these files is **fictional**. Aadhaar-format values carry a valid Verhoeff check digit only so that the validator can be demonstrated. They are not real identities.

| File | What it shows |
|---|---|
| `discharge_summary.txt` | Messy Hinglish note: last name first, initials, Devanagari mention, Aadhaar split across lines, OCR-damaged phone (`4321O`) |
| `discharge_summary.pdf` | The same note as a digital PDF, plus a wristband QR code carrying identity, author metadata, an attachment and an annotation |
| `fake_redaction.pdf` | The classic failure: black boxes drawn *over* text that is still extractable |
| `handwritten_form.png` | OPD form with printed labels and handwritten values, plus an unlabelled margin scribble |
| `handwritten_form_scan.pdf` | The same form as a scanned (image-only) PDF |
| `registry_messy.csv` | Lying headers (`col_3`, `ref`, `naam_pita`), shuffled columns, mixed phone formats, masked Aadhaar |
| `patient_bundle.fhir.json` | FHIR R4 bundle: Patient + Observation with narrative mentions |
| `adt_admission.hl7` | HL7 v2 ADT^A01, names `FAMILY^GIVEN` (last name first, by standard) |

Regenerate with:

```bash
python samples/generate.py
```

`fonts/Kalam-Regular.ttf` (Indian Type Foundry) is used under the SIL Open Font License 1.1 to render the handwriting and Devanagari text.

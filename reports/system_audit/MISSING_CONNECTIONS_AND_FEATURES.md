# Missing connections and features (partial)

## A. Code present but not connected
The optional spaCy NER layer in `detection/ner.py` runs only when its model is available. No exhaustive unreachable-code analysis has been performed.

## B. Frontend–backend
`lib/auth.tsx` previously swallowed failed session restoration after login; it now propagates failure to the login form. Full button, schema and browser audit remains open. Several security and review pages suppress loading errors, including `pages/Review.tsx` and `pages/Security.tsx`.

## C. Firebase
No SDK initialization, token exchange, UID mapping, session verification, emulator integration or Firebase sign-in exists. Current flows use local passwords.

## D. Detection, review, storage and export
The primary path is connected in `pipeline.py`, `services.py` and API routers, and the synthetic text workflow passed API tests. OCR verification is incomplete without Tesseract. Exhaustive format and service reachability tests remain open.

## E. Required features
Firebase password reset, disabled/revoked Firebase account handling, secure revocation of copied sessions, real browser end-to-end tests, and isolated network-offline tests are missing or unverified. Provider configuration and full production security hardening remain open.

-- Apply after 001 using the separate migration role on a tested database.
BEGIN;
ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1;
INSERT INTO medshield_schema_migrations (version) VALUES ('002_user_token_version');
COMMIT;

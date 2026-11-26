-- Immutable initial PostgreSQL schema generated from the existing MedSecure models.
-- Apply only to a verified empty disposable development database with a direct migration role.
-- Ordinary application startup must never execute this file.
BEGIN;

CREATE TABLE approvals (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	document_id VARCHAR(32) NOT NULL,
	version INTEGER NOT NULL,
	sha256 VARCHAR(64) NOT NULL,
	approver_id VARCHAR(32) NOT NULL,
	note VARCHAR(500) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX ix_approvals_document_id ON approvals (document_id);

CREATE INDEX ix_approvals_tenant_id ON approvals (tenant_id);

CREATE TABLE audit_events (
	id SERIAL NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	seq INTEGER,
	ts TIMESTAMP WITH TIME ZONE NOT NULL,
	actor_id VARCHAR(32) NOT NULL,
	actor_role VARCHAR(40) NOT NULL,
	action VARCHAR(60) NOT NULL,
	target VARCHAR(80) NOT NULL,
	outcome VARCHAR(20) NOT NULL,
	details JSON NOT NULL,
	prev_hash VARCHAR(64) NOT NULL,
	hash VARCHAR(64) NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_audit_tenant_seq UNIQUE (tenant_id, seq)
);

CREATE INDEX ix_audit_events_action ON audit_events (action);

CREATE INDEX ix_audit_events_tenant_id ON audit_events (tenant_id);

CREATE TABLE document_versions (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	document_id VARCHAR(32) NOT NULL,
	number INTEGER NOT NULL,
	role VARCHAR(20) NOT NULL,
	parent INTEGER,
	object_id VARCHAR(32),
	sha256 VARCHAR(64) NOT NULL,
	outcome VARCHAR(40),
	report JSON NOT NULL,
	actions JSON NOT NULL,
	created_by VARCHAR(32) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX ix_document_versions_document_id ON document_versions (document_id);

CREATE INDEX ix_document_versions_tenant_id ON document_versions (tenant_id);

CREATE TABLE documents (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	owner_id VARCHAR(32) NOT NULL,
	reviewer_id VARCHAR(32),
	filename_enc BYTEA NOT NULL,
	filename_key BYTEA NOT NULL,
	extension VARCHAR(12) NOT NULL,
	kind VARCHAR(20) NOT NULL,
	policy VARCHAR(20) NOT NULL,
	purpose VARCHAR(300) NOT NULL,
	state VARCHAR(40) NOT NULL,
	state_reason VARCHAR(300) NOT NULL,
	size INTEGER NOT NULL,
	honeytoken BOOLEAN NOT NULL,
	summary JSON NOT NULL,
	current_version INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX ix_documents_state ON documents (state);

CREATE INDEX ix_documents_tenant_id ON documents (tenant_id);

CREATE TABLE exports (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	document_id VARCHAR(32) NOT NULL,
	version INTEGER NOT NULL,
	object_id VARCHAR(32) NOT NULL,
	sha256 VARCHAR(64) NOT NULL,
	recipient VARCHAR(200) NOT NULL,
	purpose VARCHAR(300) NOT NULL,
	fingerprint_tokens JSON NOT NULL,
	created_by VARCHAR(32) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	downloads INTEGER NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX ix_exports_document_id ON exports (document_id);

CREATE INDEX ix_exports_tenant_id ON exports (tenant_id);

CREATE TABLE findings (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	document_id VARCHAR(32) NOT NULL,
	key VARCHAR(80) NOT NULL,
	entity_type VARCHAR(40) NOT NULL,
	category VARCHAR(30) NOT NULL,
	score FLOAT NOT NULL,
	route VARCHAR(10) NOT NULL,
	review VARCHAR(15) NOT NULL,
	segment VARCHAR(200) NOT NULL,
	start INTEGER NOT NULL,
	"end" INTEGER NOT NULL,
	bbox JSON NOT NULL,
	sources JSON NOT NULL,
	reasons JSON NOT NULL,
	manual BOOLEAN NOT NULL,
	decided_by VARCHAR(32),
	decided_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id)
);

CREATE INDEX ix_findings_document_id ON findings (document_id);

CREATE INDEX ix_findings_tenant_id ON findings (tenant_id);

CREATE TABLE object_keys (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	document_id VARCHAR(32) NOT NULL,
	area VARCHAR(30) NOT NULL,
	wrapped_dek BYTEA NOT NULL,
	key_version INTEGER NOT NULL,
	sha256 VARCHAR(64) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX ix_object_keys_document_id ON object_keys (document_id);

CREATE INDEX ix_object_keys_tenant_id ON object_keys (tenant_id);

CREATE TABLE revoked_sessions (
	id VARCHAR(64) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX ix_revoked_sessions_expires_at ON revoked_sessions (expires_at);

CREATE INDEX ix_revoked_sessions_tenant_id ON revoked_sessions (tenant_id);

CREATE TABLE security_alerts (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	ts TIMESTAMP WITH TIME ZONE NOT NULL,
	severity VARCHAR(10) NOT NULL,
	rule VARCHAR(60) NOT NULL,
	actor_id VARCHAR(32) NOT NULL,
	target VARCHAR(80) NOT NULL,
	details JSON NOT NULL,
	acknowledged_by VARCHAR(32),
	PRIMARY KEY (id)
);

CREATE INDEX ix_security_alerts_tenant_id ON security_alerts (tenant_id);

CREATE TABLE tenants (
	id VARCHAR(40) NOT NULL,
	name VARCHAR(200) NOT NULL,
	dual_control BOOLEAN NOT NULL,
	stepup_required BOOLEAN NOT NULL,
	samples_job VARCHAR(32),
	samples_loading BOOLEAN NOT NULL,
	samples_error BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE users (
	id VARCHAR(32) NOT NULL,
	tenant_id VARCHAR(40) NOT NULL,
	email VARCHAR(200) NOT NULL,
	name VARCHAR(200) NOT NULL,
	role VARCHAR(40) NOT NULL,
	password_hash VARCHAR(300) NOT NULL,
	active BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (id),
	UNIQUE (email)
);

CREATE INDEX ix_users_tenant_id ON users (tenant_id);

CREATE TABLE firebase_identities (
	uid VARCHAR(256) NOT NULL,
	user_id VARCHAR(32) NOT NULL,
	PRIMARY KEY (uid),
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE UNIQUE INDEX ix_firebase_identities_user_id ON firebase_identities (user_id);

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON documents USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE object_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE object_keys FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON object_keys USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON document_versions USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE findings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON findings USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE approvals FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON approvals USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE exports ENABLE ROW LEVEL SECURITY;
ALTER TABLE exports FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON exports USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON audit_events USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE security_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_alerts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON security_alerts USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE revoked_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE revoked_sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON revoked_sessions USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

CREATE TABLE medshield_schema_migrations (version VARCHAR(64) PRIMARY KEY);
INSERT INTO medshield_schema_migrations (version) VALUES ('001_initial_postgresql');
COMMIT;

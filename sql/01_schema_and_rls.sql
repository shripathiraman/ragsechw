-- Enterprise RAG Schema & Row-Level Security (RLS)
-- Owned by admin role (fde); runtime retrieval uses rag_reader (NOBYPASSRLS, SELECT-only).

CREATE EXTENSION IF NOT EXISTS vector;

DROP TABLE IF EXISTS chunks CASCADE;
DROP TABLE IF EXISTS document_permissions CASCADE;
DROP TABLE IF EXISTS user_groups CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS groups CASCADE;
DROP TABLE IF EXISTS documents CASCADE;

CREATE TABLE groups (
    group_name TEXT PRIMARY KEY,
    display_name TEXT NOT NULL
);

CREATE TABLE users (
    username TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE user_groups (
    username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    group_name TEXT NOT NULL REFERENCES groups(group_name) ON DELETE CASCADE,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (username, group_name)
);

CREATE TABLE documents (
    doc_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    title TEXT NOT NULL,
    source_path TEXT NOT NULL,
    source_url TEXT NOT NULL,
    knowledge_area TEXT NOT NULL,
    access_classification TEXT NOT NULL CHECK (access_classification IN ('shared', 'restricted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE document_permissions (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    group_name TEXT NOT NULL REFERENCES groups(group_name) ON DELETE CASCADE,
    PRIMARY KEY (doc_id, group_name)
);

CREATE TABLE chunks (
    chunk_id BIGSERIAL PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    chunk_strategy TEXT NOT NULL DEFAULT 'markdown_aware',
    seq_num INTEGER NOT NULL,
    heading_path TEXT NOT NULL,
    chunk_text TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    embedding vector(384) NOT NULL,
    UNIQUE (doc_id, chunk_strategy, seq_num)
);

CREATE INDEX idx_chunks_doc_id ON chunks(doc_id);
CREATE INDEX idx_chunks_strategy ON chunks(chunk_strategy);
CREATE INDEX idx_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_user_groups_username ON user_groups(username);
CREATE INDEX idx_doc_perms_group ON document_permissions(group_name);

-- Grants: least privilege
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

GRANT SELECT, INSERT, UPDATE, DELETE ON groups, users, user_groups, documents, document_permissions, chunks TO rag_ingestor;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO rag_ingestor;

GRANT SELECT ON groups, users, user_groups, documents, document_permissions, chunks TO rag_reader;

-- Enable & force RLS so even queries directly on chunks or documents cannot bypass policy
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;

ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks FORCE ROW LEVEL SECURITY;

-- Ingestion/management policy for rag_ingestor
CREATE POLICY ingestor_all_documents ON documents
    FOR ALL TO rag_ingestor
    USING (true)
    WITH CHECK (true);

CREATE POLICY ingestor_all_chunks ON chunks
    FOR ALL TO rag_ingestor
    USING (true)
    WITH CHECK (true);

-- Strict fail-closed RLS policies for rag_reader
CREATE POLICY reader_access_documents ON documents
    FOR SELECT TO rag_reader
    USING (
        EXISTS (
            SELECT 1 FROM users u
            WHERE u.username = current_setting('app.current_user_id', true)
              AND u.is_active = TRUE
        )
        AND (
            access_classification = 'shared'
            OR EXISTS (
                SELECT 1
                FROM document_permissions dp
                JOIN user_groups ug ON ug.group_name = dp.group_name
                WHERE dp.doc_id = documents.doc_id
                  AND ug.username = current_setting('app.current_user_id', true)
            )
        )
    );

CREATE POLICY reader_access_chunks ON chunks
    FOR SELECT TO rag_reader
    USING (
        EXISTS (
            SELECT 1 FROM users u
            WHERE u.username = current_setting('app.current_user_id', true)
              AND u.is_active = TRUE
        )
        AND EXISTS (
            SELECT 1 FROM documents d
            WHERE d.doc_id = chunks.doc_id
              AND (
                  d.access_classification = 'shared'
                  OR EXISTS (
                      SELECT 1
                      FROM document_permissions dp
                      JOIN user_groups ug ON ug.group_name = dp.group_name
                      WHERE dp.doc_id = d.doc_id
                        AND ug.username = current_setting('app.current_user_id', true)
                  )
              )
        )
    );

-- Seed organizational groups & demo employees
INSERT INTO groups (group_name, display_name) VALUES
    ('application_engineering', 'Application Engineering'),
    ('platform_engineering', 'Platform Engineering'),
    ('security_engineering', 'Security Engineering');

INSERT INTO users (username, display_name, is_active) VALUES
    ('priya', 'Priya', TRUE),
    ('arjun', 'Arjun', TRUE),
    ('meena', 'Meena', TRUE),
    ('divya', 'Divya', TRUE);

INSERT INTO user_groups (username, group_name) VALUES
    ('priya', 'application_engineering'),
    ('arjun', 'platform_engineering'),
    ('meena', 'security_engineering'),
    ('divya', 'application_engineering'),
    ('divya', 'security_engineering');

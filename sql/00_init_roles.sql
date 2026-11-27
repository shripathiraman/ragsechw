-- Bootstrap least-privilege roles (executed once as DB admin/superuser)
-- Note: Password values are set via psql variables or ALTER ROLE in local setup, never committed.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_ingestor') THEN
        CREATE ROLE rag_ingestor LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_reader') THEN
        CREATE ROLE rag_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO rag_ingestor, rag_reader;

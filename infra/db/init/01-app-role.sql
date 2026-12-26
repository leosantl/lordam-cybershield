-- Papel de runtime da aplicação: NUNCA superuser, NUNCA BYPASSRLS.
-- As migrações rodam com o usuário "owner" (POSTGRES_USER); o app conecta
-- com este papel, garantindo que FORCE ROW LEVEL SECURITY se aplique sempre.
CREATE ROLE lordam_app LOGIN PASSWORD 'change_me_in_env' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE lordam TO lordam_app;

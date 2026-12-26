# backend/app/core/security.py
# Placeholder minimo exigido pelas fixtures da Task 23 (ver nota na linha 1304
# do plano: "hash_password vem da Task 25; se executada fora de ordem,
# implementar um placeholder passlib simples primeiro"). A Task 25 deve
# completar este modulo com verify_password/create_access_token/decode_access_token.
import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")

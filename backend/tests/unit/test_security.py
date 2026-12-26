import time
import pytest
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token

def test_password_hash_roundtrip():
    h = hash_password("Secret123!")
    assert verify_password("Secret123!", h)
    assert not verify_password("wrong", h)

def test_jwt_roundtrip():
    token = create_access_token({"sub": "user-1", "tenant_id": "tenant-1", "role": "administrador"})
    claims = decode_access_token(token)
    assert claims["sub"] == "user-1"
    assert claims["tenant_id"] == "tenant-1"

def test_jwt_rejects_tampered_token():
    token = create_access_token({"sub": "user-1", "tenant_id": "tenant-1"})
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(Exception):
        decode_access_token(tampered)

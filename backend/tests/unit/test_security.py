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

import time


def test_decode_allow_expired_reads_claims_of_expired_but_validly_signed_token():
    from app.core.security import decode_access_token_allow_expired

    token = create_access_token({"sub": "u1", "tenant_id": "t1"}, expires_minutes=-1)
    claims = decode_access_token_allow_expired(token)
    assert claims["tenant_id"] == "t1"


def test_decode_allow_expired_still_rejects_bad_signature():
    from app.core.security import decode_access_token_allow_expired

    token = create_access_token({"sub": "u1", "tenant_id": "t1"})
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(Exception):
        decode_access_token_allow_expired(tampered)

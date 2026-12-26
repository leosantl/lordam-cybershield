# backend/tests/unit/test_auth_schemas.py
from app.schemas.auth import RegisterRequest

def test_register_request_ignores_unexpected_tenant_id_field():
    req = RegisterRequest(email="a@a.com", password="Secret123!", tenant_name="Acme")
    assert not hasattr(req, "tenant_id")

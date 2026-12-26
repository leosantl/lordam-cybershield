import pytest
from fastapi import HTTPException
from app.core.rbac import require_permission

ROLE_PERMISSIONS = {
    "administrador": {"tenants.manage", "users.manage", "audit.read", "apikeys.manage", "health.read", "health.write"},
    "analista": {"audit.read", "health.read", "health.write"},
    "cliente": {"health.read"},
}

def test_require_permission_allows_role_with_grant(monkeypatch):
    import app.core.rbac as rbac_mod
    monkeypatch.setattr(rbac_mod, "ROLE_PERMISSIONS", ROLE_PERMISSIONS)
    dep = require_permission("users.manage")
    dep({"role": "administrador"})  # nao deve levantar

def test_require_permission_denies_role_without_grant(monkeypatch):
    import app.core.rbac as rbac_mod
    monkeypatch.setattr(rbac_mod, "ROLE_PERMISSIONS", ROLE_PERMISSIONS)
    dep = require_permission("users.manage")
    with pytest.raises(HTTPException) as exc:
        dep({"role": "cliente"})
    assert exc.value.status_code == 403

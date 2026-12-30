from fastapi import HTTPException

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "administrador": {"tenants.manage", "users.manage", "audit.read", "apikeys.manage", "health.read", "health.write", "alerts.manage"},
    "analista": {"audit.read", "health.read", "health.write", "alerts.manage"},
    "cliente": set(),
}

def require_permission(code: str):
    def _dependency(current_user: dict) -> dict:
        role = current_user.get("role")
        if code not in ROLE_PERMISSIONS.get(role, set()):
            raise HTTPException(status_code=403, detail="permissao negada")
        return current_user
    return _dependency

from fastapi import Depends, HTTPException

from app.core.deps import get_current_user

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "administrador": {"tenants.manage", "users.manage", "audit.read", "apikeys.manage", "health.read", "health.write", "alerts.manage"},
    "analista": {"audit.read", "health.read", "health.write", "alerts.manage"},
    "cliente": set(),
}

def require_permission(code: str):
    # `current_user` tem Depends(get_current_user) como default: usado como
    # `Depends(require_permission(code))` na assinatura de uma rota, o
    # FastAPI resolve a autenticacao e a checagem de papel sozinho, antes do
    # corpo do handler rodar -- a permissao fica visivel na assinatura e
    # deixa de depender de alguem lembrar de chamar `require_permission(...)
    # (user)` manualmente dentro do corpo (foi exatamente esse esquecimento,
    # duas vezes, que abriu os achados de auditoria em GET /v1/users e GET
    # /v1/audit-logs). Continua chamavel manualmente como
    # `require_permission(code)(user_dict)` -- o default so vale quando o
    # argumento nao e passado -- entao nenhum chamador existente quebra.
    def _dependency(current_user: dict = Depends(get_current_user)) -> dict:
        role = current_user.get("role")
        if code not in ROLE_PERMISSIONS.get(role, set()):
            raise HTTPException(status_code=403, detail="permissao negada")
        return current_user
    return _dependency

# backend/app/core/deps.py
from fastapi import Request, HTTPException

def get_current_user(request: Request) -> dict:
    tenant_id = getattr(request.state, "tenant_id", None)
    user_id = getattr(request.state, "user_id", None)
    role = getattr(request.state, "role", None)
    if not tenant_id or not user_id:
        raise HTTPException(status_code=401, detail="not authenticated")
    return {"tenant_id": tenant_id, "user_id": user_id, "role": role}

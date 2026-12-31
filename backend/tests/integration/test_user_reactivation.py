# backend/tests/integration/test_user_reactivation.py
#
# Reativacao de conta suspensa pela resposta automatizada (SOAR).
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.detection_rules import DETECTION_RULES
from app.core.security import create_access_token
from app.database import AsyncSessionLocal
from app.jobs.detection_job import evaluate_rule_for_tenant_per_subject
from app.main import app
from app.models.alert import Alert
from app.models.user import User

_RULE = next(r for r in DETECTION_RULES if r.rule_name == "auth.login_failed.burst_per_user")


async def _set_tenant(session, tenant_id):
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})


async def _fail_login_and_detect(client, email, tenant_id, times):
    for _ in range(times):
        client.post("/v1/auth/login", json={"email": email, "password": "errada-de-proposito"})
    async with AsyncSessionLocal() as session:
        await _set_tenant(session, tenant_id)
        await evaluate_rule_for_tenant_per_subject(session, tenant_id=tenant_id, rule=_RULE)
        await session.commit()


async def _is_active(tenant_id, user_id):
    async with AsyncSessionLocal() as session:
        await _set_tenant(session, tenant_id)
        return (await session.execute(select(User.is_active).where(User.id == user_id))).scalar_one()


def _admin_headers(registered_user, sub):
    token = create_access_token({
        "sub": sub, "tenant_id": registered_user["tenant_id"], "role": "administrador",
    })
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_reactivation_unlocks_account_and_old_events_do_not_resuspend(registered_user):
    client = TestClient(app)
    tid, uid, email = registered_user["tenant_id"], registered_user["id"], registered_user["email"]
    other = client.post("/v1/users", headers=_admin_headers(registered_user, uid), json={
        "email": f"outro-{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123!", "role": "administrador",
    }).json()["id"]
    await _fail_login_and_detect(client, email, tid, 5)
    assert await _is_active(tid, uid) is False

    own = client.post(f"/v1/users/{uid}/reactivate", headers=_admin_headers(registered_user, uid))
    assert own.status_code == 403
    assert await _is_active(tid, uid) is False

    resp = client.post(f"/v1/users/{uid}/reactivate", headers=_admin_headers(registered_user, other))
    assert resp.status_code == 200
    assert resp.json()["is_active"] is True

    # Os mesmos 5 eventos continuam na janela de 10 minutos.
    await _fail_login_and_detect(client, email, tid, 0)
    assert await _is_active(tid, uid) is True

    async with AsyncSessionLocal() as session:
        await _set_tenant(session, tid)
        statuses = (await session.execute(
            select(Alert.status).where(Alert.subject_id == uid)
        )).scalars().all()
    assert statuses == ["resolvido"]


def test_reactivating_unknown_user_returns_404(client_tenant_a):
    resp = client_tenant_a.post(f"/v1/users/{uuid.uuid4()}/reactivate")
    assert resp.status_code == 404


def test_cannot_reactivate_user_of_another_tenant(client_tenant_a, registered_user):
    resp = client_tenant_a.post(f"/v1/users/{registered_user['id']}/reactivate")
    assert resp.status_code == 404


def test_analista_cannot_reactivate(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.post(f"/v1/users/{uuid.uuid4()}/reactivate")
    assert resp.status_code == 403

# backend/tests/integration/test_soar_response.py
#
# SOAR (resposta automatizada a incidentes): cobre
# evaluate_rule_for_tenant_per_subject (app/jobs/detection_job.py) e as
# acoes reais que ela dispara (app/core/soar_actions.py) -- suspender o
# usuario cujo MFA falhou repetidas vezes, revogar a api key usada de
# forma invalida repetidas vezes. Mesmo estilo/helpers de
# test_detection_job.py (insercao direta via text(), RLS setado por
# set_config a cada passo).
import json
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select, text

from app.config import get_settings
from app.core.detection_rules import DETECTION_RULES
from app.core.security import hash_password
from app.database import AsyncSessionLocal
from app.jobs.detection_job import evaluate_rule_for_tenant_per_subject
from app.models.alert import Alert
from app.models.api_key import ApiKey
from app.models.tenant import Tenant
from app.models.user import User

_MFA_RULE = next(r for r in DETECTION_RULES if r.rule_name == "auth.mfa_failed.burst_per_user")
_API_KEY_RULE = next(r for r in DETECTION_RULES if r.rule_name == "auth.api_key_invalid.burst_per_key")
_LOGIN_FAILED_RULE = next(r for r in DETECTION_RULES if r.rule_name == "auth.login_failed.burst_per_user")


async def _set_tenant(session, tenant_id):
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})


async def _create_tenant(session, name):
    tid = uuid.uuid4()
    await _set_tenant(session, tid)
    session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
    await session.commit()
    return tid


async def _create_user(session, tenant_id, email):
    await _set_tenant(session, tenant_id)
    user = User(tenant_id=tenant_id, email=email, password_hash=hash_password("Secret123!"))
    session.add(user)
    await session.commit()
    return user.id


async def _create_api_key(session, tenant_id, name):
    await _set_tenant(session, tenant_id)
    key = ApiKey(tenant_id=tenant_id, name=name, key_hash=uuid.uuid4().hex)
    session.add(key)
    await session.commit()
    return key.id


async def _insert_events_with_detail(session, tenant_id, event_type, detail_key, subject_id, count):
    await _set_tenant(session, tenant_id)
    now = datetime.now(timezone.utc)
    for _ in range(count):
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, detail, created_at) "
            "VALUES (gen_random_uuid(), :t, :e, CAST(:detail AS jsonb), :created_at)"
        ), {
            "t": str(tenant_id), "e": event_type,
            "detail": json.dumps({detail_key: str(subject_id)}),
            "created_at": now,
        })
    await session.commit()


@pytest.mark.asyncio
async def test_mfa_failed_burst_suspends_the_specific_user():
    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "SoarMfa1")
        uid = await _create_user(session, tid, "vitima@soarmfa1.com")
        await _insert_events_with_detail(session, tid, "auth.mfa_failed", "user_id", uid, 5)

        await _set_tenant(session, tid)
        alerts = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_MFA_RULE)
        await session.commit()

        assert len(alerts) == 1
        assert alerts[0].subject_id == str(uid)
        assert alerts[0].rule_name == "auth.mfa_failed.burst_per_user"

        await _set_tenant(session, tid)
        user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
        assert user_row.is_active is False

        event_row = (await session.execute(text(
            "SELECT detail FROM security_events WHERE tenant_id = :t AND event_type = 'soar.user_suspended'"
        ), {"t": str(tid)})).first()
        assert event_row is not None
        assert event_row.detail["user_id"] == str(uid)


@pytest.mark.asyncio
async def test_mfa_failed_burst_does_not_affect_users_below_threshold():
    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "SoarMfa2")
        uid_over = await _create_user(session, tid, "estourou@soarmfa2.com")
        uid_under = await _create_user(session, tid, "normal@soarmfa2.com")
        await _insert_events_with_detail(session, tid, "auth.mfa_failed", "user_id", uid_over, 5)
        await _insert_events_with_detail(session, tid, "auth.mfa_failed", "user_id", uid_under, 2)

        await _set_tenant(session, tid)
        alerts = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_MFA_RULE)
        await session.commit()

        assert len(alerts) == 1
        assert alerts[0].subject_id == str(uid_over)

        await _set_tenant(session, tid)
        rows = {
            r.id: r.is_active
            for r in (await session.execute(select(User).where(User.tenant_id == tid))).scalars().all()
        }
        assert rows[uid_over] is False
        assert rows[uid_under] is True


@pytest.mark.asyncio
async def test_api_key_invalid_burst_revokes_the_specific_key():
    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "SoarKey1")
        kid = await _create_api_key(session, tid, "chave-comprometida")
        await _insert_events_with_detail(session, tid, "auth.api_key_invalid", "api_key_id", kid, 5)

        await _set_tenant(session, tid)
        alerts = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_API_KEY_RULE)
        await session.commit()

        assert len(alerts) == 1
        assert alerts[0].subject_id == str(kid)

        await _set_tenant(session, tid)
        key_row = (await session.execute(select(ApiKey).where(ApiKey.id == kid))).scalar_one()
        assert key_row.is_active is False

        event_row = (await session.execute(text(
            "SELECT detail FROM security_events WHERE tenant_id = :t AND event_type = 'soar.api_key_revoked'"
        ), {"t": str(tid)})).first()
        assert event_row is not None
        assert event_row.detail["api_key_id"] == str(kid)


@pytest.mark.asyncio
async def test_login_failed_burst_suspends_the_specific_user():
    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "SoarLogin1")
        uid = await _create_user(session, tid, "vitima@soarlogin1.com")
        await _insert_events_with_detail(session, tid, "auth.login_failed", "user_id", uid, 5)

        await _set_tenant(session, tid)
        alerts = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_LOGIN_FAILED_RULE)
        await session.commit()

        assert len(alerts) == 1
        assert alerts[0].subject_id == str(uid)
        assert alerts[0].rule_name == "auth.login_failed.burst_per_user"

        await _set_tenant(session, tid)
        user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
        assert user_row.is_active is False

        event_row = (await session.execute(text(
            "SELECT detail FROM security_events WHERE tenant_id = :t AND event_type = 'soar.user_suspended' "
            "AND detail->>'trigger_rule' = 'auth.login_failed.burst_per_user'"
        ), {"t": str(tid)})).first()
        assert event_row is not None
        assert event_row.detail["user_id"] == str(uid)


@pytest.mark.asyncio
async def test_action_is_not_re_invoked_while_alert_stays_open():
    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "SoarMfa3")
        uid = await _create_user(session, tid, "repetido@soarmfa3.com")
        await _insert_events_with_detail(session, tid, "auth.mfa_failed", "user_id", uid, 5)

        await _set_tenant(session, tid)
        first = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_MFA_RULE)
        await session.commit()
        assert len(first) == 1

        # Mesmo um analista reativando o usuario manualmente nao deveria
        # ser imediatamente revertido por uma nova rodada do job enquanto o
        # alerta que causou a suspensao original seguir aberto (nenhuma
        # acao nova e disparada sem um alerta novo).
        await _set_tenant(session, tid)
        user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
        user_row.is_active = True
        await session.commit()

        await _insert_events_with_detail(session, tid, "auth.mfa_failed", "user_id", uid, 2)  # total agora 7
        await _set_tenant(session, tid)
        second = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_MFA_RULE)
        await session.commit()

        assert len(second) == 1
        assert second[0].id == first[0].id
        assert second[0].event_count == 7

        await _set_tenant(session, tid)
        user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
        assert user_row.is_active is True  # acao nao foi re-disparada

        count = (await session.execute(text(
            "SELECT count(*) FROM security_events WHERE tenant_id = :t AND event_type = 'soar.user_suspended'"
        ), {"t": str(tid)})).scalar()
        assert count == 1  # nao duplicou o evento


@pytest.mark.asyncio
async def test_events_without_subject_detail_are_ignored():
    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "SoarMfa4")
        now = datetime.now(timezone.utc)
        await _set_tenant(session, tid)
        for _ in range(5):
            await session.execute(text(
                "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
                "VALUES (gen_random_uuid(), :t, :e, :created_at)"
            ), {"t": str(tid), "e": "auth.mfa_failed", "created_at": now})
        await session.commit()

        await _set_tenant(session, tid)
        alerts = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_MFA_RULE)
        await session.commit()

        assert alerts == []

        await _set_tenant(session, tid)
        rows = (await session.execute(select(Alert).where(Alert.tenant_id == tid))).scalars().all()
        assert rows == []


@pytest.mark.asyncio
async def test_mfa_failed_burst_posts_to_slack_webhook_when_configured(monkeypatch):
    # app/services/slack_notifier.py -- a chamada ao webhook esta dentro
    # da mesma acao SOAR (app/core/soar_actions.py), entao este teste cobre
    # o fluxo ponta a ponta: evento -> alerta por entidade -> suspensao ->
    # POST real para um servidor HTTP local (nao um mock da lib httpx).
    requests: list[dict] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            requests.append(json.loads(self.rfile.read(length)))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address

    monkeypatch.setenv("SLACK_WEBHOOK_URL", f"http://{host}:{port}/webhook")
    get_settings.cache_clear()
    try:
        async with AsyncSessionLocal() as session:
            tid = await _create_tenant(session, "SoarSlack1")
            uid = await _create_user(session, tid, "vitima@soarslack1.com")
            await _insert_events_with_detail(session, tid, "auth.mfa_failed", "user_id", uid, 5)

            await _set_tenant(session, tid)
            alerts = await evaluate_rule_for_tenant_per_subject(session, tenant_id=str(tid), rule=_MFA_RULE)
            await session.commit()
            assert len(alerts) == 1
    finally:
        server.shutdown()
        server.server_close()
        get_settings.cache_clear()

    assert len(requests) == 1
    assert str(uid) in requests[0]["text"]
    assert "suspenso" in requests[0]["text"]

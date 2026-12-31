# backend/app/core/soar_actions.py
#
# SOAR (resposta automatizada a incidentes): acoes de verdade, executadas
# pelo proprio sistema (nao um analista humano) quando uma regra de
# deteccao por entidade (ver app/core/detection_rules.py, campo
# subject_path) cria um Alert novo para essa entidade.
#
# Sem ator humano, essa acao NAO vai para audit_logs: a coluna
# actor_user_id la e NOT NULL (0010_audit_logs.py), e inventar um
# "usuario sistema" para preenche-la seria fabricar um dado que nao existe
# -- exatamente o tipo de invencao que a auditoria que motivou este
# trabalho probe. Em vez disso, cada acao grava um security_event (que
# nao exige ator), visivel no mesmo SIEM/OpenSearch que ja indexa todo o
# resto da telemetria de seguranca.
#
# Cada acao e idempotente: se o alvo ja estiver suspenso/revogado (por
# esta mesma acao, ou por um analista manualmente), ela nao faz nada e
# nao grava um segundo evento -- evita tanto trabalho redundante quanto
# ruido duplicado no log a cada vez que o job de deteccao roda enquanto o
# alerta seguir aberto. Pela mesma razao, o webhook do Slack (ver
# app/services/slack_notifier.py) tambem so dispara uma vez por alerta:
# e chamado dentro do mesmo "if ja tratado, retorna" que protege a acao em
# si.
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security_events import write_security_event
from app.models.api_key import ApiKey
from app.models.user import User
from app.services.slack_notifier import send_slack_alert


async def suspend_user_on_mfa_burst(session: AsyncSession, *, tenant_id: str, subject_id: str) -> None:
    user = (await session.execute(
        select(User).where(User.id == subject_id, User.tenant_id == tenant_id)
    )).scalar_one_or_none()
    if user is None or not user.is_active:
        return
    user.is_active = False
    await session.flush()
    await write_security_event(
        session, tenant_id=tenant_id, event_type="soar.user_suspended",
        detail={"user_id": subject_id, "trigger_rule": "auth.mfa_failed.burst_per_user"},
    )
    await send_slack_alert(
        f"🚨 SOAR: usuário `{subject_id}` suspenso automaticamente no tenant `{tenant_id}` "
        f"(5 falhas de MFA em 10 minutos)."
    )


async def suspend_user_on_login_failed_burst(session: AsyncSession, *, tenant_id: str, subject_id: str) -> None:
    user = (await session.execute(
        select(User).where(User.id == subject_id, User.tenant_id == tenant_id)
    )).scalar_one_or_none()
    if user is None or not user.is_active:
        return
    user.is_active = False
    await session.flush()
    await write_security_event(
        session, tenant_id=tenant_id, event_type="soar.user_suspended",
        detail={"user_id": subject_id, "trigger_rule": "auth.login_failed.burst_per_user"},
    )
    await send_slack_alert(
        f"🚨 SOAR: usuário `{subject_id}` suspenso automaticamente no tenant `{tenant_id}` "
        f"(5 tentativas de login com senha incorreta em 10 minutos)."
    )


async def revoke_api_key_on_invalid_burst(session: AsyncSession, *, tenant_id: str, subject_id: str) -> None:
    key = (await session.execute(
        select(ApiKey).where(ApiKey.id == subject_id, ApiKey.tenant_id == tenant_id)
    )).scalar_one_or_none()
    if key is None or not key.is_active:
        return
    key.is_active = False
    await session.flush()
    await write_security_event(
        session, tenant_id=tenant_id, event_type="soar.api_key_revoked",
        detail={"api_key_id": subject_id, "trigger_rule": "auth.api_key_invalid.burst_per_key"},
    )
    await send_slack_alert(
        f"🚨 SOAR: API key `{subject_id}` revogada automaticamente no tenant `{tenant_id}` "
        f"(5 usos inválidos em 10 minutos)."
    )

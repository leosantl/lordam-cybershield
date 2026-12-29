# backend/app/services/api_key_service.py
#
# Issue #4: geracao, autenticacao e revogacao de ApiKey.
#
# A chave crua (raw) nunca e persistida -- apenas seu hash SHA-256 (ver
# tests/integration/test_api_key_model.py::_fake_key_hash, que ja fixa esse
# esquema). SHA-256 (e nao bcrypt) e o esquema correto aqui porque a chave
# crua e um token aleatorio longo (secrets.token_urlsafe(32), ~43 chars de
# entropia), nao uma senha humana -- sem risco de rainbow table. Isso tambem
# permite lookup O(1) por `key_hash` (coluna unique/indexada), o que bcrypt
# jamais permitiria (cada hash tem seu proprio salt).
import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security_events import record_security_event_best_effort
from app.database import AsyncSessionApiKeyLookup
from app.models.api_key import ApiKey

_KEY_PREFIX = "lordam_"


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


async def generate_api_key(
    db: AsyncSession, tenant_id: uuid.UUID, name: str, expires_at: datetime | None = None
) -> tuple[ApiKey, str]:
    # Prefixo "lordam_" so para reconhecimento humano/scanners de chave
    # vazada -- nao faz parte do segredo em si (a entropia vem inteira de
    # secrets.token_urlsafe(32)).
    raw_key = f"{_KEY_PREFIX}{secrets.token_urlsafe(32)}"
    row = ApiKey(tenant_id=tenant_id, name=name, key_hash=_hash_key(raw_key), expires_at=expires_at)
    db.add(row)
    await db.flush()
    # A chave crua so existe neste retorno -- nunca e logada nem persistida.
    return row, raw_key


async def authenticate_api_key(db: AsyncSession, raw_key: str) -> ApiKey | None:
    # Nota: `db` (a sessao normal da requisicao, escopada por RLS ao tenant
    # ja conhecido) nao e usada para esta consulta -- aqui o tenant AINDA
    # NAO e conhecido (e exatamente o que esta busca precisa descobrir), e
    # `api_keys` tem FORCE ROW LEVEL SECURITY. Por isso a consulta em si usa
    # `AsyncSessionApiKeyLookup`, ligada a role dedicada e minima
    # `lordam_api_key_lookup` (BYPASSRLS, ver app/database.py e
    # alembic/versions/0014_api_key_lookup_role.py) -- mesmo padrao ja usado
    # pelo lookup de usuario por e-mail na etapa 1 do login (Task 30/0012).
    # O parametro `db` e mantido na assinatura por consistencia com o resto
    # do servico (generate_api_key/revoke_api_key), que operam sobre a
    # sessao normal, ja tenant-scoped.
    # Seleciona SOMENTE as colunas concedidas a lordam_api_key_lookup (ver
    # migracao 0014) -- `select(ApiKey)` (o ORM entity inteiro) incluiria
    # created_at/updated_at, nas quais essa role nao tem GRANT SELECT
    # (principio de menor privilegio), e falharia com "permission denied".
    key_hash = _hash_key(raw_key)
    async with AsyncSessionApiKeyLookup() as lookup_session:
        found = (
            await lookup_session.execute(
                select(ApiKey.id, ApiKey.tenant_id, ApiKey.name, ApiKey.is_active, ApiKey.expires_at)
                .where(ApiKey.key_hash == key_hash)
            )
        ).one_or_none()

    if found is None:
        # Hash nao encontrado -- nenhum tenant conhecido, nada e gravado
        # (ver "Premissas" do plano).
        return None

    is_expired = found.expires_at is not None and found.expires_at <= datetime.now(timezone.utc)
    if not found.is_active or is_expired:
        await record_security_event_best_effort(
            tenant_id=str(found.tenant_id), event_type="auth.api_key_invalid",
            detail={"api_key_id": str(found.id), "reason": "expired" if is_expired else "revoked_or_inactive"},
        )
        return None
    # Instancia "transiente" (nunca adicionada a nenhuma Session, nunca
    # persistida) -- so carrega os campos que a chamadora
    # (app/api/v1/health.py::heartbeat) de fato usa (tenant_id).
    return ApiKey(id=found.id, tenant_id=found.tenant_id, name=found.name,
                  is_active=found.is_active, expires_at=found.expires_at)


async def revoke_api_key(db: AsyncSession, tenant_id: uuid.UUID, key_id: uuid.UUID) -> bool:
    # Escopado por id E tenant_id na mesma clausula WHERE: um tenant nunca
    # consegue revogar a chave de outro tenant, mesmo acertando o UUID por
    # adivinhacao (RLS ja garantiria isso tambem, mas o filtro explicito
    # evita depender apenas dela).
    result = await db.execute(
        update(ApiKey)
        .where(ApiKey.id == key_id, ApiKey.tenant_id == tenant_id)
        .values(is_active=False)
    )
    return result.rowcount > 0

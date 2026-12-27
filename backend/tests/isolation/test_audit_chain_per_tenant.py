# backend/tests/isolation/test_audit_chain_per_tenant.py
#
# Task 62 (Milestone M9, linhas 3114-3150 do plano): isolamento multi-tenant
# via auditoria -- a cadeia de hash (hash chain) de um tenant nao se mistura
# com a de outro.
#
# Diferenca em relacao ao codigo literal do plano (linhas 3128 e 3136), pelo
# mesmo motivo ja documentado nas Tasks 22/23/24/27/29/30/33/37/45/51/52/60:
# "SET LOCAL app.current_tenant_id = :t" com bind parameter nao e sintaxe
# valida no Postgres (SET/SET LOCAL nao aceita bind parameters). Usamos
# `SELECT set_config('app.current_tenant_id', :t, true)`, que e equivalente
# (dura so a transacao atual, igual SET LOCAL) mas aceita bind parameters.
#
# O INSERT bruto abaixo nao define `prev_hash`/`hash`: essas colunas sao
# calculadas automaticamente pelo trigger `trg_audit_logs_hash_chain`
# (funcao `audit_logs_hash_chain`, migracao 0010_audit_logs.py) em todo
# INSERT em audit_logs. O trigger busca o ultimo `hash` filtrando por
# `tenant_id = NEW.tenant_id` (ver migracao, linha "WHERE tenant_id =
# NEW.tenant_id ORDER BY created_at DESC, id DESC LIMIT 1"), entao cada
# tenant ja tem sua cadeia calculada de forma independente pelo proprio
# banco -- nenhum codigo da aplicacao define hash/prev_hash manualmente,
# o que e consistente com o invariante estabelecido no projeto (hash chain
# e responsabilidade exclusiva do trigger, nunca da camada de aplicacao).
import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_each_tenant_has_independent_hash_chain(tenant_a, tenant_b, tenant_a_user, tenant_b_user):
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": str(tenant_a.id)},
        )
        await session.execute(
            text(
                "INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, created_at) "
                "VALUES (gen_random_uuid(), :t, :u, 'x', now())"
            ),
            {"t": str(tenant_a.id), "u": str(tenant_a_user.id)},
        )
        await session.commit()

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": str(tenant_b.id)},
        )
        row = (
            await session.execute(
                text("SELECT prev_hash FROM audit_logs WHERE tenant_id = :t ORDER BY created_at DESC LIMIT 1"),
                {"t": str(tenant_b.id)},
            )
        ).first()
        # Tenant B nao tem registros ainda: nao deve enxergar nem ser influenciado pela cadeia do tenant A.
        assert row is None


# Alem do escopo literal do plano (Task 62): o teste acima so prova que o
# tenant B, sem nenhum registro, nao enxerga a cadeia do tenant A. Isso nao
# verifica o caso mais importante -- quando AMBOS os tenants ja tem varios
# registros intercalados, a cadeia de cada um deve referenciar apenas o seu
# proprio `hash` anterior, nunca o do outro tenant. Seguindo o padrao ja
# estabelecido no projeto de adicionar testes baratos e claramente rotulados
# quando ha uma lacuna real (Tasks 32/45/57), este teste cobre esse caso.
@pytest.mark.asyncio
async def test_interleaved_inserts_never_cross_reference_other_tenant_hash(
    tenant_a, tenant_b, tenant_a_user, tenant_b_user
):
    async def insert_audit_row(tenant_id, user_id):
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :t, true)"),
                {"t": str(tenant_id)},
            )
            await session.execute(
                text(
                    "INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, created_at) "
                    "VALUES (gen_random_uuid(), :t, :u, 'x', now())"
                ),
                {"t": str(tenant_id), "u": str(user_id)},
            )
            await session.commit()

    async def fetch_chain(tenant_id):
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :t, true)"),
                {"t": str(tenant_id)},
            )
            result = await session.execute(
                text(
                    "SELECT prev_hash, hash FROM audit_logs WHERE tenant_id = :t "
                    "ORDER BY created_at ASC, id ASC"
                ),
                {"t": str(tenant_id)},
            )
            return result.all()

    # Insercoes intercaladas: A, B, A, B, A -- a ordem fisica de insercao e
    # a mesma para os dois tenants, propositalmente, para garantir que o
    # trigger nao misture as cadeias por proximidade temporal.
    await insert_audit_row(tenant_a.id, tenant_a_user.id)
    await insert_audit_row(tenant_b.id, tenant_b_user.id)
    await insert_audit_row(tenant_a.id, tenant_a_user.id)
    await insert_audit_row(tenant_b.id, tenant_b_user.id)
    await insert_audit_row(tenant_a.id, tenant_a_user.id)

    chain_a = await fetch_chain(tenant_a.id)
    chain_b = await fetch_chain(tenant_b.id)

    assert len(chain_a) == 3
    assert len(chain_b) == 2

    zero_hash = "0" * 64

    # A primeira linha de cada tenant nao tem predecessor: prev_hash deve
    # ser o hash "zero", nunca o hash de uma linha do outro tenant.
    assert chain_a[0].prev_hash == zero_hash
    assert chain_b[0].prev_hash == zero_hash

    # Cada linha subsequente referencia o `hash` da linha anterior DO MESMO
    # tenant -- nunca o hash (nem o hash zero) de uma linha do outro tenant.
    for i in range(1, len(chain_a)):
        assert chain_a[i].prev_hash == chain_a[i - 1].hash
    for i in range(1, len(chain_b)):
        assert chain_b[i].prev_hash == chain_b[i - 1].hash

    # Nenhum hash de uma cadeia aparece como prev_hash na cadeia do outro
    # tenant (a verificacao final e mais direta de "as cadeias nao se
    # misturam").
    hashes_a = {row.hash for row in chain_a}
    hashes_b = {row.hash for row in chain_b}
    prev_hashes_a = {row.prev_hash for row in chain_a}
    prev_hashes_b = {row.prev_hash for row in chain_b}

    assert not (prev_hashes_a & hashes_b)
    assert not (prev_hashes_b & hashes_a)

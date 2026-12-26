# backend/tests/integration/test_get_db_sets_tenant_session_var.py
#
# Teste literal do plano (Task 27), com uma diferenca ja documentada nas
# Tasks 22/23/24 e em tests/conftest.py: a implementacao de get_db usa
# `SELECT set_config('app.current_tenant_id', :tid, true)` em vez de
# `SET LOCAL app.current_tenant_id = :tid` (SET/SET LOCAL nao aceita bind
# parameters no Postgres). O teste em si so faz uma leitura
# (`SELECT current_setting(...)`), que e sintaxe valida tanto antes quanto
# depois dessa correcao -- por isso o teste permanece identico ao do plano.
import pytest
from sqlalchemy import text

from app.database import get_db


@pytest.mark.asyncio
async def test_get_db_sets_session_variable():
    class FakeState:
        tenant_id = "11111111-1111-1111-1111-111111111111"

    class FakeRequest:
        state = FakeState()

    gen = get_db(FakeRequest())
    session = await gen.__anext__()
    result = await session.execute(text("SELECT current_setting('app.current_tenant_id', true)"))
    assert result.scalar() == "11111111-1111-1111-1111-111111111111"

    # Fecha o generator normalmente (equivalente ao fim do request: commit).
    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()


@pytest.mark.asyncio
async def test_get_db_works_without_tenant_id_on_request_state():
    # Endpoints pre-auth (ex.: login, register) nao tem tenant_id em
    # request.state. get_db deve funcionar normalmente, sem setar a
    # variavel de sessao e sem levantar excecao.
    class FakeState:
        pass

    class FakeRequest:
        state = FakeState()

    gen = get_db(FakeRequest())
    session = await gen.__anext__()
    result = await session.execute(text("SELECT current_setting('app.current_tenant_id', true)"))
    # current_setting(name, missing_ok=true) retorna NULL (nao "") quando a
    # variavel de sessao nunca foi definida.
    assert result.scalar() is None

    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()

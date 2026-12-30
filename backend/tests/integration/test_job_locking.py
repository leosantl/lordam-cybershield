import pytest

from app.database import AsyncSessionLocal
from app.jobs.locking import release_job_lock, try_acquire_job_lock

# Achado da auditoria: os 3 jobs agendados (retencao, deteccao, despacho de
# notificacao) rodam in-process via APScheduler, sem nenhum lock
# distribuido -- com mais de uma replica da API, cada uma rodaria o mesmo
# ciclo em duplicata. pg_try_advisory_lock e sessao-scoped; como
# AsyncSessionLocal usa NullPool (app/database.py), cada sessao abre uma
# conexao fisica de verdade, entao nao ha risco do lock "vazar" para uma
# conexao reaproveitada por outro job.

_TEST_KEY = 9_999_999


@pytest.mark.asyncio
async def test_second_concurrent_acquire_on_same_key_fails():
    async with AsyncSessionLocal() as session_a, AsyncSessionLocal() as session_b:
        got_a = await try_acquire_job_lock(session_a, _TEST_KEY)
        got_b = await try_acquire_job_lock(session_b, _TEST_KEY)

        assert got_a is True
        assert got_b is False

        await release_job_lock(session_a, _TEST_KEY)


@pytest.mark.asyncio
async def test_lock_is_acquirable_again_after_release():
    async with AsyncSessionLocal() as session_a:
        assert await try_acquire_job_lock(session_a, _TEST_KEY) is True
        await release_job_lock(session_a, _TEST_KEY)

    async with AsyncSessionLocal() as session_b:
        assert await try_acquire_job_lock(session_b, _TEST_KEY) is True
        await release_job_lock(session_b, _TEST_KEY)


@pytest.mark.asyncio
async def test_lock_is_released_automatically_when_connection_closes():
    # Nao ha unlock explicito aqui -- o fechamento da sessao (NullPool: uma
    # conexao fisica de verdade) deve ser suficiente para o Postgres liberar
    # o lock sozinho, sem exigir try/finally em quem esquece de chamar
    # release_job_lock (defesa em profundidade; o uso normal via scheduler
    # ainda usa try/finally).
    async with AsyncSessionLocal() as session_a:
        assert await try_acquire_job_lock(session_a, _TEST_KEY) is True

    async with AsyncSessionLocal() as session_b:
        assert await try_acquire_job_lock(session_b, _TEST_KEY) is True
        await release_job_lock(session_b, _TEST_KEY)


@pytest.mark.asyncio
async def test_different_keys_do_not_contend():
    async with AsyncSessionLocal() as session_a, AsyncSessionLocal() as session_b:
        assert await try_acquire_job_lock(session_a, _TEST_KEY) is True
        assert await try_acquire_job_lock(session_b, _TEST_KEY + 1) is True

        await release_job_lock(session_a, _TEST_KEY)
        await release_job_lock(session_b, _TEST_KEY + 1)

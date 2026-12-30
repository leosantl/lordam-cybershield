# Fix pos-auditoria de arquitetura: os 3 jobs agendados (retencao,
# deteccao, despacho de notificacao) rodam in-process via APScheduler, sem
# nenhum lock distribuido -- com mais de uma replica da API, cada uma
# rodaria o mesmo ciclo em duplicata. pg_try_advisory_lock(bigint) e
# sessao-scoped (a mesma conexao fisica que faz o lock libera ao fechar, ou
# precisa fazer o unlock explicito). Como AsyncSessionLocal usa NullPool
# (app/database.py), cada `async with AsyncSessionLocal()` abre e fecha uma
# conexao fisica de verdade -- nao ha risco do lock "vazar" para uma
# conexao reaproveitada por outro job.
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Chaves arbitrarias, uma por job agendado -- qualquer valor serve desde
# que sejam distintas entre si (pg_try_advisory_lock usa o int64 como
# namespace global por conexao do Postgres, nao por tabela/schema).
JOB_LOCK_RETENTION = 7_301_001
JOB_LOCK_DETECTION = 7_301_002
JOB_LOCK_NOTIFICATION_DISPATCH = 7_301_003


async def try_acquire_job_lock(session: AsyncSession, key: int) -> bool:
    return bool((await session.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})).scalar())


async def release_job_lock(session: AsyncSession, key: int) -> None:
    await session.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})

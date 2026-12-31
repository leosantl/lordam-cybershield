# backend/app/scripts/manage.py
#
# Operacoes que so quem administra o servidor pode fazer (nao ha rota HTTP):
#   python -m app.scripts.manage create-tenant --name "Empresa" --email a@b.com
#   python -m app.scripts.manage reactivate-user --email a@b.com
#   python -m app.scripts.manage reset-mfa --email a@b.com
#   python -m app.scripts.manage reset-password --email a@b.com
# create-tenant e reset-password pedem a senha no terminal (ou le uma linha com --password-stdin),
# para ela nunca ficar no historico do shell.
import argparse
import asyncio
import getpass
import sys

from sqlalchemy import text

from app.core.security import hash_password
from app.core.security_events import write_security_event
from app.database import AsyncSessionLocal, engine_login_lookup
from app.schemas.auth import RegisterRequest
from app.services.tenant_service import create_tenant_with_admin
from app.services.user_service import reactivate_user
from app.services.vault_client import get_vault_client


async def _accounts(email: str) -> list:
    async with engine_login_lookup.connect() as conn:
        rows = (await conn.execute(
            text("SELECT id, tenant_id FROM users WHERE email = :email"), {"email": email}
        )).all()
    if not rows:
        raise SystemExit(f"nenhuma conta com o e-mail {email}")
    return rows


async def create_tenant(*, name: str, email: str, password: str) -> None:
    data = RegisterRequest(tenant_name=name, email=email, password=password)
    async with AsyncSessionLocal() as session:
        user = await create_tenant_with_admin(
            session, tenant_name=data.tenant_name, email=data.email, password=data.password
        )
        await session.commit()
    print(f"empresa criada: tenant={user.tenant_id} administrador={user.email}")


async def reactivate(*, email: str) -> None:
    for row in await _accounts(email):
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(row.tenant_id)}
            )
            await reactivate_user(session, tenant_id=str(row.tenant_id), user_id=row.id, resolved_by=None)
            await write_security_event(
                session, tenant_id=str(row.tenant_id), event_type="operator.user_reactivated",
                detail={"user_id": str(row.id)},
            )
            await session.commit()
        print(f"conta reativada: tenant={row.tenant_id} usuario={row.id}")


async def reset_mfa(*, email: str) -> None:
    for row in await _accounts(email):
        vault = get_vault_client()
        vault.delete_secret(str(row.tenant_id), f"mfa:{row.id}")
        vault.delete_secret(str(row.tenant_id), f"mfa_pending:{row.id}")
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(row.tenant_id)}
            )
            await write_security_event(
                session, tenant_id=str(row.tenant_id), event_type="operator.mfa_reset",
                detail={"user_id": str(row.id)},
            )
            await session.commit()
        print(f"MFA apagado: no proximo login a conta cadastra um novo. usuario={row.id}")


async def reset_password(*, email: str, password: str) -> None:
    if len(password) < 8:
        raise SystemExit("a senha precisa ter pelo menos 8 caracteres")
    for row in await _accounts(email):
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(row.tenant_id)}
            )
            await session.execute(
                text("UPDATE users SET password_hash = :h, updated_at = now() WHERE id = :id"),
                {"h": hash_password(password), "id": row.id},
            )
            await write_security_event(
                session, tenant_id=str(row.tenant_id), event_type="operator.password_reset",
                detail={"user_id": str(row.id)},
            )
            await session.commit()
        print(f"senha redefinida: tenant={row.tenant_id} usuario={row.id}")


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    password = getpass.getpass("Senha (minimo 8 caracteres): ")
    if getpass.getpass("Repita a senha: ") != password:
        raise SystemExit("as senhas nao conferem")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(prog="manage")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-tenant")
    create.add_argument("--name", required=True)
    create.add_argument("--email", required=True)
    create.add_argument("--password-stdin", action="store_true")
    password_reset = sub.add_parser("reset-password")
    password_reset.add_argument("--email", required=True)
    password_reset.add_argument("--password-stdin", action="store_true")
    for command in ("reactivate-user", "reset-mfa"):
        sub.add_parser(command).add_argument("--email", required=True)
    args = parser.parse_args()

    if args.command == "create-tenant":
        asyncio.run(create_tenant(name=args.name, email=args.email, password=_read_password(args.password_stdin)))
    elif args.command == "reset-password":
        asyncio.run(reset_password(email=args.email, password=_read_password(args.password_stdin)))
    elif args.command == "reactivate-user":
        asyncio.run(reactivate(email=args.email))
    else:
        asyncio.run(reset_mfa(email=args.email))


if __name__ == "__main__":
    main()

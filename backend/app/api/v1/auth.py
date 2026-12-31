# backend/app/api/v1/auth.py
#
# Implementacao do Task 29, com dois ajustes ja aplicados nas Tasks
# 22/23/24/27 (ver comentarios em app/database.py e tests/conftest.py):
#
# 1. "SET LOCAL app.current_tenant_id = :t" nao aceita bind parameters no
#    Postgres. Usamos `SELECT set_config('app.current_tenant_id', :t, true)`,
#    equivalente a SET LOCAL (dura so a transacao atual) mas aceitando
#    bind parameters.
#
# 2. O codigo literal do plano (linhas 1625-1639) insere o Tenant (flush)
#    ANTES de chamar set_config. Mas a Task 23 habilitou FORCE ROW LEVEL
#    SECURITY em `tenants` com uma policy `WITH CHECK (id = current_setting
#    ('app.current_tenant_id', true)::uuid)`. Se o INSERT do Tenant
#    acontece antes de app.current_tenant_id estar setado, o WITH CHECK
#    rejeita a linha (current_setting vazio != tenant.id). Por isso
#    geramos o uuid do tenant no cliente (uuid.uuid4(), que e o mesmo
#    default que UUIDPKMixin usaria) e chamamos set_config com esse uuid
#    ANTES de construir/inserir o Tenant. A partir dai app.current_tenant_id
#    ja esta setado para o resto da transacao (set_config com is_local=true
#    dura ate o commit/rollback), entao os inserts seguintes de User e
#    UserRole (cujo tenant_id = tenant.id) tambem satisfazem a mesma policy
#    nas tabelas users/user_roles sem precisar de nenhum ajuste adicional.
import uuid

import pyotp
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select, text

from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.core.security_events import record_security_event_best_effort
from app.database import AsyncSessionLocal, engine_login_lookup
from app.models.rbac import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.schemas.auth import LoginRequest, LoginStep1Response, MfaVerifyRequest, RegisterRequest, TokenResponse
from app.services.vault_client import get_vault_client

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/register", status_code=201)
async def register(payload: RegisterRequest):
    async with AsyncSessionLocal() as session:
        tenant_id = uuid.uuid4()
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": str(tenant_id)},
        )

        tenant = Tenant(
            id=tenant_id,
            name=payload.tenant_name,
            slug=f"{payload.tenant_name.lower()}-{uuid.uuid4().hex[:8]}",
        )
        session.add(tenant)
        await session.flush()

        admin_role = (await session.execute(select(Role).where(Role.name == "administrador"))).scalar_one()
        user = User(tenant_id=tenant.id, email=payload.email, password_hash=hash_password(payload.password))
        session.add(user)
        await session.flush()
        session.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=admin_role.id))
        await session.commit()
        return {"id": str(user.id), "email": user.email, "tenant_id": str(tenant.id)}


@router.post("/login", response_model=LoginStep1Response)
async def login(payload: LoginRequest, request: Request):
    # EXCECAO CONTROLADA DE SEGURANCA (Task 30, prevista na propria linha 1703
    # do plano): nesta etapa do login o tenant_id ainda nao e conhecido -- e
    # exatamente o que esta busca por e-mail precisa descobrir. Uma sessao
    # normal (AsyncSessionLocal / role lordam_app) roda sob FORCE ROW LEVEL
    # SECURITY (Task 23), cuja policy em `users` exige que
    # app.current_tenant_id ja esteja setado para qualquer linha ser visivel;
    # como ele ainda nao esta, essa sessao enxergaria zero linhas para
    # QUALQUER e-mail, tornando login impossivel.
    #
    # Por isso, e SOMENTE para esta consulta pontual, usamos uma conexao
    # direta via `engine_login_lookup` (role lordam_login_lookup -- ver
    # app/database.py e alembic/versions/0012_login_lookup_role.py), que
    # tem BYPASSRLS mas NAO e superusuario: ela so tem GRANT SELECT nas 3
    # colunas abaixo de `users`, nada mais. (Uma primeira versao deste fix
    # usava `lordam_owner`, o superusuario real do Postgres usado para
    # rodar as migracoes -- corrigido apos revisao de seguranca por violar
    # o principio de menor privilegio.) A partir daqui, tudo o que segue (o
    # JWT de desafio MFA abaixo, e o access token final emitido na Task 33)
    # volta a ser escopado ao tenant_id encontrado nesta linha. Nenhuma
    # outra rota/consulta de negocio usa esta role -- e um unico SELECT,
    # com o e-mail passado como bind parameter (sem risco de injecao).
    async with engine_login_lookup.connect() as lookup_conn:
        user = (
            await lookup_conn.execute(
                text("SELECT id, tenant_id, password_hash, is_active FROM users WHERE email = :email"),
                {"email": payload.email},
            )
        ).first()

    # Resposta 401 generica e identica tanto para e-mail inexistente quanto
    # para senha errada, para nao revelar quais e-mails estao cadastrados em
    # algum tenant (ver Observacao da Task 30 / cobertura na Task 67).
    if not user:
        raise HTTPException(status_code=401, detail="credenciais invalidas")

    # Achado de auditoria: ate aqui, uma conta suspensa por uma acao SOAR
    # (app/core/soar_actions.py -- burst de MFA/login falhos) conseguia
    # completar a etapa 1 do login normalmente, pois is_active nunca era
    # checado em lugar nenhum do fluxo de autenticacao -- a suspensao era
    # puramente cosmetica. Mesma resposta 401 generica da linha acima (nao
    # "conta suspensa"): ainda nao sabemos se quem está tentando é o dono
    # legitimo da conta, entao nao ha motivo para dar a ele mais informacao
    # do que a uma senha errada.
    if not user.is_active:
        raise HTTPException(status_code=401, detail="credenciais invalidas")

    if not verify_password(payload.password, user.password_hash):
        # So gravamos security_event quando o tenant E conhecido (usuario
        # encontrado) -- ver "Premissas" da Task 6 do plano. Um e-mail
        # inexistente nao tem tenant para atribuir o evento, e gravar algo
        # mesmo assim permitiria a um atacante inferir quais e-mails
        # existem observando o efeito colateral.
        await record_security_event_best_effort(
            tenant_id=str(user.tenant_id), event_type="auth.login_failed",
            ip_address=request.client.host if request.client else None,
            # user_id no detail: usado pela regra SOAR por entidade
            # auth.login_failed.burst_per_user (ver app/core/detection_rules.py
            # e app/core/soar_actions.py) para agrupar as falhas por conta em
            # vez de por tenant inteiro, e suspender so a conta-alvo.
            detail={"user_id": str(user.id)},
        )
        raise HTTPException(status_code=401, detail="credenciais invalidas")

    challenge = create_access_token(
        {"sub": str(user.id), "tenant_id": str(user.tenant_id), "purpose": "mfa_challenge"},
        expires_minutes=5,
    )
    return LoginStep1Response(mfa_required=True, mfa_challenge_token=challenge)


@router.post("/mfa/setup")
async def mfa_setup(payload: dict):
    # Fix aplicado na Task 33 (flagged na revisao da Task 31): sem este
    # try/except, um mfa_challenge_token expirado/invalido (ou qualquer
    # string arbitraria) faz decode_access_token levantar e vazar um 500
    # cru, em vez do 401 que o TenantContextMiddleware (Task 26) ja devolve
    # para o mesmo tipo de falha de decodificacao.
    try:
        claims = decode_access_token(payload["mfa_challenge_token"])
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token")
    vault = get_vault_client()
    # Fix pos-auditoria de seguranca (achado CRITICO): o mfa_challenge_token
    # so prova que o chamador sabe a senha da conta (Task 30) -- nao prova
    # posse do segundo fator ja cadastrado. Sem este check, qualquer pessoa
    # que descubra a senha (phishing, reuso de senha, senha fraca) conseguia
    # completar o login sozinha: chamava este endpoint para gerar um
    # segredo TOTP proprio, sobrescrevendo o do dono real da conta, e entao
    # chamava /mfa/verify com o proprio codigo -- bypass completo do
    # segundo fator, justamente no momento em que ele deveria impedir o
    # acesso. Agora so se permite gerar um segredo novo quando nenhum ainda
    # existe para este usuario (primeiro cadastro); reconfigurar um MFA ja
    # ativo exige um fluxo autenticado proprio (fora do escopo deste fix),
    # nao esta rota pre-autenticacao.
    if vault.get_secret(claims["tenant_id"], f"mfa:{claims['sub']}") is not None:
        raise HTTPException(status_code=403, detail="mfa ja configurado para este usuario")
    secret = pyotp.random_base32()
    vault.set_secret(claims["tenant_id"], f"mfa:{claims['sub']}", secret)
    otpauth_url = pyotp.totp.TOTP(secret).provisioning_uri(name=claims["sub"], issuer_name="LORDAM CyberShield")
    return {"otpauth_url": otpauth_url}


@router.post("/mfa/verify", response_model=TokenResponse)
async def mfa_verify(payload: MfaVerifyRequest):
    # Mesmo fix de 401-vs-500 aplicado acima em mfa_setup -- ver comentario
    # la para o motivo.
    try:
        claims = decode_access_token(payload.mfa_challenge_token)
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token")
    secret = get_vault_client().get_secret(claims["tenant_id"], f"mfa:{claims['sub']}")
    if not secret or not pyotp.TOTP(secret).verify(payload.totp_code, valid_window=1):
        # claims["tenant_id"] veio de um challenge token assinado por nos
        # mesmos (decode_access_token ja validou a assinatura) -- confiavel.
        await record_security_event_best_effort(
            tenant_id=claims["tenant_id"], event_type="auth.mfa_failed",
            detail={"user_id": claims["sub"]},
        )
        raise HTTPException(status_code=401, detail="codigo mfa invalido")
    async with AsyncSessionLocal() as session:
        # Ver cabecalho deste arquivo: "SET LOCAL ... = :t" nao aceita bind
        # parameters no Postgres; usamos set_config (mesmo fix das Tasks
        # 22/23/24/27/29/30).
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": claims["tenant_id"]},
        )
        # Mesmo achado de auditoria do fix em /v1/auth/login (ver comentario
        # la): sem esta checagem, uma conta suspensa por uma acao SOAR
        # DEPOIS de ja ter emitido um mfa_challenge_token (valido por 5
        # minutos) ainda conseguia completar o login normalmente, desde que
        # acertasse o codigo TOTP dentro dessa janela. Diferente do login
        # (etapa 1), aqui ja houve senha certa + segundo fator certo -- nao
        # ha mais enumeracao a proteger, entao a mensagem pode ser
        # especifica.
        user_row = (await session.execute(
            select(User.is_active).where(User.id == claims["sub"])
        )).first()
        if user_row is None or not user_row.is_active:
            raise HTTPException(status_code=403, detail="conta suspensa")
        role_row = (await session.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == claims["sub"])
        )).first()
    token = create_access_token({
        "sub": claims["sub"], "tenant_id": claims["tenant_id"], "role": role_row[0] if role_row else None,
    })
    return TokenResponse(access_token=token)

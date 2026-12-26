# Ambiente: Development

## Propósito

Ambiente de trabalho individual do desenvolvedor, usado para rodar a API, o
banco de dados e os testes localmente (ou em um container/VM pessoal)
durante a escrita de código. Não processa dados reais de clientes nem
tráfego externo. É descartável: pode ser recriado a qualquer momento a
partir do zero (`docker compose down -v` + subir de novo), sem impacto em
nenhum outro ambiente.

## Variáveis esperadas

Baseadas em `.env.example` (raiz do repositório). Em `development`, os
valores podem ser fracos/fixos, pois não há dado sensível real envolvido:

| Variável | Uso |
|---|---|
| `POSTGRES_OWNER_PASSWORD` | Senha do role `lordam_owner` (dono do schema, roda migrations). |
| `POSTGRES_APP_PASSWORD` | Senha do role `lordam_app` (usado pela API em runtime, sem DDL). |
| `POSTGRES_LOGIN_LOOKUP_PASSWORD` | Senha do role `lordam_login_lookup` (acesso restrito usado no fluxo de login). |
| `DATABASE_URL_OWNER` | Connection string (asyncpg) usada por migrations/admin, role owner. |
| `DATABASE_URL_APP` | Connection string usada pela API em runtime, role app. |
| `DATABASE_URL_LOGIN_LOOKUP` | Connection string usada apenas no lookup de login, role restrito. |
| `JWT_SECRET` | Segredo de assinatura dos JWTs emitidos no login. |
| `VAULT_MASTER_KEY` | Chave Fernet usada para cifrar/decifrar o cofre de segredos local. |
| `VAULT_STORAGE_PATH` | Caminho do arquivo onde o cofre cifrado é persistido (ex.: `./data/vault.enc`). |

Copie `.env.example` para `.env` e preencha com valores locais (os `change_me_in_env`
default são aceitáveis em `development`, nunca em ambientes acima deste).

## Política de acesso

Acesso livre para qualquer desenvolvedor da equipe em sua própria máquina/
container. Não há MFA nem aprovação dupla — o ambiente não guarda segredo
de produção nem dado real, então o risco de exposição é baixo e o controle
de acesso humano não se aplica aqui.

## Estado de implementação (Fase 1)

Único ambiente, junto com `testing`, efetivamente executado e coberto por
testes automatizados nesta fase (`docker-compose`, migrations, suíte
`pytest`). Os ambientes abaixo (`staging`, `production`, `dr`) são, por ora,
apenas documentação de processo/infraestrutura alvo — o provisionamento real
(Terraform) é tratado na Task 48 e está fora do escopo de código da Fase 1.

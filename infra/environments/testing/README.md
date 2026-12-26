# Ambiente: Testing

## Propósito

Ambiente efêmero usado para rodar a suíte automatizada (`pytest`, testes de
isolamento multi-tenant, testes de integração) tanto localmente quanto em
CI. É recriado do zero a cada execução (fixtures de banco, migrations,
seed de dados sintéticos) e destruído ao final. Nunca contém dado real de
cliente — todos os dados são gerados pelas próprias fixtures/factories dos
testes.

## Variáveis esperadas

Mesmo conjunto de `.env.example`, mas apontando para uma instância de banco
dedicada a testes (nunca a mesma de `development`, para evitar que uma
suíte destrutiva — ex.: testes de isolamento entre tenants — corrompa dados
usados manualmente durante o desenvolvimento):

| Variável | Observação em `testing` |
|---|---|
| `POSTGRES_OWNER_PASSWORD` / `POSTGRES_APP_PASSWORD` / `POSTGRES_LOGIN_LOOKUP_PASSWORD` | Valores fixos e descartáveis, definidos no workflow de CI (ex.: GitHub Actions secrets de repositório, não de ambiente protegido). |
| `DATABASE_URL_OWNER` / `DATABASE_URL_APP` / `DATABASE_URL_LOGIN_LOOKUP` | Apontam para o banco de testes criado pelo próprio job de CI (ex.: serviço `postgres` efêmero do pipeline). |
| `JWT_SECRET` | Valor fixo de teste; irrelevante fora da execução da suíte. |
| `VAULT_MASTER_KEY` | Chave Fernet de teste gerada/fixa no pipeline; o arquivo cifrado do cofre é descartado ao final do job. |
| `VAULT_STORAGE_PATH` | Caminho temporário (ex.: dentro do workspace do runner), removido ao final da execução. |

Nenhum segredo real de negócio deve existir neste ambiente em nenhuma
hipótese — por definição, tudo aqui é disposable.

## Política de acesso

Sem controle de acesso humano formal: o ambiente só existe durante a
execução do pipeline (ou localmente, na máquina do desenvolvedor) e não
retém estado entre execuções. Qualquer pessoa com permissão para rodar o
pipeline de CI do repositório pode disparar execuções neste ambiente.

## Estado de implementação (Fase 1)

Implementado e exercitado continuamente: é o ambiente onde roda toda a
suíte de testes desta fase, incluindo os testes de isolamento multi-tenant
que comprovam o critério de saída da seção 19. A integração com um runner
de CI gerenciado (criação automática do serviço de banco, cache de
dependências etc.) é tratada nas tarefas de CI/CD deste mesmo milestone
(M7), não nesta pasta de documentação.

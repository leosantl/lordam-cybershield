# Ambiente: DR (Disaster Recovery)

## Propósito

Ambiente de contingência, mantido para restaurar o serviço (ou assumir o
tráfego) caso o ambiente de `production` fique indisponível ou tenha seus
dados comprometidos/corrompidos. Normalmente fica "frio" ou "morno"
(infraestrutura pronta para ser ativada, mas sem tráfego em condições
normais) e é ativado por um procedimento de failover controlado, não por
deploy automático contínuo como em `staging`/`production`.

## Variáveis esperadas

Mesmo conjunto de `.env.example` que `production`, com valores próprios
deste ambiente (nunca copiados em texto puro de produção para um arquivo
local):

| Variável | Observação em `dr` |
|---|---|
| `POSTGRES_OWNER_PASSWORD` / `POSTGRES_APP_PASSWORD` / `POSTGRES_LOGIN_LOOKUP_PASSWORD` | Credenciais próprias do ambiente de DR, sincronizadas pelo mesmo gerenciador de segredos usado em produção, nunca reaproveitando os mesmos segredos literais por padrão (reduz o impacto caso o comprometimento de produção tenha incluído exfiltração de segredos). |
| `DATABASE_URL_OWNER` / `DATABASE_URL_APP` / `DATABASE_URL_LOGIN_LOOKUP` | Apontam para a réplica/instância de banco de DR, mantida em sincronia com produção pelo mecanismo de backup/replicação definido na infraestrutura (a definir fora do escopo de código da Fase 1). |
| `JWT_SECRET` | Deve poder ser trocado por um novo segredo no momento do failover (invalidando sessões antigas), ou sincronizado com produção — decisão de runbook, não de código, nesta fase. |
| `VAULT_MASTER_KEY` | Mesmo gap já registrado para `production`: a chave mestra do cofre precisa, no alvo final, estar protegida por KMS gerenciado, com replicação segura até o ambiente de DR. Não implementado nesta fase. |
| `VAULT_STORAGE_PATH` | Deve referenciar uma cópia restaurada a partir do backup mais recente íntegro do cofre de produção, validada antes da ativação do DR. |

## Política de acesso

- Acesso extremamente restrito: apenas para execução de testes periódicos
  de restauração/failover (planejados) e para ativação real em um
  incidente declarado.
- Ativação do DR exige **MFA de operador** e **aprovação dupla** — por ser
  uma operação de alto impacto (pode envolver promover o banco de DR a
  primário e redirecionar tráfego de produção), o requisito de dupla
  aprovação é, se possível, ainda mais estrito que em `production` (ex.:
  aprovação de um responsável técnico e de um responsável de negócio).
- Todo teste de failover e toda ativação real devem ser registrados na
  trilha de auditoria e documentados em um runbook mantido pela equipe
  operacional.

Como em `production`, estes controles de acesso humano são requisitos de
**processo organizacional**: nenhum gate automatizado de código os aplica
nesta fase.

## Estado de implementação (Fase 1)

Ambiente não provisionado nesta fase. Este README registra o propósito, as
variáveis esperadas e a política de acesso exigidos para quando a
infraestrutura de DR for construída; o runbook de failover, a estratégia
de replicação de dados e a escolha de provedor permanecem pendentes e
fora do escopo de código da Fase 1 (ver Task 48 e as premissas/riscos do
plano).

# Ambiente: Production

## Propósito

Ambiente que atende clientes reais do SOCaaS: processa dados reais de
tenants, segredos reais (cofre, certificados, chaves de assinatura) e é a
fonte de verdade da trilha de auditoria inviolável exigida pelo plano. É o
ambiente de maior criticidade e o de superfície de risco mais alta em caso
de comprometimento ou perda de disponibilidade.

## Variáveis esperadas

Mesmas chaves de `.env.example`, porém nenhuma delas deve residir em
arquivo `.env` em disco neste ambiente — devem vir de um gerenciador de
segredos/KMS gerenciado (ex.: AWS Secrets Manager/KMS, GCP Secret Manager,
HashiCorp Vault gerenciado, conforme a decisão de provedor ainda pendente
da Task 48), injetadas em runtime:

| Variável | Observação em `production` |
|---|---|
| `POSTGRES_OWNER_PASSWORD` | Usada apenas pelo pipeline de migrations, nunca pela API em runtime; rotação periódica obrigatória. |
| `POSTGRES_APP_PASSWORD` / `POSTGRES_LOGIN_LOOKUP_PASSWORD` | Credenciais de runtime com privilégio mínimo (roles `lordam_app`/`lordam_login_lookup`), rotacionadas periodicamente. |
| `DATABASE_URL_OWNER` / `DATABASE_URL_APP` / `DATABASE_URL_LOGIN_LOOKUP` | Apontam para a instância de banco de produção; acesso de rede restrito (sem exposição pública direta). |
| `JWT_SECRET` | Segredo de alta entropia, exclusivo de produção, com plano de rotação e invalidação de sessões em caso de suspeita de vazamento. |
| `VAULT_MASTER_KEY` | Chave mestra do cofre de segredos da aplicação; em produção deve ser protegida por um KMS real (cifrada em repouso, nunca em texto puro em variável de ambiente simples) — **este é um gap conhecido da Fase 1**: a implementação atual usa Fernet com chave única (`VAULT_MASTER_KEY`), adequada para desenvolvimento/testes, mas a integração com um KMS gerenciado para produção ainda não foi construída nesta fase. |
| `VAULT_STORAGE_PATH` | Em produção, deve apontar para armazenamento durável com backup e criptografia em repouso gerenciados pela infraestrutura, não para um arquivo local simples de container efêmero. |

## Política de acesso

- Nenhum acesso humano direto de rotina ao ambiente; mudanças chegam via
  pipeline de CI/CD a partir de `staging` homologado.
- Qualquer acesso interativo excepcional (shell, banco, cofre, chaves)
  exige **MFA de operador** e **aprovação dupla** (segunda pessoa
  autorizada confirmando a ação antes da execução).
- Segregação de funções: quem aprova não deve ser a mesma pessoa que
  executa, quando praticável.
- Toda ação excepcional deve ser registrada na trilha de auditoria.

Importante: os itens acima descrevem um **requisito/processo
organizacional** a ser seguido pela equipe operacional. Nesta fase, não há
nenhum controle de código (ex.: gate automatizado de "duas aprovações" ou
verificação de MFA de operador no momento do acesso à infraestrutura) que
imponha isso — a aplicação de controle de acesso humano está, por
definição do plano, fora do escopo de código da Fase 1.

## Estado de implementação (Fase 1)

Ambiente não provisionado nesta fase. Este README documenta propósito,
variáveis e política de acesso exigidos; a infraestrutura real (Terraform/
Ansible, KMS gerenciado, rede, backups) depende de decisões de provedor
ainda pendentes (Task 48) e está fora do escopo de código concluído na
Fase 1.

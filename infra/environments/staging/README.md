# Ambiente: Staging

## Propósito

Ambiente de homologação, topologicamente equivalente ao de produção
(mesmas versões de serviço, mesmo gateway, mesmo esquema de banco via as
mesmas migrations), usado para validar releases antes de promovê-las a
produção e para a homologação funcional/manual da Fase 1 junto ao usuário
(seção 22 do plano). Pode conter dados sintéticos realistas, mas nunca
dado real de cliente.

## Variáveis esperadas

Mesmas chaves de `.env.example`, porém com valores próprios do ambiente,
gerenciados fora do controle de versão:

| Variável | Observação em `staging` |
|---|---|
| `POSTGRES_OWNER_PASSWORD` / `POSTGRES_APP_PASSWORD` / `POSTGRES_LOGIN_LOOKUP_PASSWORD` | Senhas únicas do ambiente, armazenadas em um gerenciador de segredos (ex.: secret manager do provedor de nuvem escolhido na Task 48, ou cofre de CI/CD com escopo restrito ao ambiente `staging`). |
| `DATABASE_URL_OWNER` / `DATABASE_URL_APP` / `DATABASE_URL_LOGIN_LOOKUP` | Apontam para a instância de banco de staging, isolada de produção e de desenvolvimento. |
| `JWT_SECRET` | Segredo único do ambiente; nunca reaproveitado de `development`/`testing` nem compartilhado com `production`. |
| `VAULT_MASTER_KEY` | Chave Fernet única do ambiente; rotação segue o mesmo processo que será definido para produção. |
| `VAULT_STORAGE_PATH` | Caminho persistente (volume dedicado), com backup incluído no mesmo esquema de produção para validar o processo de restauração. |

## Política de acesso

- Acesso de deploy restrito à pipeline de CI/CD (sem push manual de
  artefatos por desenvolvedores).
- Acesso interativo (shell, banco, cofre) restrito à equipe técnica
  responsável pela homologação, via lista nominal mantida fora deste
  repositório.
- Recomenda-se MFA de operador para qualquer acesso interativo, como
  preparação para o mesmo requisito em produção — mas isso é tratado aqui
  como **processo organizacional**, não como controle aplicado por código
  nesta fase.

## Estado de implementação (Fase 1)

Ambiente ainda não provisionado nesta fase: esta pasta documenta o
propósito e os requisitos, mas a criação efetiva da infraestrutura
(Terraform/Ansible) é tratada nas Tasks 48 e 49 e pode não ser concluída
dentro do escopo de código da Fase 1 (ver riscos/premissas do plano sobre
decisão de provedor de nuvem pendente). Não assumir que `staging` está
no ar apenas por este README existir.

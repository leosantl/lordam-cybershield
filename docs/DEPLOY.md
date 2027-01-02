# Colocando o LORDAM CyberShield no ar (uma VPS)

## O que você precisa

- Um servidor **Ubuntu 24.04** (DigitalOcean, Hetzner etc.) com pelo menos
  **4 GB de RAM**, 2 vCPUs e 40 GB de disco.
- Um domínio (ex.: `app.suaempresa.com.br`) com um registro **A** apontando
  para o IP do servidor.
- Portas **22, 80 e 443** liberadas no firewall do provedor. Nenhuma outra
  precisa estar aberta.
- Um servidor **só para este sistema**. Se as portas 80 ou 443 já estiverem em
  uso, ou se houver outro projeto Docker chamado `lordam`, o instalador para
  antes de alterar qualquer coisa.

## Instalação

Conecte no servidor (`ssh root@IP`) e rode:

```sh
apt-get update && apt-get install -y git
git clone https://github.com/leosantl/lordam-cybershield.git
cd lordam-cybershield
./infra/scripts/deploy.sh
```

O script instala o Docker, pergunta o domínio e um e-mail, gera todas as
senhas em `infra/.env.production`, sobe o sistema com HTTPS e cria o banco.

**Copie `infra/.env.production` para um lugar seguro fora do servidor.** Se ele
se perder, ninguém consegue passar pelo código do autenticador.

## Primeira empresa e primeiro acesso

O cadastro público fica fechado; cada cliente é criado por você:

```sh
./infra/scripts/compose.sh exec backend python -m app.scripts.manage create-tenant \
  --name "Minha Empresa" --email voce@suaempresa.com
```

Abra `https://seu-dominio`, entre com o e-mail e a senha e leia o QR code com
um aplicativo autenticador. Os demais usuários da empresa são convidados pela
tela **Usuários** e fazem o mesmo no primeiro acesso.

## Operação

| Tarefa | Comando (na pasta do projeto) |
| --- | --- |
| Ver o estado | `./infra/scripts/compose.sh ps` |
| Ver os registros | `./infra/scripts/compose.sh logs -f backend` |
| Atualizar | `git pull && ./infra/scripts/deploy.sh` |
| Backup | `./infra/scripts/backup-prod.sh` |
| Restaurar | `./infra/scripts/restore-prod.sh infra/backups/lordam-<data>.tar.gz` |

Comandos de suporte, todos depois de
`./infra/scripts/compose.sh exec backend python -m app.scripts.manage`:

| Situação | Comando |
| --- | --- |
| Conta suspensa e não há outro administrador | `reactivate-user --email x@y.com` |
| Perdeu o celular do autenticador | `reset-mfa --email x@y.com` |
| Esqueceu a senha | `reset-password --email x@y.com` |

Antes de redefinir senha ou autenticador, confirme a identidade de quem pede:
esses comandos entregam a conta a quem os recebe.

### Backup automático

Rode `crontab -e` e acrescente (ajuste o caminho):

```
17 3 * * * /root/lordam-cybershield/infra/scripts/backup-prod.sh >> /var/log/lordam-backup.log 2>&1
```

O backup fica no próprio servidor e contém todos os segredos. Copie-o
regularmente para fora, criptografado (ex.: `gpg -c arquivo.tar.gz`), e teste a
restauração de tempos em tempos. O índice de busca do SIEM não entra no backup:
a restauração o reconstrói a partir do banco (também disponível à mão, com o
comando de suporte `reindex-search`).

## E-mail e Slack

Para os alertas chegarem por e-mail, preencha `SMTP_HOST`, `SMTP_USER` e
`SMTP_PASSWORD` em `infra/.env.production` (serviço como Amazon SES, Brevo ou o
SMTP do seu provedor) e rode `./infra/scripts/deploy.sh` de novo. Para o Slack,
preencha `SLACK_WEBHOOK_URL`.

## Limites que você precisa conhecer

- **Um servidor só.** Se ele cair, o sistema cai. Não há alta disponibilidade.
- **Cofre de MFA em arquivo criptografado**, com a chave no mesmo servidor:
  quem tiver acesso root alcança os dois. O HashiCorp Vault em modo servidor
  exigiria destravamento manual a cada reinício; é uma evolução possível, com
  um serviço de chaves (KMS) para destravar sozinho.
- **Suspensão automática** (5 senhas erradas em 10 minutos) pode ser provocada
  por quem souber o e-mail de um usuário. A reativação é manual.
- A sessão expira em 15 minutos (`JWT_ACCESS_TOKEN_MINUTES`). Uma conta
  suspensa mantém a sessão aberta até ela expirar.
- Não há cobrança, "esqueci minha senha" na tela nem troca de senha pelo
  próprio usuário.
- Termos de uso, política de privacidade (LGPD), contratos e certificações não
  fazem parte do software.

# Homologação — Fase 1 (Fundação segura)

**Data (UTC):** 2026-12-27T23:59:48Z
**Commit homologado:** `8af7fd7f7a18afcc8f3a1c1de5c62064673276e9` (branch `main`, local e remoto idênticos)

## Decisão
O usuário (dono do repositório) homologou a Fase 1 como aceita, após revisão
dos 4 critérios de aceite (seção 22.2) e do critério de saída (seção 19),
reconfirmados ao vivo nesta data:

| # | Critério | Reconfirmação ao vivo |
|---|---|---|
| 1 | Tenant não acessa dados de outro tenant | `pytest backend/tests/isolation -v` — 7/7 passed |
| 2 | Ação administrativa gera registro que o admin não apaga | `DELETE`/`UPDATE` em `audit_logs` tentados como `lordam_owner` (superuser) — ambos bloqueados pelo trigger `audit_logs_block_mutation()` |
| 3 | Backup restaurado ao menos uma vez | `docs/evidence/backup-restore-drill.md` (Task 69) |
| 4 | Instalação reproduzível a partir do repositório | `docs/SETUP.md` (Task 70), validado em checkout limpo |
| Saída (seção 19) | Isolamento comprovado por testes, bloqueante no CI | `pytest -q` — 79/79 passed; CI do commit `8af7fd7` com os 5 checks obrigatórios verdes (`lint`, `test`, `isolation`, `dependency-scan`, `secret-scan`), além de `build` |

Branch protection (GitHub Ruleset "Main", id `30662123`, enforcement `active`,
`current_user_can_bypass: never`) exige os 5 checks acima antes de qualquer
merge em `main`.

## Pendências registradas (não bloqueiam a homologação)

1. **[Prioridade alta — issue aberta]** Senhas das roles `lordam_app` e
   `lordam_login_lookup` hardcoded como `change_me_in_env` diretamente no
   código das migrations (`0001_app_role_and_extensions.py`,
   `0012_login_lookup_role.py`), em vez de lidas de variável de ambiente real.
   Isso contraria a regra da seção 20 ("segredos somente em cofre, nunca em
   texto puro no código ou no CI"), e como o repositório é público, a senha
   já está exposta no histórico de commits. Rastreado em
   [issue #1](https://github.com/leosantl/lordam-cybershield/issues/1).
2. Endpoint `POST /v1/health/heartbeat` autentica via JWT, não via API key
   real — o modelo `ApiKey` existe mas não tem autenticação ligada a ele.
   Só importa quando agentes de campo reais forem colocados em produção.
3. Next.js 14.2.35 (linha mais recente do 14.x) ainda tem 4 vulnerabilidades
   críticas conhecidas (RCE via Image Optimization API, RCE em hospedagem
   Windows) que só uma migração para Next 15.5.24+/16.3.3+ resolve. Risco
   baixo nesta fase (sem uso de `next/image`, hospedagem em Docker/Linux),
   mas recomendado planejar o upgrade antes de produção real.

Este arquivo é um registro histórico da decisão; não deve ser reescrito em
futuras fases — novas revisões vão em documentos próprios.

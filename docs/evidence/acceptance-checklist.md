# Checklist de aceite — Fase 1

| Critério (22.2) | Evidência |
|---|---|
| 1. Tenant não acessa dados de outro (API, banco, cache/cofre, arquivos) | `backend/tests/isolation/*` — job `isolation` do CI, obrigatório para merge |
| 2. Ação administrativa gera registro que o próprio administrador não consegue apagar | `backend/tests/integration/test_audit_log_immutability.py` + triggers/REVOKE da migração `0010` |
| 3. Backup restaurado ao menos uma vez | `docs/evidence/backup-restore-drill.md` |
| 4. Instalação reproduzível a partir do repositório e da documentação | `docs/SETUP.md`, validado em checkout limpo |
| Critério de saída (seção 19): isolamento comprovado por testes | `backend/tests/isolation/*` |

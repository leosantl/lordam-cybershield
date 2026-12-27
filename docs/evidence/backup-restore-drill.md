# Evidência — Drill real de backup e restore (critério de aceite #3)

Execução real (não simulada) do drill de backup+restore contra o banco de
desenvolvimento vivo (`infra-db-1`), para comprovar o critério de aceite #3
("backup restaurado ao menos uma vez").

- **Timestamp UTC de execução:** 2026-12-27T22:42:56Z
- **Timestamp do arquivo de dump:** 20261227T224220Z
- **Arquivo de dump:** `/tmp/lordam-backups/lordam_20261227T224220Z.dump`
- **SHA-256 do dump** (saída literal de `cat lordam_20261227T224220Z.dump.sha256`):

```
0ba7f835371024d33e7e087c47e2c335e19e5d649f451b667054b7c602e71fed  /tmp/lordam-backups/lordam_20261227T224220Z.dump
```

## Estado inicial (baseline)

```
$ docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c "SELECT count(*) FROM tenants;"
 count
-------
   144
(1 row)
```

## Passo 1 — Confirmar stack no ar

```
$ docker compose -f infra/docker-compose.yml ps
NAME         IMAGE                COMMAND                  SERVICE   CREATED        STATUS                       PORTS
infra-db-1   postgres:16-alpine   "docker-entrypoint.s…"   db        30 hours ago   Up About an hour (healthy)   0.0.0.0:5432->5432/tcp

$ make up
docker compose -f infra/docker-compose.yml up -d db
 Container infra-db-1 Running
```

## Passo 2 — Backup real

Comando:
```
./infra/scripts/backup.sh /tmp/lordam-backups
```

Saída literal:
```
 infra-db-1 Copying infra-db-1:/tmp/backup.dump to /tmp/lordam-backups/lordam_20261227T224220Z.dump
 infra-db-1 Copied infra-db-1:/tmp/backup.dump to /tmp/lordam-backups/lordam_20261227T224220Z.dump
Backup salvo em /tmp/lordam-backups/lordam_20261227T224220Z.dump
```

## Passo 3 — Inserir dado de prova (drift)

O comando literal do plano (`INSERT INTO tenants (id, name, slug) VALUES (...)`)
falhou na primeira tentativa porque o schema real da tabela `tenants` exige a
coluna `is_active` (NOT NULL, sem default), o que o comando do plano não
preenchia. Isso foi registrado como achado real, não omitido:

```
$ docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c \
  "INSERT INTO tenants (id, name, slug) VALUES (gen_random_uuid(), 'DriftTenant', 'drift-tenant')"
ERROR:  null value in column "is_active" of relation "tenants" violates not-null constraint
DETAIL:  Failing row contains (88ddda69-e18b-48d6-a2bd-9c94f31dfe4f, 2026-12-27 22:42:28.590561+00, 2026-12-27 22:42:28.590561+00, null, DriftTenant, drift-tenant, null).
```

Comando ajustado (adicionando `is_active`) executado com sucesso:

```
$ docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c \
  "INSERT INTO tenants (id, name, slug, is_active) VALUES (gen_random_uuid(), 'DriftTenant', 'drift-tenant', true)"
INSERT 0 1
```

Confirmação de que o dado de drift estava presente antes do restore:

```
$ docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c "SELECT count(*) FROM tenants WHERE slug = 'drift-tenant'"
 count
-------
     1
(1 row)
```

## Passo 4 — Restore real

Comando:
```
./infra/scripts/restore.sh /tmp/lordam-backups/lordam_20261227T224220Z.dump
```

Saída literal (inclui verificação de checksum):
```
/tmp/lordam-backups/lordam_20261227T224220Z.dump: OK
 infra-db-1 Copying /tmp/lordam-backups/lordam_20261227T224220Z.dump to infra-db-1:/tmp/restore.dump
 infra-db-1 Copied /tmp/lordam-backups/lordam_20261227T224220Z.dump to infra-db-1:/tmp/restore.dump
Restore concluido a partir de /tmp/lordam-backups/lordam_20261227T224220Z.dump
```

## Passo 5 — Verificação pós-restore

Comando:
```
docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c \
  "SELECT count(*) FROM tenants WHERE slug = 'drift-tenant'"
```

Saída literal (resultado real, copiado do terminal):
```
 count
-------
     0
(1 row)
```

**Resultado: 0 — conforme o critério de aceite esperado.** O restore removeu o
dado inserido após o backup, comprovando que o mecanismo de backup/restore
reverte corretamente o drift.

## Estado final do banco (pós-drill)

```
$ docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c "SELECT count(*) FROM tenants;" -c "SELECT count(*) FROM audit_logs;"
 count
-------
   144
(1 row)

 count
-------
   122
(1 row)
```

O banco de desenvolvimento (`infra-db-1`) foi revertido para o snapshot
tirado no Passo 2 (momento do backup), como esperado e correto para este
drill — `tenants` voltou a 144 (igual ao baseline anterior ao drift) e
`audit_logs` ficou em 122 após o restore. Nenhuma tentativa foi feita de
restaurar estado posterior ao backup, pois isso anularia o propósito do
drill.

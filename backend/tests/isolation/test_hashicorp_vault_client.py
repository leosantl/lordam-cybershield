"""Isolamento multi-tenant via cofre de segredos (vault) -- backend HashiCorp Vault.

Mesmo papel de test_vault_isolation.py (que cobre o backend em arquivo
local, ainda o default), mas para o novo backend real (achado da
auditoria: "VaultClient e um unico arquivo Fernet, documentado como
stopgap da Fase 1"). Roda contra um Vault de verdade (nao mock) -- requer
VAULT_ADDR/VAULT_TOKEN apontando para uma instancia em modo dev (ver
infra/docker-compose.yml, servico `vault`, e o job `vault-backend` no CI).
"""
import os

import pytest

from app.services.vault_client import HashiCorpVaultClient

pytestmark = pytest.mark.skipif(
    not os.environ.get("VAULT_ADDR"),
    reason="requer um Vault real (VAULT_ADDR nao configurado neste ambiente)",
)


@pytest.fixture
def vault():
    return HashiCorpVaultClient(
        addr=os.environ["VAULT_ADDR"],
        token=os.environ.get("VAULT_TOKEN", ""),
    )


def test_vault_isolates_secrets_by_tenant(vault):
    vault.set_secret("tenant-a", "mfa", "SECRET-A")
    vault.set_secret("tenant-b", "mfa", "SECRET-B")
    assert vault.get_secret("tenant-a", "mfa") == "SECRET-A"
    assert vault.get_secret("tenant-b", "mfa") == "SECRET-B"
    assert vault.get_secret("tenant-b", "mfa") != vault.get_secret("tenant-a", "mfa")


def test_get_secret_returns_none_for_unknown_tenant_or_key(vault):
    assert vault.get_secret("tenant-sem-nenhum-segredo", "mfa") is None
    vault.set_secret("tenant-c", "mfa", "SECRET-C")
    assert vault.get_secret("tenant-c", "chave-que-nao-existe") is None


def test_set_secret_preserves_other_keys_of_the_same_tenant(vault):
    # read-modify-write no mesmo path do KV v2 -- escrever uma chave nova
    # nao pode apagar outra ja existente do mesmo tenant.
    vault.set_secret("tenant-d", "mfa", "SECRET-D")
    vault.set_secret("tenant-d", "outra-chave", "OUTRO-VALOR")
    assert vault.get_secret("tenant-d", "mfa") == "SECRET-D"
    assert vault.get_secret("tenant-d", "outra-chave") == "OUTRO-VALOR"


def test_delete_secret_removes_only_that_key(vault):
    vault.set_secret("tenant-e", "mfa", "SECRET-E")
    vault.set_secret("tenant-e", "outra-chave", "FICA")
    vault.delete_secret("tenant-e", "mfa")
    vault.delete_secret("tenant-e", "chave-que-nao-existe")
    assert vault.get_secret("tenant-e", "mfa") is None
    assert vault.get_secret("tenant-e", "outra-chave") == "FICA"

"""Isolamento multi-tenant via cofre de segredos (vault).

Este arquivo reside em `tests/isolation/`, diretorio coberto pelo job
obrigatorio `isolation` do CI (ver .github/workflows/ci.yml), que executa
`pytest tests/isolation -v`. A Task 61 confirma formalmente esse
posicionamento, garantindo que o isolamento do vault por tenant seja
verificado no gate de CI junto com os demais testes de isolamento.
"""

from app.services.vault_client import FileVaultClient

def test_vault_isolates_secrets_by_tenant(tmp_path):
    from cryptography.fernet import Fernet
    key = Fernet.generate_key().decode()
    vault = FileVaultClient(key, str(tmp_path / "vault.enc"))
    vault.set_secret("tenant-a", "mfa", "SECRET-A")
    vault.set_secret("tenant-b", "mfa", "SECRET-B")
    assert vault.get_secret("tenant-a", "mfa") == "SECRET-A"
    assert vault.get_secret("tenant-b", "mfa") == "SECRET-B"
    assert vault.get_secret("tenant-b", "mfa") != vault.get_secret("tenant-a", "mfa")

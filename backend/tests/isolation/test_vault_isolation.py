from app.services.vault_client import VaultClient

def test_vault_isolates_secrets_by_tenant(tmp_path):
    from cryptography.fernet import Fernet
    key = Fernet.generate_key().decode()
    vault = VaultClient(key, str(tmp_path / "vault.enc"))
    vault.set_secret("tenant-a", "mfa", "SECRET-A")
    vault.set_secret("tenant-b", "mfa", "SECRET-B")
    assert vault.get_secret("tenant-a", "mfa") == "SECRET-A"
    assert vault.get_secret("tenant-b", "mfa") == "SECRET-B"
    assert vault.get_secret("tenant-b", "mfa") != vault.get_secret("tenant-a", "mfa")

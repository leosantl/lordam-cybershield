# backend/app/services/vault_client.py
import json
from pathlib import Path
from cryptography.fernet import Fernet
from app.config import get_settings

class VaultClient:
    def __init__(self, master_key: str, storage_path: str):
        self._fernet = Fernet(master_key.encode())
        self._path = Path(storage_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.write_bytes(self._fernet.encrypt(b"{}"))

    def _load(self) -> dict:
        return json.loads(self._fernet.decrypt(self._path.read_bytes()))

    def _save(self, data: dict) -> None:
        self._path.write_bytes(self._fernet.encrypt(json.dumps(data).encode()))

    def set_secret(self, tenant_id: str, key: str, value: str) -> None:
        data = self._load()
        data.setdefault(tenant_id, {})[key] = value
        self._save(data)

    def get_secret(self, tenant_id: str, key: str) -> str | None:
        return self._load().get(tenant_id, {}).get(key)

def get_vault_client() -> VaultClient:
    s = get_settings()
    return VaultClient(s.vault_master_key, s.vault_storage_path)

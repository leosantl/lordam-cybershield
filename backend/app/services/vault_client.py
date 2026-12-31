# backend/app/services/vault_client.py
import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from app.config import get_settings


class FileVaultClient:
    """Implementacao original (Fase 1 "stopgap", documentado desde entao):
    um unico arquivo Fernet local. Continua sendo o default para dev/CI
    sem Vault configurado -- ver HashiCorpVaultClient abaixo para a opcao
    recomendada em producao."""

    def __init__(self, master_key: str, storage_path: str):
        self._fernet = Fernet(master_key.encode())
        self._path = Path(storage_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.write_bytes(self._fernet.encrypt(b"{}"))

    def _load(self) -> dict:
        return json.loads(self._fernet.decrypt(self._path.read_bytes()))

    def _save(self, data: dict) -> None:
        # Escrita atomica: uma queda no meio da gravacao nao pode corromper o
        # arquivo que guarda o MFA de todos os usuarios.
        tmp = self._path.with_name(self._path.name + ".tmp")
        tmp.write_bytes(self._fernet.encrypt(json.dumps(data).encode()))
        os.replace(tmp, self._path)

    @contextmanager
    def _lock(self):
        # O backend e o CLI de operacao (app/scripts/manage.py) sao processos
        # diferentes gravando no mesmo arquivo.
        with open(self._path.with_name(self._path.name + ".lock"), "w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def set_secret(self, tenant_id: str, key: str, value: str) -> None:
        with self._lock():
            data = self._load()
            data.setdefault(tenant_id, {})[key] = value
            self._save(data)

    def get_secret(self, tenant_id: str, key: str) -> str | None:
        return self._load().get(tenant_id, {}).get(key)

    def delete_secret(self, tenant_id: str, key: str) -> None:
        with self._lock():
            data = self._load()
            if data.get(tenant_id, {}).pop(key, None) is not None:
                self._save(data)


class HashiCorpVaultClient:
    """Fix pos-auditoria de arquitetura: cofre de segredos real, via HTTP
    KV v2 do HashiCorp Vault. Um path por tenant
    (`<mount_point>/data/lordam/<tenant_id>`), guardando um dict
    {chave: valor} -- mesmo isolamento por tenant do FileVaultClient
    acima, so que cada tenant e um path distinto no Vault em vez de uma
    chave dentro de um unico arquivo local. Mesma filosofia ja usada para
    RLS no Postgres e indices por tenant no OpenSearch: "deny by default,
    um namespace por tenant".

    Chamadas sincronas e bloqueantes (como o FileVaultClient, que tambem
    bloqueia em I/O local) -- aceitavel aqui porque MFA setup/verify sao
    rotas de autenticacao de baixa frequencia, nao um loop quente."""

    def __init__(self, addr: str, token: str, mount_point: str = "secret", timeout: float = 5.0):
        self._client = httpx.Client(
            base_url=addr.rstrip("/"),
            headers={"X-Vault-Token": token},
            timeout=timeout,
        )
        self._mount_point = mount_point

    def _data_path(self, tenant_id: str) -> str:
        return f"/v1/{self._mount_point}/data/lordam/{tenant_id}"

    def _load(self, tenant_id: str) -> dict:
        resp = self._client.get(self._data_path(tenant_id))
        if resp.status_code == 404:
            return {}
        resp.raise_for_status()
        return resp.json()["data"]["data"]

    def _save(self, tenant_id: str, data: dict) -> None:
        resp = self._client.post(self._data_path(tenant_id), json={"data": data})
        resp.raise_for_status()

    def set_secret(self, tenant_id: str, key: str, value: str) -> None:
        data = self._load(tenant_id)
        data[key] = value
        self._save(tenant_id, data)

    def get_secret(self, tenant_id: str, key: str) -> str | None:
        return self._load(tenant_id).get(key)

    def delete_secret(self, tenant_id: str, key: str) -> None:
        data = self._load(tenant_id)
        if data.pop(key, None) is not None:
            self._save(tenant_id, data)


def get_vault_client():
    s = get_settings()
    if s.vault_backend == "hashicorp":
        return HashiCorpVaultClient(s.vault_addr, s.vault_token, s.vault_mount_point)
    return FileVaultClient(s.vault_master_key, s.vault_storage_path)

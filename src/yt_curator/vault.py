"""Azure Key Vault access and refresh-token storage."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from .config import Config


class VaultError(Exception):
    pass


def keyvault_client(config: Config):
    """Build a Key Vault SecretClient using the service principal in the .env file."""
    from azure.identity import ClientSecretCredential
    from azure.keyvault.secrets import SecretClient

    load_dotenv(config.env_file)
    try:
        credential = ClientSecretCredential(
            tenant_id=os.environ["GP_TENANT_ID"],
            client_id=os.environ["GP_CLIENT_ID"],
            client_secret=os.environ["GP_CLIENT_SECRET"],
        )
    except KeyError as e:
        raise VaultError(f"{e.args[0]} not set (expected in {config.env_file})")
    if not config.key_vault_url:
        raise VaultError("key_vault_url is not configured")
    return SecretClient(vault_url=config.key_vault_url, credential=credential)


def google_client_credentials(kv) -> tuple[str, str]:
    """Return (client_id, client_secret) for the Google OAuth client."""
    return kv.get_secret("googleClientId").value, kv.get_secret("googleClientSecret").value


class KeyVaultTokenStore:
    def __init__(self, kv, secret_name: str):
        self._kv = kv
        self._name = secret_name

    def load(self) -> dict | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return json.loads(self._kv.get_secret(self._name).value)
        except ResourceNotFoundError:
            return None

    def save(self, token: dict) -> None:
        self._kv.set_secret(self._name, json.dumps(token))

    def describe(self) -> str:
        return f"Key Vault secret '{self._name}'"


class FileTokenStore:
    def __init__(self, path: Path):
        self._path = path

    def load(self) -> dict | None:
        if not self._path.exists():
            return None
        return json.loads(self._path.read_text())

    def save(self, token: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.touch(mode=0o600, exist_ok=True)
        self._path.write_text(json.dumps(token))

    def describe(self) -> str:
        return f"file {self._path}"


def token_store(config: Config, kv):
    if config.token_store == "file":
        return FileTokenStore(config.token_file)
    return KeyVaultTokenStore(kv, config.token_secret_name)

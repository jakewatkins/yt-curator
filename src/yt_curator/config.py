"""Load and validate the TOML configuration file."""

import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    playlists_file: Path
    log_file: Path
    state_file: Path
    removed_log_file: Path
    env_file: Path
    key_vault_url: str
    token_store: str  # "keyvault" or "file"
    token_secret_name: str
    token_file: Path
    region: str = "US"
    max_changes_per_run: int = 100


def _path(raw: dict, key: str) -> Path:
    if key not in raw:
        raise ConfigError(f"missing required setting: {key}")
    return Path(raw[key]).expanduser()


def load_config(path: Path) -> Config:
    try:
        raw = tomllib.loads(path.read_text())
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}")
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"invalid TOML in {path}: {e}")

    token = raw.get("token", {})
    store = token.get("store", "keyvault")
    if store not in ("keyvault", "file"):
        raise ConfigError(f'token.store must be "keyvault" or "file", got {store!r}')

    cap = raw.get("max_changes_per_run", 100)
    if not isinstance(cap, int) or cap < 1:
        raise ConfigError("max_changes_per_run must be a positive integer")

    return Config(
        playlists_file=_path(raw, "playlists_file"),
        log_file=_path(raw, "log_file"),
        state_file=_path(raw, "state_file"),
        removed_log_file=_path(raw, "removed_log_file"),
        env_file=_path(raw, "env_file"),
        key_vault_url=raw.get("key_vault_url", ""),
        token_store=store,
        token_secret_name=token.get("secret_name", "youtube-token-jake-watkins-gmail-com"),
        token_file=Path(token.get("file_path", "youtube.token.json")).expanduser(),
        region=raw.get("region", "US").upper(),
        max_changes_per_run=cap,
    )

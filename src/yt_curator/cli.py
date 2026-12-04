"""Command-line entry point: `yt-curator auth` and `yt-curator run`."""

import argparse
import logging
import logging.handlers
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import curator
from .auth import AuthError, load_credentials, run_consent_flow
from .config import Config, ConfigError, load_config
from .vault import VaultError, google_client_credentials, keyvault_client, token_store

EXIT_OK, EXIT_PARTIAL, EXIT_FATAL = 0, 1, 2

log = logging.getLogger("yt_curator")


def _setup_logging(log_file: Path | None) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    stderr = logging.StreamHandler(sys.stderr)
    stderr.setFormatter(fmt)
    root.addHandler(stderr)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.handlers.TimedRotatingFileHandler(log_file, when="midnight", backupCount=14)
        fh.setFormatter(fmt)
        root.addHandler(fh)
    # Keep third-party noise out of the run log. google_auth_oauthlib logs the
    # consent URL and the OAuth callback (with its auth code); it also prints the
    # URL to the terminal, so nothing is lost by silencing it.
    for noisy in ("azure", "googleapiclient", "urllib3", "google_auth_oauthlib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def cmd_auth(config: Config) -> int:
    kv = keyvault_client(config)
    store = token_store(config, kv)
    client_id, client_secret = google_client_credentials(kv)
    print("Opening a browser for Google consent. Sign in as the account that owns the playlists.")
    run_consent_flow(client_id, client_secret, store)
    print(f"Refresh token saved to {store.describe()}.")
    return EXIT_OK


def cmd_run(config: Config, dry_run: bool) -> int:
    from .youtube import YouTube

    now = datetime.now(UTC)
    log.info("run started%s", " (dry run)" if dry_run else "")

    kv = keyvault_client(config)
    client_id, client_secret = google_client_credentials(kv)
    creds = load_credentials(client_id, client_secret, token_store(config, kv))
    playlists = curator.load_playlists(config.playlists_file)
    state = curator.load_state(config.state_file)

    result = curator.run(
        YouTube(creds),
        playlists,
        state,
        region=config.region,
        max_changes=config.max_changes_per_run,
        dry_run=dry_run,
        removed_log=config.removed_log_file,
        now=now,
    )
    if not dry_run:
        curator.save_state(config.state_file, state)

    log.info("run finished: %s", result.summary())
    return result.exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="yt-curator", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config.toml"), help="path to config TOML")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("auth", help="one-time interactive Google consent")
    run_p = sub.add_parser("run", help="curate all playlists (unattended)")
    run_p.add_argument("--dry-run", action="store_true", help="log changes without making them")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as e:
        _setup_logging(None)
        log.error("config error: %s", e)
        return EXIT_FATAL

    _setup_logging(config.log_file)
    try:
        if args.command == "auth":
            return cmd_auth(config)
        return cmd_run(config, args.dry_run)
    except (AuthError, VaultError) as e:
        log.error("%s", e)
        return EXIT_FATAL
    except Exception:
        log.exception("fatal error")
        return EXIT_FATAL


if __name__ == "__main__":
    sys.exit(main())

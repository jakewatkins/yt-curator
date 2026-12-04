# yt-curator

Daily cleanup for YouTube work-music playlists. It removes videos that are no longer available and moves newly added videos to the top. See [SPEC.md](SPEC.md) for the full behaviour.

## Setup

```sh
uv sync
cp config.example.toml config.toml     # adjust paths if needed
uv run yt-curator auth                 # one time: browser consent, saves the refresh token
```

Sign in as the account that owns the playlists.

**Google Cloud console:** the OAuth consent screen for this client must be set to **In production**. In "Testing" mode, refresh tokens expire after 7 days. The project also needs the **YouTube Data API v3** enabled.

## Running

```sh
uv run yt-curator run --dry-run   # log what would change, change nothing
uv run yt-curator run             # do it
uv run yt-curator --config /path/to/config.toml run
```

| Exit | Meaning |
|---|---|
| 0 | all playlists processed |
| 1 | partial: a playlist was skipped or failed, or the change cap was hit |
| 2 | fatal: config, Key Vault or auth problem |

## Files

All paths are set in `config.toml`:

- `log_file`: the run log, rotated daily, 14 days kept
- `state_file`: the last successful run per playlist, used to decide what counts as "new"
- `removed_log_file`: one JSON line per removed video (title, channel, video ID, reason), so you can find a video again

## Deploying

```sh
./deploy.sh
```

This runs the tests, then builds `~/apps/yt-curator`:

- `yt-curator`: the launcher. With no arguments it does the daily run; otherwise arguments go to the CLI, e.g. `~/apps/yt-curator/yt-curator run --dry-run`.
- `config.toml`: copied from [deploy/config.toml](deploy/config.toml) on every deploy, so edit it here.
- `venv/`: rebuilt on each deploy, on a uv-managed Python 3.12.
- `logs/`, `state/`: never touched by a redeploy.

## Digital Valet

Digital Valet's `valet.ps1` runs `~/apps/yt-curator/yt-curator` right after okf-indexer, on weekdays at 05:00. A nonzero exit code is logged as a warning in the valet log. Weekend gaps are fine: anything added since a playlist's last successful run counts as new.

## Tests

```sh
uv run pytest
```

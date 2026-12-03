# yt-curator — Specification

A non-interactive Python CLI that keeps Jake's YouTube work-music playlists tidy. It runs once a day as a Digital Valet task.

## Goals

1. **Remove unavailable videos** from each playlist.
2. **Move newly added videos to the top** of each playlist, newest first, so they play first.

Out of scope for v1: reliably detecting members-only or paywalled videos (the YouTube Data API exposes no flag for them). Videos are never re-added.

## Inputs

| Input | Source |
|---|---|
| Playlist list | `playlists.json` from Gather of Clouds (path set in config). An array of `{name, url}`; the playlist ID is the `list` query parameter of `url`. |
| Google OAuth client | Key Vault secrets `googleClientId`, `googleClientSecret` |
| Azure credentials | `~/.env` (path set in config): `GP_CLIENT_ID`, `GP_CLIENT_SECRET`, `GP_TENANT_ID` |
| Refresh token | Key Vault secret `youtube-token-jake-watkins-gmail-com` (default), or a local file. Chosen in config. |

The existing `gmail-token-*` secret can't be reused: Google ties refresh tokens to the scopes they were granted, and that token has Gmail scopes only. This tool needs `https://www.googleapis.com/auth/youtube`.

## Configuration

A TOML file, given with `--config` (default `./config.toml`). See `config.example.toml`.

- `playlists_file`: path to `playlists.json`
- `log_file`: path to the run log (rotated daily, 14 days kept)
- `state_file`: path to the JSON state file (last successful run per playlist)
- `removed_log_file`: path to a JSONL record of every removed video
- `env_file`: path to the `.env` holding the Azure service principal
- `key_vault_url`
- `[token]`: `store = "keyvault" | "file"`, `secret_name`, `file_path`
- `region`: two-letter country code used for region-block checks (default `US`)
- `max_changes_per_run`: safety cap on removals plus moves (default 100)

## Commands

- `yt-curator auth`: the only interactive command. Runs the browser consent flow and saves the refresh token to the configured store. Run once at setup, or again if the token is revoked.
- `yt-curator run [--dry-run]`: the daily job. With `--dry-run` it logs what it would do and changes nothing (state included).

## Behaviour of `run`

For each playlist in `playlists.json`:

1. Read the playlist ID. Skip it with a warning if the authenticated account doesn't own it.
2. Fetch all playlist items. For each video, look up its details with `videos.list`.
3. **Unavailable** means any of:
   - the video isn't returned by `videos.list` (deleted, or private and not ours)
   - the playlist item says "Deleted video" or "Private video"
   - `uploadStatus` is `deleted`, `rejected` or `failed`
   - the video is region-blocked in the configured `region`
4. Remove the unavailable items. Append each one (playlist, video ID, title, channel, reason, timestamp) to the removed log.
5. **New** means a remaining item whose `snippet.publishedAt` (the time it was added to the playlist) is later than this playlist's last successful run. On a playlist's first run, the cutoff is 24 hours ago.
6. If the new items aren't already at the top in newest-first order, move each one to position 0, oldest first. The newest ends up on top.
7. If the playlist finished without errors and the change cap wasn't hit, record the run's start time as its last successful run.

Every change counts toward `max_changes_per_run`. Once the cap is reached, the remaining changes wait for the next run, and that playlist's state isn't advanced.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | All playlists processed |
| 1 | Partial: at least one playlist was skipped or failed, or the change cap was hit |
| 2 | Fatal: bad config, auth failure, or no usable token. Nothing was processed |

## Logging

Logs go to `log_file` and to stderr. The run ends with a one-line summary: removed, moved, skipped and failed counts.

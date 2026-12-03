# Implementation plan

Python package managed with `uv`, in `src/yt_curator/`.

| Step | Module | Verify |
|---|---|---|
| 1 | `pyproject.toml`, `config.example.toml`, `.gitignore` | `uv sync` installs |
| 2 | `config.py`: load and validate TOML, expand `~` | unit tests |
| 3 | `vault.py`: Key Vault client from `.env`, token store (Key Vault or file) | unit test for the file store; manual check against Key Vault |
| 4 | `auth.py`: consent flow, plus building and refreshing credentials from the stored token | `yt-curator auth` run by Jake |
| 5 | `youtube.py`: thin API wrapper (list items, videos lookup, delete, move, owned playlists) | used through fakes in tests |
| 6 | `curator.py`: pure logic (unavailable check, new-item selection, move plan, cap, state) | unit tests with a fake client |
| 7 | `cli.py`: `auth` and `run [--dry-run]`, logging, exit codes | tests plus a dry run against real playlists |
| 8 | `README.md`: setup and Digital Valet integration notes | — |

## Rollout

1. Jake runs `yt-curator auth` once.
2. Do a few `yt-curator run --dry-run` passes and review the log.
3. Run for real, then add to Digital Valet.

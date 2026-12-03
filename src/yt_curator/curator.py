"""Curation logic: find unavailable and new videos, and apply changes within a budget."""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .youtube import PlaylistItem

log = logging.getLogger(__name__)

PLACEHOLDER_TITLES = {"Deleted video", "Private video"}
BAD_UPLOAD_STATUS = {"deleted", "rejected", "failed"}
FIRST_RUN_WINDOW = timedelta(hours=24)


# ---- inputs and state -------------------------------------------------------

def parse_playlist_id(url: str) -> str | None:
    ids = parse_qs(urlparse(url).query).get("list")
    return ids[0] if ids else None


def load_playlists(path: Path) -> list[tuple[str, str | None]]:
    """Return (name, playlist_id) pairs; playlist_id is None if the URL has none."""
    return [(p["name"], parse_playlist_id(p["url"])) for p in json.loads(path.read_text())]


def load_state(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return json.loads(path.read_text()).get("last_run", {})


def save_state(path: Path, last_run: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"last_run": last_run}, indent=2))
    tmp.replace(path)


# ---- decisions --------------------------------------------------------------

def unavailable_reason(item: PlaylistItem, video: dict | None, region: str) -> str | None:
    if item.title in PLACEHOLDER_TITLES:
        return item.title.lower()
    if video is None:
        return "not found (deleted or private)"
    upload = video.get("status", {}).get("uploadStatus")
    if upload in BAD_UPLOAD_STATUS:
        return f"upload status {upload}"
    restriction = video.get("contentDetails", {}).get("regionRestriction", {})
    if region in restriction.get("blocked", []):
        return f"blocked in {region}"
    if "allowed" in restriction and region not in restriction["allowed"]:
        return f"not allowed in {region}"
    return None


def select_new(items: list[PlaylistItem], cutoff: datetime) -> list[PlaylistItem]:
    """New items, newest first (the order they should appear at the top)."""
    return sorted((i for i in items if i.added_at > cutoff), key=lambda i: i.added_at, reverse=True)


def already_on_top(items: list[PlaylistItem], new: list[PlaylistItem]) -> bool:
    return [i.item_id for i in items[: len(new)]] == [i.item_id for i in new]


# ---- execution --------------------------------------------------------------

@dataclass
class Budget:
    remaining: int

    def take(self) -> bool:
        if self.remaining <= 0:
            return False
        self.remaining -= 1
        return True


@dataclass
class RunResult:
    removed: int = 0
    moved: int = 0
    skipped: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    cap_hit: bool = False

    @property
    def exit_code(self) -> int:
        return 1 if (self.skipped or self.failed or self.cap_hit) else 0

    def summary(self) -> str:
        return (
            f"removed={self.removed} moved={self.moved} "
            f"skipped={len(self.skipped)} failed={len(self.failed)} cap_hit={self.cap_hit}"
        )


def curate_playlist(yt, name, playlist_id, cutoff, region, budget, dry_run, removed_log, now):
    """Process one playlist. Returns (removed, moved, complete)."""
    verb = "would " if dry_run else ""
    items = yt.playlist_items(playlist_id)
    details = yt.video_details([i.video_id for i in items])

    removed, keep = 0, []
    for item in items:
        reason = unavailable_reason(item, details.get(item.video_id), region)
        if reason is None:
            keep.append(item)
            continue
        if not budget.take():
            return removed, 0, False
        log.info("[%s] %sremove %s %r (%s)", name, verb, item.video_id, item.title, reason)
        if not dry_run:
            yt.delete_item(item.item_id)
            _record_removal(removed_log, name, playlist_id, item, reason, now)
        removed += 1

    new = select_new(keep, cutoff)
    if not new or already_on_top(keep, new):
        log.info("[%s] %d items, %d new, nothing to move", name, len(keep), len(new))
        return removed, 0, True

    moved = 0
    for item in reversed(new):  # oldest first, so the newest ends on top
        if not budget.take():
            return removed, moved, False
        log.info("[%s] %smove to top %s %r", name, verb, item.video_id, item.title)
        if not dry_run:
            yt.move_to_top(playlist_id, item)
        moved += 1
    return removed, moved, True


def _record_removal(path: Path, name, playlist_id, item: PlaylistItem, reason, now) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps({
            "removed_at": now.isoformat(),
            "playlist": name,
            "playlist_id": playlist_id,
            "video_id": item.video_id,
            "title": item.title,
            "channel": item.channel,
            "added_at": item.added_at.isoformat(),
            "reason": reason,
        }) + "\n")


def run(yt, playlists, state, *, region, max_changes, dry_run, removed_log, now) -> RunResult:
    """Curate every playlist. Updates `state` in place for playlists that completed."""
    result = RunResult()
    budget = Budget(max_changes)
    owned = yt.owned_playlist_ids()

    for name, pid in playlists:
        if not pid:
            log.warning("[%s] no playlist ID in URL; skipping", name)
            result.skipped.append(name)
            continue
        if pid not in owned:
            log.warning("[%s] playlist %s is not owned by this account; skipping", name, pid)
            result.skipped.append(name)
            continue

        last = state.get(pid)
        cutoff = datetime.fromisoformat(last) if last else now - FIRST_RUN_WINDOW
        try:
            removed, moved, complete = curate_playlist(
                yt, name, pid, cutoff, region, budget, dry_run, removed_log, now
            )
        except Exception:
            log.exception("[%s] failed", name)
            result.failed.append(name)
            continue

        result.removed += removed
        result.moved += moved
        if complete:
            state[pid] = now.isoformat()
        else:
            log.warning("[%s] change cap reached; the rest waits for the next run", name)
            result.cap_hit = True
    return result

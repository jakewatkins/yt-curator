import json
from datetime import UTC, datetime, timedelta

import pytest

from yt_curator import curator
from yt_curator.config import ConfigError, load_config
from yt_curator.vault import FileTokenStore
from yt_curator.youtube import PlaylistItem

NOW = datetime(2026, 12, 3, 6, 0, tzinfo=UTC)


def item(n, hours_ago, title=None):
    return PlaylistItem(
        item_id=f"item{n}", video_id=f"vid{n}", title=title or f"Video {n}",
        channel="ch", added_at=NOW - timedelta(hours=hours_ago), position=n,
    )


class FakeYouTube:
    """In-memory playlist that applies deletes and moves like the real API."""

    def __init__(self, playlists, missing=(), details=None, owned=None):
        self.playlists = {pid: list(items) for pid, items in playlists.items()}
        self.missing = set(missing)
        self.details = details or {}
        self.owned = set(playlists) if owned is None else set(owned)
        self.calls = []

    def owned_playlist_ids(self):
        return self.owned

    def playlist_items(self, pid):
        return list(self.playlists[pid])

    def video_details(self, ids):
        return {v: self.details.get(v, {"status": {"uploadStatus": "processed"}})
                for v in ids if v not in self.missing}

    def delete_item(self, item_id):
        self.calls.append(("delete", item_id))
        for items in self.playlists.values():
            items[:] = [i for i in items if i.item_id != item_id]

    def move_to_top(self, pid, it):
        self.calls.append(("move", it.item_id))
        items = self.playlists[pid]
        items.remove(next(i for i in items if i.item_id == it.item_id))
        items.insert(0, it)


def run(yt, state=None, max_changes=100, dry_run=False, tmp_path=None, playlists=None):
    state = {} if state is None else state
    playlists = playlists or [(f"name-{pid}", pid) for pid in yt.playlists]
    return curator.run(
        yt, playlists, state, region="US", max_changes=max_changes, dry_run=dry_run,
        removed_log=tmp_path / "removed.jsonl", now=NOW,
    ), state


def ids(yt, pid="P"):
    return [i.item_id for i in yt.playlists[pid]]


# ---- unavailable detection ---------------------------------------------------

@pytest.mark.parametrize("it,video,expected", [
    (item(1, 100, "Deleted video"), None, "deleted video"),
    (item(1, 100, "Private video"), None, "private video"),
    (item(1, 100), None, "not found (deleted or private)"),
    (item(1, 100), {"status": {"uploadStatus": "rejected"}}, "upload status rejected"),
    (item(1, 100), {"contentDetails": {"regionRestriction": {"blocked": ["US"]}}}, "blocked in US"),
    (item(1, 100), {"contentDetails": {"regionRestriction": {"allowed": ["DE"]}}}, "not allowed in US"),
    (item(1, 100), {"contentDetails": {"regionRestriction": {"allowed": ["US"]}}}, None),
    (item(1, 100), {"status": {"uploadStatus": "processed"}}, None),
])
def test_unavailable_reason(it, video, expected):
    assert curator.unavailable_reason(it, video, "US") == expected


def test_parse_playlist_id():
    assert curator.parse_playlist_id(
        "https://youtube.com/playlist?list=PLHB_JP_ZIUNg&si=PKidvboVmY1_9hJj") == "PLHB_JP_ZIUNg"
    assert curator.parse_playlist_id("https://youtube.com/watch?v=abc") is None


# ---- full runs ---------------------------------------------------------------

def test_removes_unavailable_and_logs_them(tmp_path):
    yt = FakeYouTube({"P": [item(0, 100), item(1, 100), item(2, 100)]}, missing={"vid1"})
    result, _ = run(yt, tmp_path=tmp_path)
    assert ids(yt) == ["item0", "item2"]
    assert result.removed == 1 and result.exit_code == 0
    logged = json.loads((tmp_path / "removed.jsonl").read_text())
    assert logged["video_id"] == "vid1" and logged["playlist_id"] == "P"


def test_moves_new_items_to_top_newest_first(tmp_path):
    # Old items at top; two new ones (added 3h and 1h ago) at the bottom.
    yt = FakeYouTube({"P": [item(0, 100), item(1, 90), item(2, 3), item(3, 1)]})
    result, state = run(yt, tmp_path=tmp_path)
    assert ids(yt) == ["item3", "item2", "item0", "item1"]
    assert result.moved == 2
    assert state["P"] == NOW.isoformat()


def test_no_moves_when_new_items_already_on_top(tmp_path):
    yt = FakeYouTube({"P": [item(3, 1), item(2, 3), item(0, 100)]})
    result, _ = run(yt, tmp_path=tmp_path)
    assert yt.calls == [] and result.moved == 0


def test_cutoff_comes_from_last_successful_run(tmp_path):
    # Item added 30h ago is new if the last run was 48h ago (a missed day).
    yt = FakeYouTube({"P": [item(0, 100), item(1, 30)]})
    run(yt, state={"P": (NOW - timedelta(hours=48)).isoformat()}, tmp_path=tmp_path)
    assert ids(yt) == ["item1", "item0"]


def test_first_run_uses_24h_window(tmp_path):
    yt = FakeYouTube({"P": [item(0, 100), item(1, 30)]})
    run(yt, tmp_path=tmp_path)
    assert yt.calls == []


def test_dry_run_changes_nothing(tmp_path):
    yt = FakeYouTube({"P": [item(0, 100), item(1, 100), item(2, 1)]}, missing={"vid1"})
    result, state = run(yt, dry_run=True, tmp_path=tmp_path)
    assert yt.calls == [] and result.removed == 1 and result.moved == 1
    assert not (tmp_path / "removed.jsonl").exists()


def test_cap_stops_changes_and_holds_state(tmp_path):
    yt = FakeYouTube({"P": [item(0, 100), item(1, 100), item(2, 100)]}, missing={"vid0", "vid1", "vid2"})
    result, state = run(yt, max_changes=2, tmp_path=tmp_path)
    assert result.removed == 2 and result.cap_hit and result.exit_code == 1
    assert "P" not in state


def test_skips_unowned_and_missing_ids(tmp_path):
    yt = FakeYouTube({"P": [item(0, 100)]}, owned=set())
    result, _ = run(yt, tmp_path=tmp_path, playlists=[("a", "P"), ("b", None)])
    assert result.skipped == ["a", "b"] and result.exit_code == 1


def test_one_failing_playlist_does_not_stop_others(tmp_path):
    yt = FakeYouTube({"BAD": [], "P": [item(0, 100), item(1, 1)]})
    yt.playlist_items = lambda pid: (_ for _ in ()).throw(RuntimeError("boom")) if pid == "BAD" \
        else list(yt.playlists[pid])
    result, state = run(yt, tmp_path=tmp_path)
    assert result.failed == ["name-BAD"] and result.moved == 1
    assert "BAD" not in state and "P" in state


# ---- config and token file ---------------------------------------------------

def test_config_loads_example(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(__file__).parent.parent / "config.example.toml")
    assert cfg.token_store == "keyvault" and not str(cfg.log_file).startswith("~")


def test_config_rejects_bad_store(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('playlists_file="a"\nlog_file="b"\nstate_file="c"\nremoved_log_file="d"\n'
                 'env_file="e"\n[token]\nstore="s3"\n')
    with pytest.raises(ConfigError):
        load_config(p)


def test_file_token_store_roundtrip(tmp_path):
    store = FileTokenStore(tmp_path / "sub" / "t.json")
    assert store.load() is None
    store.save({"refresh_token": "abc"})
    assert store.load() == {"refresh_token": "abc"}
    assert (tmp_path / "sub" / "t.json").stat().st_mode & 0o777 == 0o600

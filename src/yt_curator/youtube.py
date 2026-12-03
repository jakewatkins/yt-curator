"""Thin wrapper over the YouTube Data API v3."""

from dataclasses import dataclass
from datetime import datetime

from googleapiclient.discovery import build


@dataclass(frozen=True)
class PlaylistItem:
    item_id: str
    video_id: str
    title: str
    channel: str
    added_at: datetime
    position: int


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class YouTube:
    def __init__(self, credentials):
        self._api = build("youtube", "v3", credentials=credentials, cache_discovery=False)

    def owned_playlist_ids(self) -> set[str]:
        ids, token = set(), None
        while True:
            resp = self._api.playlists().list(
                part="id", mine=True, maxResults=50, pageToken=token
            ).execute()
            ids.update(p["id"] for p in resp.get("items", []))
            token = resp.get("nextPageToken")
            if not token:
                return ids

    def playlist_items(self, playlist_id: str) -> list[PlaylistItem]:
        items, token = [], None
        while True:
            resp = self._api.playlistItems().list(
                part="snippet", playlistId=playlist_id, maxResults=50, pageToken=token
            ).execute()
            for it in resp.get("items", []):
                s = it["snippet"]
                items.append(
                    PlaylistItem(
                        item_id=it["id"],
                        video_id=s["resourceId"]["videoId"],
                        title=s.get("title", ""),
                        channel=s.get("videoOwnerChannelTitle", ""),
                        added_at=_parse_time(s["publishedAt"]),
                        position=s.get("position", len(items)),
                    )
                )
            token = resp.get("nextPageToken")
            if not token:
                return sorted(items, key=lambda i: i.position)

    def video_details(self, video_ids: list[str]) -> dict[str, dict]:
        """Map video ID -> video resource (status, contentDetails). Missing IDs are unavailable."""
        found = {}
        for start in range(0, len(video_ids), 50):
            batch = video_ids[start : start + 50]
            resp = self._api.videos().list(
                part="status,contentDetails", id=",".join(batch), maxResults=50
            ).execute()
            for v in resp.get("items", []):
                found[v["id"]] = v
        return found

    def delete_item(self, item_id: str) -> None:
        self._api.playlistItems().delete(id=item_id).execute()

    def move_to_top(self, playlist_id: str, item: PlaylistItem) -> None:
        self._api.playlistItems().update(
            part="snippet",
            body={
                "id": item.item_id,
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": item.video_id},
                    "position": 0,
                },
            },
        ).execute()

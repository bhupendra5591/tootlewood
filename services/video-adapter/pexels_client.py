"""Thin client for the Pexels video search API (architecture.md §4.4 —
royalty-free stock footage, free tier, no cash cost). Real HTTP calls, no
paid dependency — just needs a free PEXELS_API_KEY from the user."""

from typing import Optional, TypedDict

import requests

PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"
REQUEST_TIMEOUT_SECONDS = 10


class PexelsClip(TypedDict):
    video_url: str
    width: int
    height: int
    duration_seconds: int


class PexelsClient:
    def __init__(self, api_key: str):
        self._api_key = api_key

    def search_best_clip(self, query: str, min_duration_seconds: int = 1) -> Optional[PexelsClip]:
        """Returns the highest-resolution clip file from the top search result
        that meets the minimum duration, or None if nothing qualifies."""
        response = requests.get(
            PEXELS_SEARCH_URL,
            headers={"Authorization": self._api_key},
            params={"query": query, "per_page": 5},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        videos = response.json().get("videos", [])

        for video in videos:
            if video.get("duration", 0) < min_duration_seconds:
                continue
            files = sorted(video.get("video_files", []), key=lambda f: f.get("width", 0), reverse=True)
            if not files:
                continue
            best_file = files[0]
            return PexelsClip(
                video_url=best_file["link"],
                width=best_file.get("width", 0),
                height=best_file.get("height", 0),
                duration_seconds=video["duration"],
            )

        return None

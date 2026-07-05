"""MVP default VideoAdapter (architecture.md §4.4): search Pexels for a clip
matching the scene description instead of generating pixels. quality_score is
resolution-derived so a poor/missing match naturally routes through the
orchestrator's existing QUALITY_CHECK -> RENDER_FALLBACK gate rather than
shipping a bad result silently.

NOT implemented yet: multi-scene concatenation into one final video file and
the storyboard-frame image for RENDER_FALLBACK (architecture.md §4.4) — both
are needed before spec.md §5's "produces a complete, playable video end-to-end"
acceptance criterion is fully met. This adapter currently returns one clip URL
per scene.
"""

from interface import GeneratedAsset, VideoGenSpec
from pexels_client import PexelsClient

HIGH_RES_QUALITY_SCORE = 0.8
LOW_RES_QUALITY_SCORE = 0.4
NO_MATCH_QUALITY_SCORE = 0.0
HIGH_RES_WIDTH_THRESHOLD = 1280


class StockAssemblyAdapter:
    def __init__(self, pexels_api_key: str):
        self._client = PexelsClient(pexels_api_key)

    def generate(self, spec: VideoGenSpec) -> GeneratedAsset:
        clip = self._client.search_best_clip(spec["description"], min_duration_seconds=spec["duration_seconds"])

        if clip is None:
            return {
                "scene_order": spec["scene_order"],
                "asset_url": "",
                "quality_score": NO_MATCH_QUALITY_SCORE,
                "render_source": "stock_assembly",
            }

        quality_score = HIGH_RES_QUALITY_SCORE if clip["width"] >= HIGH_RES_WIDTH_THRESHOLD else LOW_RES_QUALITY_SCORE
        return {
            "scene_order": spec["scene_order"],
            "asset_url": clip["video_url"],
            "quality_score": quality_score,
            "render_source": "stock_assembly",
        }

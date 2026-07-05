"""Real HTTP call to Pexels isn't exercised here (no live key in CI) — these
mock the response shape documented at https://www.pexels.com/api/documentation/#videos-search
and verify our parsing/selection logic and the quality-score-driven fallback
routing (architecture.md §4.4)."""

from unittest.mock import MagicMock, patch

from pexels_client import PexelsClient
from stock_assembly_adapter import HIGH_RES_QUALITY_SCORE, LOW_RES_QUALITY_SCORE, NO_MATCH_QUALITY_SCORE, StockAssemblyAdapter

SAMPLE_SPEC = {
    "scene_order": 0,
    "description": "a fox in a meadow",
    "duration_seconds": 5,
    "aspect_ratio": "16:9",
    "style_tags": [],
    "camera_direction": "static",
}


def _mock_pexels_response(videos: list[dict]):
    mock_response = MagicMock()
    mock_response.json.return_value = {"videos": videos}
    mock_response.raise_for_status.return_value = None
    return mock_response


def test_search_best_clip_picks_highest_resolution_file():
    videos = [
        {
            "duration": 10,
            "video_files": [
                {"link": "low.mp4", "width": 640, "height": 360},
                {"link": "high.mp4", "width": 1920, "height": 1080},
            ],
        }
    ]
    with patch("pexels_client.requests.get", return_value=_mock_pexels_response(videos)):
        clip = PexelsClient("fake-key").search_best_clip("fox")

    assert clip["video_url"] == "high.mp4"
    assert clip["width"] == 1920


def test_search_best_clip_skips_videos_shorter_than_minimum():
    videos = [
        {"duration": 2, "video_files": [{"link": "short.mp4", "width": 1920, "height": 1080}]},
        {"duration": 10, "video_files": [{"link": "long.mp4", "width": 1920, "height": 1080}]},
    ]
    with patch("pexels_client.requests.get", return_value=_mock_pexels_response(videos)):
        clip = PexelsClient("fake-key").search_best_clip("fox", min_duration_seconds=5)

    assert clip["video_url"] == "long.mp4"


def test_search_best_clip_returns_none_when_nothing_qualifies():
    with patch("pexels_client.requests.get", return_value=_mock_pexels_response([])):
        clip = PexelsClient("fake-key").search_best_clip("fox")

    assert clip is None


def test_adapter_assigns_high_quality_score_for_hd_clip():
    with patch("pexels_client.requests.get", return_value=_mock_pexels_response([
        {"duration": 10, "video_files": [{"link": "hd.mp4", "width": 1920, "height": 1080}]}
    ])):
        asset = StockAssemblyAdapter("fake-key").generate(SAMPLE_SPEC)

    assert asset["quality_score"] == HIGH_RES_QUALITY_SCORE
    assert asset["asset_url"] == "hd.mp4"


def test_adapter_assigns_low_quality_score_for_low_res_clip():
    with patch("pexels_client.requests.get", return_value=_mock_pexels_response([
        {"duration": 10, "video_files": [{"link": "sd.mp4", "width": 640, "height": 360}]}
    ])):
        asset = StockAssemblyAdapter("fake-key").generate(SAMPLE_SPEC)

    assert asset["quality_score"] == LOW_RES_QUALITY_SCORE


def test_adapter_assigns_zero_quality_score_when_no_match_found():
    with patch("pexels_client.requests.get", return_value=_mock_pexels_response([])):
        asset = StockAssemblyAdapter("fake-key").generate(SAMPLE_SPEC)

    assert asset["quality_score"] == NO_MATCH_QUALITY_SCORE
    assert asset["asset_url"] == ""

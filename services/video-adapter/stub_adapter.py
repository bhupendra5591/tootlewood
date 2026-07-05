"""Placeholder VideoAdapter used until the stock-assembly adapter (Pexels/
Pixabay, architecture.md §4.4) is wired up. Always returns a fixed
above-threshold quality_score so the pipeline can run end-to-end today."""

from interface import GeneratedAsset, VideoGenSpec

STUB_QUALITY_SCORE = 0.8


class StubAdapter:
    def generate(self, spec: VideoGenSpec) -> GeneratedAsset:
        return {
            "scene_order": spec["scene_order"],
            "asset_url": f"stub://scene-{spec['scene_order']}",
            "quality_score": STUB_QUALITY_SCORE,
            "render_source": "stock_assembly",
        }

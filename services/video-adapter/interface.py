"""Provider abstraction (architecture.md §2, §4.4). Every adapter implementation
takes a VideoGenSpec (from scene_planner_agent's output) and returns an asset
record — this is the seam that lets the MVP stock-assembly adapter be swapped
for a local-diffusion or Blender adapter later without touching the orchestrator.
"""

from typing import Protocol, TypedDict


class VideoGenSpec(TypedDict):
    scene_order: int
    description: str
    duration_seconds: int
    aspect_ratio: str
    style_tags: list[str]
    camera_direction: str


class GeneratedAsset(TypedDict):
    scene_order: int
    asset_url: str
    quality_score: float
    render_source: str  # 'stock_assembly' | 'local_diffusion' | 'blender' | 'storyboard_fallback'


class VideoAdapter(Protocol):
    def generate(self, spec: VideoGenSpec) -> GeneratedAsset: ...

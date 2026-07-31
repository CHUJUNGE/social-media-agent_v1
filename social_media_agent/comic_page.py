from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from social_media_agent.site_packages import ensure_user_site

ensure_user_site()

from PIL import Image, ImageDraw


@dataclass(frozen=True)
class CompositePage:
    output_path: Path
    background_rgb: tuple[int, int, int]
    size: tuple[int, int]


def compose_two_panel_page(
    panel_1_path: Path,
    panel_2_path: Path,
    output_path: Path,
    target_width: int = 1440,
    margin: int = 96,
    gutter: int = 56,
    background_rgb: tuple[int, int, int] | None = None,
) -> CompositePage:
    panel_1 = _open_rgb(panel_1_path)
    panel_2 = _open_rgb(panel_2_path)
    background = background_rgb or sample_paper_background(panel_1)

    content_width = target_width - margin * 2
    panel_1 = _resize_to_width(panel_1, content_width)
    panel_2 = _resize_to_width(panel_2, content_width)

    height = margin + panel_1.height + gutter + panel_2.height + margin
    page = Image.new("RGB", (target_width, height), background)
    page.paste(panel_1, (margin, margin))
    page.paste(panel_2, (margin, margin + panel_1.height + gutter))

    # A faint divider keeps the two story beats readable without turning the page into a grid.
    draw = ImageDraw.Draw(page)
    divider_y = margin + panel_1.height + gutter // 2
    divider_color = tuple(max(0, channel - 18) for channel in background)
    draw.line((margin, divider_y, target_width - margin, divider_y), fill=divider_color, width=1)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    page.save(output_path, format="PNG", compress_level=6)
    return CompositePage(output_path=output_path, background_rgb=background, size=page.size)


def sample_paper_background(image: Image.Image) -> tuple[int, int, int]:
    rgb = image.convert("RGB")
    width, height = rgb.size
    points = [
        (12, 12),
        (width - 13, 12),
        (12, height - 13),
        (width - 13, height - 13),
        (width // 2, 12),
    ]
    samples = [
        rgb.getpixel((max(0, min(width - 1, x)), max(0, min(height - 1, y))))
        for x, y in points
    ]
    return tuple(round(sum(sample[index] for sample in samples) / len(samples)) for index in range(3))


def _resize_to_width(image: Image.Image, width: int) -> Image.Image:
    if image.width == width:
        return image
    height = round(image.height * (width / image.width))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def _open_rgb(path: Path) -> Image.Image:
    with Image.open(path) as image:
        image.load()
        return image.convert("RGB").copy()

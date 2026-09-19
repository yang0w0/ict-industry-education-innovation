from pathlib import Path
import os
import sys


def absolute_path(raw_path: str, label: str) -> Path:
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        raise ValueError(f"{label} must be an absolute path")
    return candidate.resolve()


default_project_root = Path(__file__).resolve().parents[2]
project_root = absolute_path(
    os.environ.get("MAAS_GATEWAY_PROJECT_ROOT", str(default_project_root)),
    "MAAS_GATEWAY_PROJECT_ROOT",
)
default_artifacts_root = project_root / "tmp"
artifacts_root = absolute_path(
    os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT", str(default_artifacts_root)),
    "MAAS_GATEWAY_ARTIFACTS_ROOT",
)
root = (
    absolute_path(sys.argv[1], "input directory")
    if len(sys.argv) > 1
    else artifacts_root / "docx_render"
)
if not root.exists() or not root.is_dir():
    raise FileNotFoundError(f"contact-sheet input directory does not exist: {root}")

from PIL import Image, ImageDraw

pages = sorted(root.glob("page-*.png"))
if not pages:
    raise FileNotFoundError(f"no rendered page images found in: {root}")
for group_index in range(0, len(pages), 4):
    group = pages[group_index:group_index + 4]
    thumbs = []
    for p in group:
        img = Image.open(p).convert("RGB")
        img.thumbnail((1000, 1414))
        canvas = Image.new("RGB", (1040, 1490), "white")
        canvas.paste(img, ((1040 - img.width) // 2, 45))
        draw = ImageDraw.Draw(canvas)
        draw.text((20, 15), p.stem, fill="black")
        thumbs.append(canvas)
    sheet = Image.new("RGB", (2080, 2980), "#cccccc")
    for idx, img in enumerate(thumbs):
        sheet.paste(img, ((idx % 2) * 1040, (idx // 2) * 1490))
    sheet.save(root / f"sheet-{group_index // 4 + 1}.jpg", quality=90)

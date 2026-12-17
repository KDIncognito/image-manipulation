"""Simulate inkjet printing artifacts for images.

Usage:
    python3 main.py ./input-images ./output-images

The pipeline models:
    RGB -> CMYK gamut limitation
    angled CMYK halftone screening
    per-ink registration offset
    Gaussian ink bleed
    paper grain texture

All output files are written as JPEG images.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

SUPPORTED_EXTENSIONS = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
INK_CHANNELS = ("cyan", "magenta", "yellow", "black")
SCREEN_ANGLES = (15.0, 75.0, 0.0, 45.0)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Simulate an inkjet-printed version of every image in a directory."
    )
    parser.add_argument("input_dir", type=Path, help="Directory containing source images")
    parser.add_argument("output_dir", type=Path, help="Directory for simulated print JPEGs")
    parser.add_argument("--seed", type=int, default=42, help="Reproducible simulation seed")
    parser.add_argument(
        "--dot-size",
        type=float,
        default=5.0,
        help="Halftone cell size in pixels; larger values make more visible dots (default: 5)",
    )
    parser.add_argument(
        "--registration",
        type=int,
        default=1,
        help="Maximum ink-layer registration offset in pixels (default: 1)",
    )
    parser.add_argument(
        "--bleed",
        type=float,
        default=0.45,
        help="Gaussian ink-bleed strength in pixels (default: 0.45)",
    )
    parser.add_argument(
        "--grain",
        type=float,
        default=0.035,
        help="Paper-grain intensity from 0 to 1 (default: 0.035)",
    )
    parser.add_argument("--quality", type=int, default=95, help="JPEG quality (default: 95)")
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    if not args.input_dir.is_dir():
        raise SystemExit(f"Input directory does not exist: {args.input_dir}")
    if args.input_dir.resolve() == args.output_dir.resolve():
        raise SystemExit("Input and output directories must be different")
    if args.dot_size < 2:
        raise SystemExit("--dot-size must be at least 2")
    if args.registration < 0:
        raise SystemExit("--registration cannot be negative")
    if args.bleed < 0:
        raise SystemExit("--bleed cannot be negative")
    if not 0 <= args.grain <= 1:
        raise SystemExit("--grain must be between 0 and 1")
    if not 1 <= args.quality <= 100:
        raise SystemExit("--quality must be between 1 and 100")


def image_paths(input_dir: Path) -> Iterable[Path]:
    for path in sorted(input_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield path


def load_rgb(source: Path) -> tuple[np.ndarray, np.ndarray | None]:
    with Image.open(source) as image:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    rgb = rgba[..., :3].copy()
    alpha = rgba[..., 3].copy() if np.any(rgba[..., 3] < 255) else None
    return rgb, alpha


def rgb_to_cmyk(rgb: np.ndarray) -> np.ndarray:
    """Use Pillow's ICC-independent RGB-to-CMYK conversion as a practical gamut model."""
    cmyk = np.asarray(Image.fromarray(rgb, mode="RGB").convert("CMYK"), dtype=np.float32)
    return cmyk / 255.0


def rotated_screen(height: int, width: int, angle: float, dot_size: float) -> np.ndarray:
    """Create a rotated periodic screen threshold matrix in the range 0..1."""
    yy, xx = np.indices((height, width), dtype=np.float32)
    radians = np.deg2rad(angle)
    rotated_x = xx * np.cos(radians) + yy * np.sin(radians)
    rotated_y = -xx * np.sin(radians) + yy * np.cos(radians)
    cell_x = np.mod(rotated_x, dot_size) / dot_size
    cell_y = np.mod(rotated_y, dot_size) / dot_size
    distance = np.sqrt((cell_x - 0.5) ** 2 + (cell_y - 0.5) ** 2) / 0.7072
    # A circular dot grows as ink coverage increases.
    return np.clip(distance, 0.0, 1.0)


def halftone_channel(channel: np.ndarray, angle: float, dot_size: float) -> np.ndarray:
    """Convert continuous ink coverage to a variable-area dot pattern."""
    threshold = rotated_screen(channel.shape[0], channel.shape[1], angle, dot_size)
    # Slightly preserve continuous coverage so the result does not become harsh binary noise.
    dots = np.where(channel >= threshold, channel, channel * 0.22)
    return np.clip(dots, 0.0, 1.0).astype(np.float32)


def apply_registration_offset(channel: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Shift one ink layer without wrapping pixels around the opposite edge."""
    height, width = channel.shape
    shifted = np.zeros_like(channel)
    source_x0 = max(0, -dx)
    source_x1 = min(width, width - dx) if dx >= 0 else width
    source_y0 = max(0, -dy)
    source_y1 = min(height, height - dy) if dy >= 0 else height
    target_x0 = max(0, dx)
    target_x1 = target_x0 + max(0, source_x1 - source_x0)
    target_y0 = max(0, dy)
    target_y1 = target_y0 + max(0, source_y1 - source_y0)
    if target_x1 > target_x0 and target_y1 > target_y0:
        shifted[target_y0:target_y1, target_x0:target_x1] = channel[source_y0:source_y1, source_x0:source_x1]
    return shifted


def cmyk_to_rgb(cmyk: np.ndarray) -> np.ndarray:
    values = np.clip(cmyk * 255.0, 0, 255).astype(np.uint8)
    return np.asarray(Image.fromarray(values, mode="CMYK").convert("RGB"), dtype=np.uint8)


def add_paper_grain(rgb: np.ndarray, intensity: float, rng: np.random.Generator) -> np.ndarray:
    if intensity == 0:
        return rgb
    height, width, _ = rgb.shape
    # Low-frequency variation resembles uneven paper fibers better than white noise alone.
    grain = rng.normal(0.0, intensity, size=(height, width)).astype(np.float32)
    grain = gaussian_filter(grain, sigma=0.65)
    grain -= grain.mean()
    result = rgb.astype(np.float32) / 255.0
    result *= 1.0 + grain[..., None]
    return np.clip(result * 255.0, 0, 255).astype(np.uint8)


def simulate_print(
    source: Path,
    destination: Path,
    seed: int,
    dot_size: float,
    registration: int,
    bleed: float,
    grain: float,
    quality: int,
) -> None:
    rgb, alpha = load_rgb(source)
    height, width, _ = rgb.shape
    cmyk = rgb_to_cmyk(rgb)

    # Screen each ink separately with traditional CMYK angles.
    for index, angle in enumerate(SCREEN_ANGLES):
        cmyk[..., index] = halftone_channel(cmyk[..., index], angle, dot_size)

    # Offset ink layers independently to simulate print-head/paper registration error.
    rng = random.Random(seed)
    for index in range(4):
        dx = rng.randint(-registration, registration)
        dy = rng.randint(-registration, registration)
        cmyk[..., index] = apply_registration_offset(cmyk[..., index], dx, dy)

    # Ink spreads into paper fibers after deposition.
    if bleed > 0:
        for index in range(4):
            cmyk[..., index] = gaussian_filter(cmyk[..., index], sigma=bleed)
    printed_rgb = cmyk_to_rgb(np.clip(cmyk, 0.0, 1.0))

    if alpha is not None:
        paper = np.full_like(printed_rgb, 255)
        alpha_ratio = alpha.astype(np.float32)[..., None] / 255.0
        printed_rgb = np.round(printed_rgb * alpha_ratio + paper * (1.0 - alpha_ratio)).astype(np.uint8)

    printed_rgb = add_paper_grain(printed_rgb, grain, np.random.default_rng(seed))
    destination.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(printed_rgb, mode="RGB").save(
        destination, format="JPEG", quality=quality, optimize=True
    )


def main() -> None:
    args = parse_args()
    validate_args(args)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    paths = list(image_paths(args.input_dir))
    if not paths:
        raise SystemExit(f"No supported images found in {args.input_dir}")

    for source in paths:
        relative = source.relative_to(args.input_dir)
        destination = (args.output_dir / relative).with_suffix(".jpeg")
        simulate_print(
            source,
            destination,
            args.seed,
            args.dot_size,
            args.registration,
            args.bleed,
            args.grain,
            args.quality,
        )
        print(f"Printed simulation: {source} -> {destination}")
    print(f"Completed {len(paths)} image(s).")


if __name__ == "__main__":
    main()

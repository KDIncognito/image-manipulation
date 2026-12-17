# App Store Studio

A Tauri desktop application for preparing App Store screenshots and testing 2D layer depth.

## Supported desktop targets

- Windows x64
- Intel macOS

The application uses Tauri native dialogs and filesystem drag-and-drop. It is not intended to run as a standalone browser application.

## Features

- App Store Screenshot Resizer mode
- 2D Layer Depth Tester mode
- Native Browse Files dialog
- Native operating-system drag-and-drop image loading
- Multiple image layers with ordering and deletion
- Layer opacity and horizontal/vertical flips
- Layer spacing, viewport zoom, and 3D rotation controls
- Device export presets
- Text overlays with selectable fonts, size, and color
- Rounded-corner preview and export
- PNG and JPEG export

## Export guarantees

Exports are rendered at the selected device dimensions. The Rust/Tauri export command composites all output onto opaque `#111827` before encoding, so exported images do not contain transparency.

PNG exports are encoded as RGB-only PNG files with no alpha channel. JPEG exports are encoded as JPEG files and therefore also cannot contain transparency.

## Development

Install dependencies and start the Tauri development application:

```sh
npm install
npm run tauri dev
```

The frontend is built with Vite as part of Tauri's development and production workflows:

```sh
npm run build
npm run tauri build
```

Rust checks can be run from the repository root with:

```sh
cargo check --manifest-path src-tauri/Cargo.toml
```

## Inkjet print simulation script

The standalone `main.py` script simulates an inkjet print workflow. It applies an RGB-to-CMYK gamut limitation, angled CMYK halftone screening, independent ink-layer registration offsets, Gaussian ink bleed, and low-frequency paper grain. Every output is saved as a `.jpeg` file; transparent source images are composited onto white paper.

Install the Python dependencies:

```sh
python -m pip install -r requirements.txt
```

Run it with an input and output directory:

```sh
python main.py ./input-images ./output-images
```

All supported source formats are converted to `.jpeg`, including PNG, WebP, TIFF, BMP, GIF, and existing JPEG files.

Optional controls:

- `--dot-size 5` controls halftone dot-cell size in pixels.
- `--registration 1` controls the maximum independent CMYK layer offset in pixels.
- `--bleed 0.45` controls Gaussian ink spread.
- `--grain 0.035` controls paper texture intensity from `0` to `1`.
- `--quality 95` controls JPEG output quality.
- `--seed 42` makes registration and grain reproducible.

Example:

```sh
python3 main.py ./input-images ./output-images \
  --dot-size 5 \
  --registration 1 \
  --bleed 0.45 \
  --grain 0.035 \
  --seed 42
```

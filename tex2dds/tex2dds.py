#!/usr/bin/env python3
"""
tex2dds.py
Pete Willard
November 10, 2025

Convert PNG / BMP / TGA → DDS (DXT3 / BC2_UNORM by default) using texconv.exe.

Behavior:
- Supported inputs: .png, .bmp, .tga  (case-insensitive)
- Output:
    - Default: BC2_UNORM  (DXT3, no sRGB flag; matches classic game expectations)
    - With --srgb: BC2_UNORM_SRGB
- Always generates full mipmap chain (-m 0)
- Recursively scans folders
- Overwrites existing DDS (-y)
- Skips invalid images (with a warning)
- Compact summary at the end

Requirements:
- Windows
- texconv.exe:
    - in same folder as this script/EXE, or
    - on PATH, or
    - specified via --texconv
- Optional: Pillow 
"""

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Optional

try:
    from PIL import Image  # type: ignore
except Exception:
    Image = None


SUPPORTED_EXTS = {".png", ".bmp", ".tga"}

# This program depends on the texconv.exe utility from the DirectX SDK.
def find_texconv(explicit: Optional[str] = None) -> str:
    """Locate texconv.exe."""
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return str(p)
        print(f"[ERROR] texconv not found at: {explicit}")
        sys.exit(1)

    local = Path("texconv.exe")
    if local.is_file():
        return str(local)

    # Fallback: assume in PATH
    return "texconv.exe"


def is_supported_texture(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in SUPPORTED_EXTS


def validate_image(path: Path) -> bool:
    """Light check using Pillow if available; otherwise trust texconv."""
    if Image is None:
        return True
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        print(f"[WARN] Skipping invalid image: {path}")
        return False


def iter_textures(source: Path) -> Iterable[Path]:
    """Yield all supported textures from file or folder."""
    if source.is_file():
        if is_supported_texture(source):
            yield source
        else:
            print(f"[ERROR] Unsupported file type: {source}")
            sys.exit(1)
    elif source.is_dir():
        for p in sorted(source.rglob("*")):
            if is_supported_texture(p):
                yield p
    else:
        print(f"[ERROR] Path not found: {source}")
        sys.exit(1)


def run_texconv(texconv: str, src: Path, out_dir: Path, dds_format: str) -> bool:
    """
    Run texconv for one texture → DXT3 (BC2) with mipmaps.
    Returns True on success.
    If you want to change default behavior, modify this stuff.
    """
    args = [
        texconv,
        "-nologo",
        "-f", dds_format,
        "-m", "0",          # full mip chain
        "-y",               # overwrite
        "-ft", "DDS",
        "-o", str(out_dir),
        str(src),
    ]

    result = subprocess.run(args, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"[ERROR] {src.name}: texconv failed")
        if result.stdout.strip():
            print("  STDOUT:", result.stdout.strip())
        if result.stderr.strip():
            print("  STDERR:", result.stderr.strip())
        return False

    return True


def convert_all(source: Path, out_dir: Path, texconv_path: str, use_srgb: bool) -> None:
    textures: List[Path] = list(iter_textures(source))
    if not textures:
        print("[INFO] No PNG/BMP/TGA files found.")
        return
    # I honestly don't know if we need to work with SRGB or not.
    dds_format = "BC2_UNORM_SRGB" if use_srgb else "BC2_UNORM"

    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Found {len(textures)} texture file(s).")
    print(f"[INFO] Output directory: {out_dir}")
    print(f"[INFO] Format: {dds_format} (DXT3) with mipmaps")
    print("===============================================")

    ok = 0
    fail = 0

    for tex in textures:
        if not validate_image(tex):
            fail += 1
            continue

        if run_texconv(texconv_path, tex, out_dir, dds_format):
            ok += 1
        else:
            fail += 1

    print("===============================================")
    if fail:
        print(f"[INFO] Done. {ok}/{len(textures)} converted successfully, {fail} failed.")
    else:
        print(f"[INFO] Done. {ok}/{len(textures)} converted successfully.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert PNG/BMP/TGA → DDS  using texconv.exe",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "source",
        help="Input file or folder. Folders are scanned recursively.",
    )
    parser.add_argument(
        "-o", "--out",
        default=None,
        help="Output folder for DDS files (default: same as source location).",
    )
    parser.add_argument(
        "--texconv",
        default=None,
        help="Path to texconv.exe (if not in PATH / current folder).",
    )
    parser.add_argument(
        "--srgb",
        action="store_true",
        help="Use BC2_UNORM_SRGB instead of BC2_UNORM.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    src = Path(args.source)
    out_dir = Path(args.out) if args.out else (src.parent if src.is_file() else src)

    texconv_path = find_texconv(args.texconv)

    # Fast fail if texconv missing
    try:
        subprocess.run(
            [texconv_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        print(
            "[ERROR] texconv.exe not found.\n"
            "Place it next to this script/EXE, add it to PATH,\n"
            "or use --texconv to specify the full path."
        )
        sys.exit(1)

    convert_all(src, out_dir, texconv_path, use_srgb=args.srgb)


if __name__ == "__main__":
    main()

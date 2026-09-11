#!/usr/bin/env python3
"""
png2dds.py
Pete Willard
March 2026

PNG -> DDS converter for MSTS / Open Rails texture workflows.

- Converts one PNG or all PNGs in a folder.
- Uses ImageMagick to write DDS files.
- Selects DXT1 for images without alpha and DXT5 for images with alpha.
- Preserves relative paths for recursive folder conversion.
- Replaces existing DDS outputs safely with numbered backups.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ALPHA_WITHOUT_TRANSPARENCY = {"undefined", "opaque", "false", "off"}


def next_backup_path(path: Path) -> Path:
    backup = path.with_name(path.name + ".bak")
    if not backup.exists():
        return backup

    index = 1
    while True:
        candidate = path.with_name(f"{path.name}.bak.{index}")
        if not candidate.exists():
            return candidate
        index += 1


def require_magick() -> str:
    magick = shutil.which("magick")
    if magick is None:
        raise RuntimeError("ImageMagick not found in PATH. Install ImageMagick 7.x and ensure magick.exe is available.")
    return magick


def png_has_alpha(magick: str, path: Path) -> bool:
    result = subprocess.run(
        [magick, "identify", "-format", "%A", str(path)],
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"ImageMagick could not inspect '{path}': {details}")
    return result.stdout.strip().lower() not in ALPHA_WITHOUT_TRANSPARENCY


def fsync_file(path: Path) -> None:
    with path.open("r+b") as f:
        os.fsync(f.fileno())


def convert_one(magick: str, src: Path, dst: Path) -> bool:
    tmp_path: Path | None = None
    backup: Path | None = None

    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        compression = "dxt5" if png_has_alpha(magick, src) else "dxt1"
        fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.stem}.", suffix=".tmp.dds", dir=dst.parent)
        os.close(fd)
        tmp_path = Path(tmp_name)
        tmp_path.unlink(missing_ok=True)

        print(f"   Compression: {compression}")
        result = subprocess.run(
            [
                magick,
                str(src),
                "-define",
                f"dds:compression={compression}",
                "-define",
                "dds:mipmaps=0",
                str(tmp_path),
            ],
            text=True,
            capture_output=True,
        )
        if result.returncode != 0 or not tmp_path.exists():
            details = (result.stderr or result.stdout or "ImageMagick failed to create DDS output.").strip()
            raise RuntimeError(details)

        fsync_file(tmp_path)
        if dst.exists():
            backup = next_backup_path(dst)
            os.replace(dst, backup)
        os.replace(tmp_path, dst)

        if backup:
            print(f"   Backup: {backup}")
        print("   SUCCESS")
        return True
    except Exception as exc:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        if backup and backup.exists() and not dst.exists():
            os.replace(backup, dst)
        print(f"   ERROR: {exc}")
        return False


def collect_pngs(source: Path, recursive: bool) -> list[Path]:
    if source.is_file():
        if source.suffix.lower() != ".png":
            raise ValueError(f"Source file is not a PNG: {source}")
        return [source]

    if not source.is_dir():
        raise FileNotFoundError(f"Source not found: {source}")

    if recursive:
        return sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".png")
    return sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() == ".png")


def output_path_for(source: Path, file: Path, destination: Path, recursive: bool) -> Path:
    destination_is_file = destination.suffix.lower() == ".dds"
    if source.is_file():
        return destination if destination_is_file else destination / f"{file.stem}.dds"

    if destination_is_file:
        raise ValueError("Destination must be a folder when Source is a folder.")

    if recursive:
        rel_dir = file.parent.relative_to(source)
        return destination / rel_dir / f"{file.stem}.dds"
    return destination / f"{file.stem}.dds"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert PNG textures to DDS using ImageMagick, with automatic DXT1/DXT5 selection.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("source_arg", nargs="?", help="PNG file or folder to process.")
    parser.add_argument("-s", "--source", dest="source_opt", help="PNG file or folder to process.")
    parser.add_argument("-d", "--destination", "-o", "--out", default="dds", help="DDS output file for one PNG, or output folder.")
    parser.add_argument("-r", "--recursive", action="store_true", help="Process PNG files below Source recursively.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    source_text = args.source_opt or args.source_arg or "."
    source = Path(source_text)
    destination = Path(args.destination)

    print()
    print("PNG -> DDS Texture Converter (Auto DXT)")
    print("---------------------------------------")

    try:
        magick = require_magick()
        files = collect_pngs(source, args.recursive)
        outputs = [output_path_for(source, file, destination, args.recursive) for file in files]
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    if len(outputs) != len(set(p.resolve() for p in outputs)):
        print("ERROR: Multiple inputs resolve to the same DDS output. Use --recursive with a folder destination that preserves relative paths.")
        return 1

    total = len(files)
    errors = 0
    print(f"Found {total} PNG files")
    print()

    for count, (file, output) in enumerate(zip(files, outputs), start=1):
        print(f"[{count}/{total}] {file}")
        if not convert_one(magick, file, output):
            errors += 1

    print()
    print("Conversion Complete")
    print("-------------------")
    print(f"Total Files : {total}")
    print(f"Errors      : {errors}")
    print()

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

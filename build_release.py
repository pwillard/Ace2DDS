#!/usr/bin/env python3
"""
Build the ACE2DDS Windows release package.

The script rebuilds both Python command-line tools with PyInstaller, stages the
release files into the top-level DIST folder, and creates Ace2DDS.zip from that
folder.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "DIST"
ZIP_PATH = ROOT / "Ace2DDS.zip"
ZIP_SHA256_PATH = ROOT / "Ace2DDS.zip.sha256"
DOC_SOURCE_DIR = ROOT / "DocSource" / "Ace2dds"
DOC_SOURCE = DOC_SOURCE_DIR / "ace2dds.adoc"
DOC_SOURCE_PDF = DOC_SOURCE_DIR / "ace2dds.pdf"
DOC_RELEASE_PDF = ROOT / "Documentation" / "ace2dds.pdf"
TOOLS = (
    ("ace2png", ROOT / "ace2png" / "ace2png.spec", ROOT / "ace2png" / "dist" / "ace2png.exe"),
    ("png2dds", ROOT / "png2dds" / "png2dds.spec", ROOT / "png2dds" / "dist" / "png2dds.exe"),
)
RELEASE_FILES = (
    (ROOT / "ace2png" / "dist" / "ace2png.exe", DIST / "ace2png.exe"),
    (ROOT / "png2dds" / "dist" / "png2dds.exe", DIST / "png2dds.exe"),
    (ROOT / "README.md", DIST / "README.md"),
    (ROOT / "Documentation" / "ace2dds.pdf", DIST / "Documentation" / "ace2dds.pdf"),
)
ZIP_TIMESTAMP = (2026, 1, 1, 0, 0, 0)


def run(command: list[str], cwd: Path = ROOT) -> None:
    print(f"> {' '.join(command)}")
    subprocess.run(command, cwd=cwd, check=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def run_tests() -> None:
    run([sys.executable, "-m", "py_compile", "ace2png/ace2png.py", "png2dds/png2dds.py", "build_release.py", "tests/test_tools.py"])
    run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])


def build_tools() -> None:
    for name, spec, exe in TOOLS:
        print(f"\nBuilding {name}...")
        remove_path(spec.parent / "build")
        run([sys.executable, "-m", "PyInstaller", spec.name, "--clean", "--noconfirm"], cwd=spec.parent)
        if not exe.exists():
            raise FileNotFoundError(f"Expected executable was not created: {exe}")


def build_docs() -> None:
    if not DOC_SOURCE.exists():
        raise FileNotFoundError(f"Documentation source missing: {DOC_SOURCE}")

    print("\nBuilding PDF documentation...")
    tmp_pdf = DOC_SOURCE_DIR / "ace2dds-build-temp.pdf"
    remove_path(tmp_pdf)
    run(["ruby", "-S", "asciidoctor-pdf", "-o", tmp_pdf.name, DOC_SOURCE.name], cwd=DOC_SOURCE_DIR)
    if not tmp_pdf.exists():
        raise FileNotFoundError(f"Expected PDF was not created: {tmp_pdf}")

    DOC_RELEASE_PDF.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tmp_pdf, DOC_SOURCE_PDF)
    shutil.copy2(tmp_pdf, DOC_RELEASE_PDF)
    tmp_pdf.unlink()


def stage_dist() -> None:
    print("\nStaging DIST folder...")
    DIST.mkdir(parents=True, exist_ok=True)

    for src, dst in RELEASE_FILES:
        if not src.exists():
            raise FileNotFoundError(f"Release source missing: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and sha256(src) == sha256(dst):
            continue
        shutil.copy2(src, dst)

    checksum_lines = []
    for path in sorted(p for p in DIST.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"):
        checksum_lines.append(f"{sha256(path)}  {path.relative_to(DIST).as_posix()}")
    (DIST / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8", newline="\n")


def zip_dist() -> None:
    print("\nCreating Ace2DDS.zip...")
    remove_path(ZIP_PATH)
    remove_path(ZIP_SHA256_PATH)

    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(p for p in DIST.rglob("*") if p.is_file()):
            arcname = path.relative_to(DIST).as_posix()
            info = zipfile.ZipInfo(arcname, ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes(), compresslevel=9)

    ZIP_SHA256_PATH.write_text(f"{sha256(ZIP_PATH)}  {ZIP_PATH.name}\n", encoding="utf-8", newline="\n")


def print_manifest() -> None:
    print("\nRelease package contents:")
    for path in sorted(p for p in DIST.rglob("*") if p.is_file()):
        rel = path.relative_to(DIST).as_posix()
        print(f"  {rel} ({path.stat().st_size:,} bytes)")
    print(f"\nCreated: {ZIP_PATH} ({ZIP_PATH.stat().st_size:,} bytes)")
    print(f"SHA-256: {sha256(ZIP_PATH)}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build ACE2DDS executables and release ZIP.")
    parser.add_argument("--skip-tests", action="store_true", help="Do not run py_compile and unittest before building.")
    parser.add_argument("--skip-build", action="store_true", help="Stage and zip existing executables without running PyInstaller.")
    parser.add_argument("--skip-docs", action="store_true", help="Do not rebuild Documentation/ace2dds.pdf from DocSource/Ace2dds.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if not args.skip_tests:
            run_tests()
        if not args.skip_build:
            build_tools()
        if not args.skip_docs:
            build_docs()
        stage_dist()
        zip_dist()
        print_manifest()
    except subprocess.CalledProcessError as exc:
        print(f"ERROR: command failed with exit code {exc.returncode}", file=sys.stderr)
        return exc.returncode or 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

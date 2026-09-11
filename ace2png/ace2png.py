#!/usr/bin/env python3
"""
ace2png.py
Pete Willard
November 10, 2025

Big Ol' Comment Block

MSTS / Open Rails ACE -> PNG converter in pure Python.

Modes
=====

1) Single-file helper mode (for tools like ts_tex2dds_dxt3):

    ace2png.py input.ace output.png

2) Batch mode (folder or file):

    # Convert one .ace next to itself:
    ace2png.py path/to/texture.ace

    # Convert all .ace under folder (recursively), PNGs next to each .ace:
    ace2png.py path/to/folder

    # Convert all .ace under folder to a single output folder:
    ace2png.py path/to/folder -o path/to/output

Behavior
========
- Supports:
    - SIMISA@F (compressed) and SIMISA@@ (uncompressed) outer headers
    - RawData ACE:
        0x12 = DXT1
        0x14 = DXT3
        0x16 = DXT5
    - Structured ACE:
        1bpp / 8bpp channels: Mask, Red, Green, Blue, Alpha
- Only the top mip level is decoded (like a master texture).
- Alpha:
    - Preserved from DXT3/DXT5
    - Preserved from ALPHA channel
    - Derived from MASK (1-bit) if no ALPHA
    - Opaque if no alpha/mask present

Intended to be PyInstaller-friendly and safe with paths containing spaces.
Pyinstaller is what ius used to create the standalone executable.
Python is pretty slick, no?
"""

import sys
import struct
import zlib
from io import BytesIO
from pathlib import Path
import argparse
import os
import tempfile

try:
    from PIL import Image
except ImportError:
    print("This tool requires Pillow. Install with: pip install pillow")
    sys.exit(1)

# Channel IDs from Open Rails
SIMIS_MASK = 2
SIMIS_RED = 3
SIMIS_GREEN = 4
SIMIS_BLUE = 5
SIMIS_ALPHA = 6


# ---------- DXT helpers ----------

def _unpack_565(c: int) -> tuple[int, int, int]:
    r = ((c >> 11) & 0x1F) * 255 // 31
    g = ((c >> 5) & 0x3F) * 255 // 63
    b = (c & 0x1F) * 255 // 31
    return r, g, b


def decode_dxt1(data: bytes, width: int, height: int) -> bytes:
    if width % 4 != 0 or height % 4 != 0:
        raise ValueError("DXT1 size must be multiple of 4")

    blocks_x = width // 4
    blocks_y = height // 4
    out = bytearray(width * height * 4)
    i = 0

    for by in range(blocks_y):
        for bx in range(blocks_x):
            if i + 8 > len(data):
                break

            c0 = data[i] | (data[i + 1] << 8)
            c1 = data[i + 2] | (data[i + 3] << 8)
            i += 4

            r0, g0, b0 = _unpack_565(c0)
            r1, g1, b1 = _unpack_565(c1)

            if c0 > c1:
                codes = [
                    (r0, g0, b0, 255),
                    (r1, g1, b1, 255),
                    ((2 * r0 + r1) // 3,
                     (2 * g0 + g1) // 3,
                     (2 * b0 + b1) // 3, 255),
                    ((r0 + 2 * r1) // 3,
                     (g0 + 2 * g1) // 3,
                     (b0 + 2 * b1) // 3, 255),
                ]
            else:
                codes = [
                    (r0, g0, b0, 255),
                    (r1, g1, b1, 255),
                    ((r0 + r1) // 2,
                     (g0 + g1) // 2,
                     (b0 + b1) // 2, 255),
                    (0, 0, 0, 0),
                ]

            idx_bits = (data[i] |
                        (data[i + 1] << 8) |
                        (data[i + 2] << 16) |
                        (data[i + 3] << 24))
            i += 4

            for p in range(16):
                ci = (idx_bits >> (2 * p)) & 0x3
                r8, g8, b8, a8 = codes[ci]
                x = bx * 4 + (p % 4)
                y = by * 4 + (p // 4)
                if x < width and y < height:
                    di = 4 * (y * width + x)
                    out[di:di+4] = bytes((r8, g8, b8, a8))

    return bytes(out)


def decode_dxt3(data: bytes, width: int, height: int) -> bytes:
    if width % 4 != 0 or height % 4 != 0:
        raise ValueError("DXT3 size must be multiple of 4")

    blocks_x = width // 4
    blocks_y = height // 4
    out = bytearray(width * height * 4)
    i = 0

    for by in range(blocks_y):
        for bx in range(blocks_x):
            if i + 16 > len(data):
                break

            alpha = data[i:i+8]
            colors = data[i+8:i+16]
            i += 16

            c0 = colors[0] | (colors[1] << 8)
            c1 = colors[2] | (colors[3] << 8)
            r0, g0, b0 = _unpack_565(c0)
            r1, g1, b1 = _unpack_565(c1)

            cols = [
                (r0, g0, b0),
                (r1, g1, b1),
                ((2 * r0 + r1) // 3,
                 (2 * g0 + g1) // 3,
                 (2 * b0 + b1) // 3),
                ((r0 + 2 * r1) // 3,
                 (g0 + 2 * g1) // 3,
                 (b0 + 2 * b1) // 3),
            ]

            idx_bits = (colors[4] |
                        (colors[5] << 8) |
                        (colors[6] << 16) |
                        (colors[7] << 24))

            for p in range(16):
                ci = (idx_bits >> (2 * p)) & 0x3
                r8, g8, b8 = cols[ci]

                nibble = (alpha[p // 2] >> (4 * (p % 2))) & 0xF
                a8 = nibble * 17

                x = bx * 4 + (p % 4)
                y = by * 4 + (p // 4)
                if x < width and y < height:
                    di = 4 * (y * width + x)
                    out[di:di+4] = bytes((r8, g8, b8, a8))

    return bytes(out)


def decode_dxt5(data: bytes, width: int, height: int) -> bytes:
    if width % 4 != 0 or height % 4 != 0:
        raise ValueError("DXT5 size must be multiple of 4")

    blocks_x = width // 4
    blocks_y = height // 4
    out = bytearray(width * height * 4)
    i = 0

    for by in range(blocks_y):
        for bx in range(blocks_x):
            if i + 16 > len(data):
                break

            a0 = data[i]
            a1 = data[i+1]
            a_bits_val = int.from_bytes(data[i+2:i+8], "little")
            i += 8

            alphas = [0]*8
            alphas[0] = a0
            alphas[1] = a1
            if a0 > a1:
                for j in range(2, 8):
                    alphas[j] = ((8-j)*a0 + (j-1)*a1) // 7
            else:
                for j in range(2, 6):
                    alphas[j] = ((6-j)*a0 + (j-1)*a1) // 5
                alphas[6] = 0
                alphas[7] = 255

            c0 = data[i] | (data[i+1] << 8)
            c1 = data[i+2] | (data[i+3] << 8)
            c_idx_bits = int.from_bytes(data[i+4:i+8], "little")
            i += 8

            r0, g0, b0 = _unpack_565(c0)
            r1, g1, b1 = _unpack_565(c1)

            cols = [
                (r0, g0, b0),
                (r1, g1, b1),
                ((2 * r0 + r1) // 3,
                 (2 * g0 + g1) // 3,
                 (2 * b0 + b1) // 3),
                ((r0 + 2 * r1) // 3,
                 (g0 + 2 * g1) // 3,
                 (b0 + 2 * b1) // 3),
            ]

            for p in range(16):
                a_index = (a_bits_val >> (3 * p)) & 0x7
                a8 = alphas[a_index]

                ci = (c_idx_bits >> (2 * p)) & 0x3
                r8, g8, b8 = cols[ci]

                x = bx * 4 + (p % 4)
                y = by * 4 + (p // 4)
                if x < width and y < height:
                    di = 4 * (y * width + x)
                    out[di:di+4] = bytes((r8, g8, b8, a8))

    return bytes(out)


# ---------- ACE parsing ----------

def load_ace_rgba(path: str) -> tuple[int, int, bytes]:
    """Parse SIMISA-wrapped ACE and return (width, height, RGBA bytes)."""
    with open(path, "rb") as f:
        sig = f.read(8)

        if sig == b"SIMISA@F":
            # Compressed header:
            _usize = struct.unpack("<I", f.read(4))[0]
            pad = f.read(4)
            if pad != b"@@@@":
                raise ValueError("Unexpected compressed ACE pad")

            # Next 2 bytes: zlib header; Open Rails reads and then uses DeflateStream.
            zhdr = f.read(2)
            if len(zhdr) != 2:
                raise ValueError("Missing zlib header")

            comp = f.read()
            # Use raw DEFLATE (-15), since we consumed the zlib header.
            data = zlib.decompress(comp, -15)
            r = BytesIO(data)

        elif sig == b"SIMISA@@":
            # Uncompressed header:
            pad = f.read(8)
            if pad != b"@@@@@@@@":
                raise ValueError("Unexpected uncompressed ACE pad")
            r = f
        else:
            raise ValueError("Not an MSTS/OpenRails ACE file (bad SIMISA header)")

        return _parse_ace_inner(r)


def _read_u64(r) -> int:
    b = r.read(8)
    if len(b) != 8:
        raise ValueError("Unexpected EOF reading channel descriptor")
    return struct.unpack("<Q", b)[0]


def _parse_ace_inner(r) -> tuple[int, int, bytes]:
    sig2 = r.read(4)
    if sig2 != b"\x01\x00\x00\x00":
        raise ValueError("Unexpected ACE inner signature")

    options, width, height, surface_fmt, channel_count = struct.unpack("<iiiii", r.read(20))
    r.read(128)  # skip misc padding/metadata

    has_mips = bool(options & 0x01)
    is_raw = bool(options & 0x10)

    # Mip count (we only decode mip 0)
    image_count = 1
    if has_mips:
        w = width
        while w > 1:
            image_count += 1
            w //= 2

    # Channel descriptors (used in structured path)
    channels = []
    for _ in range(channel_count):
        size_val = _read_u64(r)
        ch_size = size_val & 0xFF
        ch_type = _read_u64(r)
        if ch_size not in (1, 8):
            raise ValueError(f"Unsupported channel size {ch_size}")
        if ch_type < 2 or ch_type > 6:
            raise ValueError(f"Unknown channel type {ch_type}")
        channels.append({"size": ch_size, "type": int(ch_type)})

    if is_raw:
        return _parse_rawdata(r, width, height, surface_fmt, image_count)
    else:
        return _parse_structured(r, width, height, channels, image_count)


def _parse_rawdata(r, width: int, height: int, surface_fmt: int, image_count: int):
    # Skip offset table
    r.read(4 * image_count)

    # Top mip: [uint32 size][data]
    size_b = r.read(4)
    if len(size_b) != 4:
        raise ValueError("Unexpected EOF reading raw top-level size")
    size = struct.unpack("<I", size_b)[0]
    top = r.read(size)
    if len(top) != size:
        raise ValueError("Unexpected EOF reading raw top-level data")

    # Skip remaining mips
    for _ in range(1, image_count):
        sz_b = r.read(4)
        if len(sz_b) != 4:
            break
        sz = struct.unpack("<I", sz_b)[0]
        r.read(sz)

    if surface_fmt == 0x12:
        rgba = decode_dxt1(top, width, height)
    elif surface_fmt == 0x14:
        rgba = decode_dxt3(top, width, height)
    elif surface_fmt == 0x16:
        rgba = decode_dxt5(top, width, height)
    else:
        raise NotImplementedError(f"RawData ACE surface format 0x{surface_fmt:X} not supported")

    return width, height, rgba


def _parse_structured(r, width: int, height: int, channels, image_count: int):
    # Skip scanline offset tables for all mips
    for image_index in range(image_count):
        rows = max(1, height >> image_index)
        r.read(4 * rows)

    img_w = width
    img_h = height
    buf = bytearray(img_w * img_h * 4)

    for y in range(img_h):
        line_data = {}

        for ch in channels:
            ctype = ch["type"]
            csize = ch["size"]

            if csize == 1:
                nbytes = (img_w + 7) // 8
                raw = r.read(nbytes)
                if len(raw) != nbytes:
                    raise ValueError("Unexpected EOF in 1bpp channel")
                line = bytearray(img_w)
                for x in range(img_w):
                    bit = (raw[x // 8] >> (7 - (x % 8))) & 1
                    line[x] = 0xFF if bit else 0x00
            else:
                line = r.read(img_w)
                if len(line) != img_w:
                    raise ValueError("Unexpected EOF in 8bpp channel")

            line_data[ctype] = line

        red = line_data.get(SIMIS_RED)
        green = line_data.get(SIMIS_GREEN)
        blue = line_data.get(SIMIS_BLUE)
        alpha = line_data.get(SIMIS_ALPHA)
        mask = line_data.get(SIMIS_MASK)

        for x in range(img_w):
            r8 = red[x] if red else 0
            g8 = green[x] if green else 0
            b8 = blue[x] if blue else 0

            if alpha is not None:
                a8 = alpha[x]
            elif mask is not None:
                a8 = mask[x]
            else:
                a8 = 255

            di = 4 * (y * img_w + x)
            buf[di:di+4] = bytes((r8, g8, b8, a8))

    return width, height, bytes(buf)


# ---------- Batch / CLI helpers ----------

def _next_backup_path(path: Path) -> Path:
    backup = path.with_name(path.name + ".bak")
    if not backup.exists():
        return backup
    i = 1
    while True:
        candidate = path.with_name(f"{path.name}.bak.{i}")
        if not candidate.exists():
            return candidate
        i += 1


def _write_bytes_atomically(dst: Path, data: bytes) -> Path | None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = None
    backup = None
    try:
        with tempfile.NamedTemporaryFile("wb", delete=False, dir=dst.parent, prefix=dst.name + ".", suffix=".tmp") as tmp:
            tmp_name = tmp.name
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())

        if dst.exists():
            backup = _next_backup_path(dst)
            os.replace(dst, backup)
        os.replace(tmp_name, dst)
        return backup
    except Exception:
        if tmp_name:
            try:
                Path(tmp_name).unlink(missing_ok=True)
            except Exception:
                pass
        if backup and backup.exists() and not dst.exists():
            os.replace(backup, dst)
        raise


def convert_one(src: Path, dst: Path) -> bool:
    try:
        w, h, rgba = load_ace_rgba(str(src))
        img = Image.frombytes("RGBA", (w, h), rgba)
        png_data = BytesIO()
        img.save(png_data, format="PNG")
        backup = _write_bytes_atomically(dst, png_data.getvalue())
        backup_msg = f" backup={backup}" if backup else ""
        print(f"{src} -> {dst} ({w}x{h}){backup_msg}")
        return True
    except NotImplementedError as e:
        print(f"[SKIP] {src}: {e}")
        return False
    except Exception as e:
        print(f"[ERROR] {src}: {e}")
        return False


def run_single_file_mode(argv: list[str]) -> None:
    # ace2png.py input.ace output.png
    src = Path(argv[1])
    dst = Path(argv[2])

    if not src.is_file():
        print(f"Input file not found: {src}")
        sys.exit(1)

    ok = convert_one(src, dst)
    sys.exit(0 if ok else 1)


def run_batch_mode(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        description="Convert MSTS/OpenRails ACE -> PNG (single file or whole folder).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("source", help="ACE file or folder to process.")
    parser.add_argument(
        "-o", "--out",
        default=None,
        help="Optional output file for one ACE, or output folder for directory/batch conversion.",
    )
    args = parser.parse_args(argv[1:])

    source = Path(args.source)
    out_root = Path(args.out) if args.out else None

    if source.is_file():
        if source.suffix.lower() != ".ace":
            print(f"Not an .ace file: {source}")
            sys.exit(1)
        if out_root:
            dst = out_root if out_root.suffix.lower() == ".png" else out_root / (source.stem + ".png")
        else:
            dst = source.with_suffix(".png")
        ok = convert_one(source, dst)
        sys.exit(0 if ok else 1)

    if source.is_dir():
        aces = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".ace")
        if not aces:
            print("[INFO] No .ace files found.")
            sys.exit(0)

        print(f"[INFO] Found {len(aces)} .ace file(s). Converting...")
        ok_count = 0

        for ace in aces:
            if out_root:
                # Relative path to source folder
                rel_path = ace.relative_to(source)
                dst = out_root/rel_path.parent/ (ace.stem + ".png")
            else:
                dst = ace.with_suffix(".png")
            if convert_one(ace, dst):
                ok_count += 1

        print(f"[INFO] Done. {ok_count}/{len(aces)} converted.")
        sys.exit(0)

    print(f"Source path not found: {source}")
    sys.exit(1)


def main():
    # Helper mode: exactly 2 args after script (input.ace output.png)
    if len(sys.argv) == 3 and sys.argv[1].lower().endswith(".ace"):
        run_single_file_mode(sys.argv)
    else:
        run_batch_mode(sys.argv)


if __name__ == "__main__":
    main()

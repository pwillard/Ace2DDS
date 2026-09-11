import importlib.util
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ACE2PNG_PATH = ROOT / "ace2png" / "ace2png.py"
PNG2DDS_PY_PATH = ROOT / "png2dds" / "png2dds.py"

spec = importlib.util.spec_from_file_location("ace2png", ACE2PNG_PATH)
ace2png = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ace2png)


def make_structured_ace(path: Path, width=2, height=2):
    # SIMISA@@ wrapper + minimal structured ACE with R, G, B, Alpha channels.
    inner = bytearray()
    inner += b"\x01\x00\x00\x00"
    options = 0
    surface_fmt = 0
    channel_count = 4
    inner += struct.pack("<iiiii", options, width, height, surface_fmt, channel_count)
    inner += bytes(128)
    for channel_type in (ace2png.SIMIS_RED, ace2png.SIMIS_GREEN, ace2png.SIMIS_BLUE, ace2png.SIMIS_ALPHA):
        inner += struct.pack("<Q", 8)
        inner += struct.pack("<Q", channel_type)
    inner += bytes(4 * height)  # scanline offsets
    rows = [
        ([255, 0], [0, 255], [0, 0], [255, 128]),
        ([0, 255], [0, 0], [255, 255], [64, 0]),
    ]
    for r, g, b, a in rows:
        inner += bytes(r)
        inner += bytes(g)
        inner += bytes(b)
        inner += bytes(a)
    path.write_bytes(b"SIMISA@@" + b"@@@@@@@@" + inner)


class Ace2PngTests(unittest.TestCase):
    def test_converts_uppercase_ace_when_scanning_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "src"
            out_dir = root / "out"
            src_dir.mkdir()
            make_structured_ace(src_dir / "Texture.ACE")

            result = subprocess.run(
                [sys.executable, str(ACE2PNG_PATH), str(src_dir), "-o", str(out_dir)],
                text=True,
                capture_output=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            out_file = out_dir / "Texture.png"
            self.assertTrue(out_file.exists(), result.stdout)
            with Image.open(out_file) as img:
                self.assertEqual(img.mode, "RGBA")
                self.assertEqual(img.getpixel((1, 0)), (0, 255, 0, 128))

    def test_existing_output_is_backed_up_before_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "Texture.ace"
            dst = root / "Texture.png"
            make_structured_ace(src)
            dst.write_bytes(b"old png bytes")

            result = subprocess.run(
                [sys.executable, str(ACE2PNG_PATH), str(src), "-o", str(dst)],
                text=True,
                capture_output=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(dst.exists())
            self.assertEqual((root / "Texture.png.bak").read_bytes(), b"old png bytes")


class Png2DdsTests(unittest.TestCase):
    def test_file_source_creates_single_dds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "texture.png"
            dst_dir = root / "dds"
            Image.new("RGBA", (4, 4), (255, 0, 0, 128)).save(src)

            result = subprocess.run(
                [
                    sys.executable,
                    str(PNG2DDS_PY_PATH),
                    "--source",
                    str(src),
                    "--destination",
                    str(dst_dir),
                ],
                text=True,
                capture_output=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            out_file = dst_dir / "texture.dds"
            self.assertTrue(out_file.exists(), result.stdout)
            self.assertIn(b"DXT5", out_file.read_bytes()[:160])

    def test_existing_dds_output_is_backed_up_before_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "texture.png"
            dst_dir = root / "dds"
            dst = dst_dir / "texture.dds"
            dst_dir.mkdir()
            Image.new("RGB", (4, 4), (255, 0, 0)).save(src)
            dst.write_bytes(b"old dds bytes")

            result = subprocess.run(
                [
                    sys.executable,
                    str(PNG2DDS_PY_PATH),
                    "--source",
                    str(src),
                    "--destination",
                    str(dst_dir),
                ],
                text=True,
                capture_output=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(dst.exists(), result.stdout)
            self.assertEqual((dst_dir / "texture.dds.bak").read_bytes(), b"old dds bytes")

    def test_recursive_output_preserves_relative_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "src"
            nested = src_dir / "nested"
            nested.mkdir(parents=True)
            Image.new("RGB", (4, 4), (0, 255, 0)).save(src_dir / "same.png")
            Image.new("RGB", (4, 4), (0, 0, 255)).save(nested / "same.png")
            dst_dir = root / "dds"

            result = subprocess.run(
                [
                    sys.executable,
                    str(PNG2DDS_PY_PATH),
                    "--source",
                    str(src_dir),
                    "--destination",
                    str(dst_dir),
                    "--recursive",
                ],
                text=True,
                capture_output=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            root_dds = dst_dir / "same.dds"
            nested_dds = dst_dir / "nested" / "same.dds"
            self.assertTrue(root_dds.exists(), result.stdout)
            self.assertTrue(nested_dds.exists(), result.stdout)
            self.assertIn(b"DXT1", root_dds.read_bytes()[:160])
            self.assertIn(b"DXT1", nested_dds.read_bytes()[:160])


if __name__ == "__main__":
    unittest.main()

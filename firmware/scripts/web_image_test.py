# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for web_image.py, run as a CLI: `make -C firmware test` runs them."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from web_image import APP_SLOT_BYTES

SCRIPT = Path(__file__).with_name("web_image.py")


def header(chip_id: int) -> bytes:
    """An ESP image header, per Espressif's esp_image_header_t: magic 0xE9, chip id at byte 12."""
    return bytes([0xE9] + [0] * 11 + [chip_id, 0] + [0] * 10)


C3_HEADER = header(5)


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)


class WebImageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        self.factory = self.dir / "firmware.factory.bin"
        self.ota = self.dir / "firmware.ota.bin"
        self.factory.write_bytes(C3_HEADER + b"factory")
        self.ota.write_bytes(C3_HEADER + b"ota")
        self.out = self.dir / "out"

    def manifest(self) -> dict:
        return json.loads((self.out / "manifest.json").read_text())

    def test_manifest_points_the_update_entity_at_the_ota_image(self) -> None:
        result = run(str(self.factory), str(self.ota), "v1.2", str(self.out))
        self.assertEqual(result.returncode, 0, result.stderr)
        (build,) = self.manifest()["builds"]
        self.assertEqual(build["chipFamily"], "ESP32-C3")
        # md5 of C3_HEADER + b"ota", from macOS `md5`.
        self.assertEqual(build["ota"]["md5"], "5c8fe41d38641b9a34405eecb56b13d8")
        self.assertEqual((self.out / build["ota"]["path"]).read_bytes(), self.ota.read_bytes())
        self.assertEqual(self.manifest()["version"], "v1.2")

    def test_install_button_still_flashes_the_factory_image(self) -> None:
        run(str(self.factory), str(self.ota), "v1.2", str(self.out))
        (part,) = self.manifest()["builds"][0]["parts"]
        self.assertEqual(part["offset"], 0)
        self.assertEqual((self.out / part["path"]).read_bytes(), self.factory.read_bytes())

    def test_refuses_an_ota_image_for_another_chip(self) -> None:
        self.ota.write_bytes(header(0))
        result = run(str(self.factory), str(self.ota), "v1.2", str(self.out))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("OTA image: built for chip id 0", result.stderr)
        self.assertFalse((self.out / "manifest.json").exists())

    def test_refuses_an_ota_image_too_big_for_an_app_slot(self) -> None:
        self.ota.write_bytes(C3_HEADER + bytes(APP_SLOT_BYTES))
        result = run(str(self.factory), str(self.ota), "v1.2", str(self.out))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"OTA image: {APP_SLOT_BYTES + len(C3_HEADER)} bytes", result.stderr)
        self.assertFalse((self.out / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main()

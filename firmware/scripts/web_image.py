# SPDX-License-Identifier: AGPL-3.0-or-later
"""Package the generic image for ESP Web Tools and Home Assistant: both images and their manifest.

    python3 firmware/scripts/web_image.py FACTORY_BIN OTA_BIN VERSION OUT_DIR

Copies FACTORY_BIN to OUT_DIR/blade-reader.factory.bin and OTA_BIN to OUT_DIR/blade-reader.ota.bin,
and writes OUT_DIR/manifest.json beside them. ESP Web Tools flashes the factory image from the
manifest's parts; the board's update entity reads the same manifest's ota section, which ESP Web
Tools ignores. Fails unless both are ESP32-C3 images that fit the yoke's flash, so a wrong build
can't reach the Install button or a board.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

FACTORY = "blade-reader.factory.bin"
OTA = "blade-reader.ota.bin"
FLASH_BYTES = 4 * 1024 * 1024
# ESPHome's 4 MB partition table gives each of its two app slots 0x1C0000.
APP_SLOT_BYTES = 0x1C0000
ESP_IMAGE_MAGIC = 0xE9
ESP32_C3_CHIP_ID = 5  # esp_image_header_t.chip_id, bytes 12 and 13, little-endian


def check(name: str, image: bytes, max_bytes: int) -> None:
    if len(image) < 24 or image[0] != ESP_IMAGE_MAGIC:
        sys.exit(f"{name}: not an ESP image: no 0xE9 magic byte at offset 0")
    chip_id = int.from_bytes(image[12:14], "little")
    if chip_id != ESP32_C3_CHIP_ID:
        sys.exit(f"{name}: built for chip id {chip_id}, not the ESP32-C3 ({ESP32_C3_CHIP_ID})")
    if len(image) > max_bytes:
        sys.exit(f"{name}: {len(image)} bytes is more than the {max_bytes} it has to fit")


def main() -> None:
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    factory, ota, version, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
    factory_image, ota_image = factory.read_bytes(), ota.read_bytes()
    check("factory image", factory_image, FLASH_BYTES)
    check("OTA image", ota_image, APP_SLOT_BYTES)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(factory, out / FACTORY)
    shutil.copyfile(ota, out / OTA)
    manifest = {
        "name": "Blade Reader",
        "version": version,
        "home_assistant_domain": "esphome",
        # A yoke flashed the old way keeps its keys in flash; offer to clear them.
        "new_install_prompt_erase": True,
        "builds": [
            {
                "chipFamily": "ESP32-C3",
                "parts": [{"path": FACTORY, "offset": 0}],
                # Relative to the manifest, as the update entity resolves it.
                "ota": {"path": OTA, "md5": hashlib.md5(ota_image).hexdigest()},
            }
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for name, image in ((FACTORY, factory_image), (OTA, ota_image)):
        print(f"{name}: {len(image)} bytes, sha256 {hashlib.sha256(image).hexdigest()}")


if __name__ == "__main__":
    main()

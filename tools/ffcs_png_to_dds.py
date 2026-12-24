#!/usr/bin/env python3
"""Export FFCS ordinary event DDS files from the approved external PNG masters."""
import argparse
import io
from pathlib import Path
import struct
import sys

from PIL import Image

from discovery_art import EVENT, MASTER, PICTURE_DIR, ROOT, block_bytes, check_dds, load_scenes, mip_sizes


DEFAULT_SRC = ROOT.parent / "ffpa-art-src/ffpa-cultural-settlement-system/scenes"


def encode(master, scene):
    # Match the playset converter: resample every level from the uncompressed event crop.
    with Image.open(master) as image:
        if (image.format != "PNG" or image.size != MASTER or image.mode != "RGB"
                or image.info.get("srgb") is None or image.info.get("icc_profile")
                or image.is_animated or "transparency" in image.info):
            raise ValueError(f"{master}: expected a single opaque 2560x1440 sRGB PNG")
        with master.open("rb") as stream:
            if stream.read(26)[24:26] != b"\x08\x02":
                raise ValueError(f"{master}: expected 8-bit RGB")
        base = image.crop(scene.box).resize(EVENT, Image.Resampling.LANCZOS)

    parts = []
    for size in mip_sizes():
        level = base if size == EVENT else base.resize(size, Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        level.convert("RGBA").save(buffer, "DDS", pixel_format="DXT5")
        data = buffer.getvalue()
        if data[84:88] != b"DXT5" or len(data) != 128 + block_bytes(*size):
            raise ValueError(f"{master}: bad BC3 output at {size}, check Pillow DXT5 support")
        parts.append(data[128:])

    # Standard 2D DDS header, linear size, FourCC and COMPLEX | TEXTURE | MIPMAP.
    w, h = EVENT
    header = struct.pack("<4s7I44xII4s20xI16x", b"DDS ", 124, 0xA1007, h, w,
                         len(parts[0]), 0, len(parts), 32, 4, b"DXT5", 0x401008)
    return header + b"".join(parts)


def build(src, check):
    scenes = load_scenes()
    expected = {ROOT / scene.texture for scene in scenes.values()}
    extra = set((ROOT / PICTURE_DIR).rglob("*.dds")) - expected
    missing = [src / f"{s.name}.png" for s in scenes.values() if not (src / f"{s.name}.png").is_file()]
    if extra or missing:
        raise ValueError(f"unexpected DDS: {sorted(extra)}, missing masters: {missing}")
    if not check:
        (ROOT / PICTURE_DIR).mkdir(parents=True, exist_ok=True)
    changed = []
    for scene in scenes.values():
        target = ROOT / scene.texture
        data = encode(src / f"{scene.name}.png", scene)
        if not target.is_file() or target.read_bytes() != data:
            changed.append(target.name)
            if check:
                continue
            target.write_bytes(data)
        check_dds(target)
    if check and changed:
        raise ValueError(f"missing or stale event textures: {', '.join(changed)}")
    print(f"Verified {len(scenes)} event textures, {len(changed)} written")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC, help="PNG master directory")
    parser.add_argument("--check", action="store_true", help="compare DDS byte-for-byte without writing")
    args = parser.parse_args()
    try:
        build(args.src, args.check)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))

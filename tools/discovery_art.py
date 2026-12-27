"""FFCS ordinary event art contract. No external artwork or image library needed to validate a checkout."""
from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PICTURE_DIR = Path("gfx/event_pictures/ffcs")
MASTER = (2560, 1440)
EVENT = (1700, 1200)
ILLUSTRATED = {7, 9, 10, 11, 12, 13, *range(21, 37), *range(101, 121)}


@dataclass(frozen=True)
class Scene:
    name: str
    box: tuple[int, int, int, int]

    @property
    def texture(self) -> str:
        return (PICTURE_DIR / f"{self.name}_event.dds").as_posix()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate art key: {key}")
        result[key] = value
    return result


def load_scenes(root=ROOT) -> dict[int, Scene]:
    path = root / "tools/ffcs_art_crops.json"
    rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    if not isinstance(rows, dict) or set(rows) != {str(n) for n in ILLUSTRATED}:
        raise ValueError(f"{path.name}: expected exactly the 6 general, 16 hazard and 20 landmark IDs")
    scenes = {}
    names = set()
    for key, row in rows.items():
        if not isinstance(row, dict) or set(row) != {"scene", "event", "wide"} or row["wide"] is not False:
            raise ValueError(f"discovery {key}: only ordinary event pictures are supported")
        name, crop = row["scene"], row["event"]
        if not isinstance(name, str) or not re.fullmatch(r"ffcs_scene_[a-z0-9_]+", name) or name in names:
            raise ValueError(f"discovery {key}: invalid or reused scene {name!r}")
        names.add(name)
        if (not isinstance(crop, dict) or set(crop) not in ({"x", "y", "w"}, {"x", "y", "w", "h"})
                or any(type(value) is not int for value in crop.values())):
            raise ValueError(f"{name}: expected integer x, y, w and optional h")
        x, y, w = crop["x"], crop["y"], crop["w"]
        # A wider source crop offsets the window stretching the 17:12 texture to fill.
        h = crop.get("h", round(w * EVENT[1] / EVENT[0]))
        if not (w >= EVENT[0] and h >= EVENT[1]
                and 0 <= x <= MASTER[0] - w and 0 <= y <= MASTER[1] - h):
            raise ValueError(f"{name}: invalid event crop {crop}")
        scenes[int(key)] = Scene(name, (x, y, x + w, y + h))
    return scenes


def mip_sizes():
    w, h = EVENT
    for i in range(max(EVENT).bit_length()):
        yield max(1, w >> i), max(1, h >> i)


def block_bytes(w, h):
    return ((w + 3) // 4) * ((h + 3) // 4) * 16


def check_dds(path: Path):
    """Read only the header. Check the full BC3 chain length including partial edge blocks."""
    with path.open("rb") as stream:
        header = stream.read(128)
    if len(header) != 128 or header[:4] != b"DDS ":
        raise ValueError(f"{path}: missing DDS header")
    size, flags, h, w, pitch, depth, count = struct.unpack_from("<7I", header, 4)
    pixel_size, pixel_flags, fourcc = struct.unpack_from("<II4s", header, 76)
    caps, caps2 = struct.unpack_from("<II", header, 108)
    if ((w, h) != EVENT or size != 124 or depth or pitch != block_bytes(w, h)
            or (pixel_size, pixel_flags, fourcc) != (32, 4, b"DXT5")):
        raise ValueError(f"{path}: expected a 1700x1200 DXT5 texture")
    levels = list(mip_sizes())
    if (count != len(levels) or flags != 0xA1007 or caps != 0x401008 or caps2
            or path.stat().st_size != 128 + sum(block_bytes(*level) for level in levels)):
        raise ValueError(f"{path}: invalid DDS flags or incomplete mip chain")

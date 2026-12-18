"""Job packs (coach personas) and visual asset packs are folders of data."""

from pathlib import Path

import yaml
from pydantic import BaseModel

from coach.domain import Persona

# Starting coaches shown first in the picker. Other packs follow, alphabetically.
STARTING_PACKS = ("software-coach", "business-coach", "philosopher")


def list_packs(packs_dir: Path) -> list[str]:
    found = [p.parent.name for p in packs_dir.glob("*/pack.yaml")]
    starting = [pack_id for pack_id in STARTING_PACKS if pack_id in found]
    rest = sorted(pack_id for pack_id in found if pack_id not in STARTING_PACKS)
    return starting + rest


def load_pack(packs_dir: Path, pack_id: str) -> Persona:
    path = packs_dir / pack_id / "pack.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"job pack {pack_id!r} not found at {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Persona(id=pack_id, **data)


class AssetPack(BaseModel):
    id: str
    root: Path
    files: dict[str, str]

    def path(self, logical_name: str) -> Path | None:
        rel = self.files.get(logical_name)
        return self.root / rel if rel else None


def load_asset_pack(assets_dir: Path, pack_id: str) -> AssetPack:
    root = assets_dir / pack_id
    data = yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8")) or {}
    return AssetPack(id=pack_id, root=root, files=data.get("files", {}))

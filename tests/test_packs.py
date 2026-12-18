from coach.packs import list_packs, load_asset_pack, load_pack
from tests.conftest import ROOT


def test_every_pack_loads_and_has_its_assets():
    packs = list_packs(ROOT / "packs")
    assert packs[:3] == ["software-coach", "business-coach", "philosopher"]
    assert "generalist-dev" in packs
    labels = {load_pack(ROOT / "packs", pack_id).label for pack_id in packs[:3]}
    assert labels == {"Software coach", "Business coach", "Philosopher"}
    for pack_id in packs:
        persona = load_pack(ROOT / "packs", pack_id)
        assert persona.name and persona.style
        assert "name the file" not in persona.style.lower()
        assert "this chat" in persona.style.lower()
        assets = load_asset_pack(ROOT / "assets", persona.asset_pack or "default")
        assert assets.path("avatar").is_file()

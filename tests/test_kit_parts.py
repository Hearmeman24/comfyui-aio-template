"""Installing the InfluencerMaxxing kit part by part."""
import asyncio
import json

from aio.catalogue import Catalogue
from aio.server import App, UserError


def test_kit_installs_only_the_chosen_parts_then_adds_more(cfg_factory, source_dirs):
    cfg = cfg_factory(AIO_SOURCE_DIRS=json.dumps({k: str(v) for k, v in source_dirs.items()}))

    async def go():
        app = App(cfg, refresh_sources=False)
        app.catalogue = Catalogue(cfg)
        queued = []
        app.jobs.ensure = lambda dest, url, **kw: queued.append(dest.name)   # no real downloads

        async def no_pump():
            return None
        app.jobs.pump = no_pump
        app.packs.present = lambda d: True   # no node-pack clone or pip install
        parts = {p["id"]: set(p["models"]) for p in app.catalogue.by_id["im101"].parts}

        await app.install("im101", parts=["swap"])
        entry = app.ledger.tiles["im101"]
        assert entry["parts"] == ["swap"]
        assert {d.rsplit("/", 1)[1] for d in entry["files"]} == parts["swap"]
        assert set(queued) == parts["swap"]

        view = app.tile_view(app.catalogue.by_id["im101"], {}, {})
        assert {g["id"]: g["installed"] for g in view["groups"]} == {"photos": False, "carousel": False, "swap": True}
        assert set(next(g for g in view["groups"] if g["id"] == "photos")["files"]) == parts["photos"]

        await app.install("im101", parts=["carousel"])
        assert app.ledger.tiles["im101"]["parts"] == ["carousel", "swap"]
        await app.install("im101")   # update keeps what is installed
        assert app.ledger.tiles["im101"]["parts"] == ["carousel", "swap"]

        for bad in (["nope"], []):
            app.ledger.tiles.pop("im101", None)
            try:
                await app.install("im101", parts=bad)
            except UserError:
                pass
            else:
                raise AssertionError(bad)

    asyncio.run(go())

"""python -m aio --port 3000"""
import argparse
import logging
import os

from aiohttp import web

from . import config
from .server import App, build


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m aio")
    ap.add_argument("--port", type=int, default=3000)
    ap.add_argument("--host", default="0.0.0.0")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = config.load()
    # Tests and local runs point AIO_SOURCES at fixed checkouts: never fetch those.
    app = App(cfg, refresh_sources=not os.environ.get("AIO_SOURCES") and not os.environ.get("AIO_SOURCE_DIRS"))
    web.run_app(build(app), host=args.host, port=args.port, access_log=None)


if __name__ == "__main__":
    main()

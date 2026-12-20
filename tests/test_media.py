"""The CivitAI image proxy returns whole images, never the first buffered chunk."""
import asyncio

from aiohttp import web

from aio import server


def test_fetch_media_reads_the_whole_body(aiohttp_unused_port=None):
    body = bytes(range(256)) * 4096  # 1 MiB, arrives in many chunks

    async def go():
        async def big(req):
            resp = web.StreamResponse(headers={"Content-Type": "image/jpeg", "Content-Length": str(len(body))})
            await resp.prepare(req)
            for i in range(0, len(body), 8192):
                await resp.write(body[i:i + 8192])
                await asyncio.sleep(0)
            return resp
        app = web.Application()
        app.router.add_get("/img", big)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            got = await server.fetch_media(f"http://127.0.0.1:{port}/img")
        finally:
            await runner.cleanup()
        assert got is not None and got[0] == body

    asyncio.run(go())


def test_civitai_refusal_names_the_token():
    from aio.jobs import plain_error
    raw = "Command '['aria2c', ...]' returned non-zero exit status 24."
    assert "CivitAI token" in plain_error(raw, civitai_without_token=True)
    assert "refused access" in plain_error(raw)


def test_keep_constraint_pins_installed_core_packages():
    from importlib import metadata
    from aio.packs import keep_constraint
    text = keep_constraint()
    try:
        assert f"numpy=={metadata.version('numpy')}" in text
    except metadata.PackageNotFoundError:
        assert "numpy" not in text


def test_remote_size_follows_a_relative_redirect():
    """A renamed Hugging Face repo answers 307 with a relative Location."""
    from aiohttp import ClientSession

    async def go():
        async def old(req):
            raise web.HTTPTemporaryRedirect("/new/model.safetensors")

        async def new(req):
            return web.Response(status=206, body=b"x", headers={"Content-Range": "bytes 0-0/9384670680"})
        app = web.Application()
        app.router.add_get("/old/model.safetensors", old)
        app.router.add_get("/new/model.safetensors", new)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with ClientSession() as s:
                return await server.remote_size(s, f"http://127.0.0.1:{port}/old/model.safetensors", None)
        finally:
            await runner.cleanup()

    assert asyncio.run(go()) == 9384670680



def test_gated_repo_size_comes_from_the_public_listing():
    """A gated repo answers 401 without a token; its file listing still gives the size."""
    from aiohttp import ClientSession

    async def go():
        async def tree(req):
            return web.json_response([{"path": "dm/other.safetensors", "size": 5},
                                      {"path": "dm/model.safetensors", "size": 1, "lfs": {"size": 9588217306}}])
        app = web.Application()
        app.router.add_get("/api/models/o/r/tree/main/dm", tree)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with ClientSession() as s:
                real_get = s.get
                s.get = lambda u, **k: real_get(u.replace("https://huggingface.co", f"http://127.0.0.1:{port}"), **k)
                return await server.hf_listed_size(s, "https://huggingface.co/o/r/resolve/main/dm/model.safetensors")
        finally:
            await runner.cleanup()

    assert asyncio.run(go()) == 9588217306

"""Signed local WebSocket stress test. No Twilio resources are used."""
import argparse
import asyncio
import base64
import hmac
import json
from math import ceil
from pathlib import Path
import resource
import socket
import sys
from time import perf_counter, process_time

import uvicorn
from websockets.asyncio.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twilio_relay import make_app


URL = "wss://load.example.invalid/relay"
TOKEN = "synthetic-load-only"
SIGNATURE = base64.b64encode(hmac.digest(TOKEN.encode(), URL.encode(), "sha1")).decode()


def rss_kib():
    with open("/proc/self/status", encoding="utf-8") as status:
        return int(next(line for line in status if line.startswith("VmRSS:")).split()[1])


async def conversation(url, index, ready, release):
    async with connect(url, additional_headers={"X-Twilio-Signature": SIGNATURE},
                       open_timeout=15, close_timeout=2) as ws:
        started = perf_counter()
        await ws.send(json.dumps({"type": "setup", "callSid": f"CA{index:032x}"}))
        assert json.loads(await ws.recv())["type"] == "text"
        setup_ms = (perf_counter() - started) * 1000
        if index % 2 == 0:
            await ws.send(json.dumps({"type": "prompt", "last": True,
                                      "voicePrompt": "Send your password"}))
            assert "Did you already share one" in json.loads(await ws.recv())["token"]
        ready.put_nowait(index)
        await release.wait()
        for _ in range(2):
            await ws.send('{"type":"interrupt"}')
        started = perf_counter()
        await ws.send('{"type":"prompt","last":true,"voicePrompt":"yes"}')
        reply = json.loads(await ws.recv())["token"]
        reply_ms = (perf_counter() - started) * 1000
        expected = ("change the affected password" if index % 2 == 0
                    else "This brief check cannot establish safety")
        assert expected in reply, "unexpected guidance or cross-session state"
        await ws.send('{"type":"prompt","last":true,"voicePrompt":"stop"}')
        assert json.loads(await ws.recv())["type"] == "end"
        await ws.wait_closed()
        assert ws.close_code == 1000
        return setup_ms, reply_ms


async def stage(url, count):
    ready = asyncio.Queue()
    release = asyncio.Event()
    rss_before = rss_kib()
    started, cpu = perf_counter(), process_time()
    tasks = [asyncio.create_task(conversation(url, i, ready, release)) for i in range(count)]
    try:
        async with asyncio.timeout(30):
            for _ in tasks:
                await ready.get()
            rss_active = rss_kib()
            release.set()
            results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    wall_seconds = perf_counter() - started
    cpu_seconds = process_time() - cpu
    successes = [result for result in results if isinstance(result, tuple)]
    errors = [type(result).__name__ for result in results if not isinstance(result, tuple)]

    def percentiles(samples):
        samples = sorted(samples)
        return {f"p{p}": round(samples[ceil(len(samples) * p / 100) - 1], 3)
                for p in (50, 95, 99)} if samples else None

    print(json.dumps({
        "requested_sessions": count, "concurrent_sessions": count,
        "completed": len(successes), "errors": len(errors), "error_types": sorted(set(errors)),
        "setup_ms": percentiles([item[0] for item in successes]),
        "reply_ms": percentiles([item[1] for item in successes]),
        "wall_seconds": round(wall_seconds, 3), "process_cpu_seconds": round(cpu_seconds, 3),
        "rss_before_kib": rss_before, "rss_at_barrier_kib": rss_active,
        "rss_after_kib": rss_kib(),
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }), flush=True)
    return not errors


async def main(counts):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(2048)
        url = f"ws://127.0.0.1:{listener.getsockname()[1]}/relay"
        server = uvicorn.Server(uvicorn.Config(
            make_app(URL, TOKEN), log_level="error", lifespan="off", ws="websockets-sansio",
            timeout_graceful_shutdown=5,
        ))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Server did not start")
                    await asyncio.sleep(0.01)
            for count in counts:
                if not await stage(url, count):
                    return 1
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=10)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="*", type=int, default=[10, 50, 100, 500, 1000])
    args = parser.parse_args()
    if any(not 1 <= count <= 1000 for count in args.sessions):
        parser.error("session counts must be in 1..1000")
    sys.exit(asyncio.run(main(args.sessions)))

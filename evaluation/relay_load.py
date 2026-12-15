"""Signed local WebSocket stress test. No Twilio resources are used."""
import argparse
import asyncio
import base64
import hmac
import json
from math import ceil
from pathlib import Path
import multiprocessing
import os
import socket
import sys
from time import perf_counter

import uvicorn
from websockets.asyncio.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twilio_relay import make_app
from evaluation.relay_memory import private_memory


URL = "wss://load.example.invalid/relay"
TOKEN = "synthetic-load-only"
SIGNATURE = base64.b64encode(hmac.digest(TOKEN.encode(), URL.encode(), "sha1")).decode()


def server_resources(pid):
    with open(f"/proc/{pid}/status", encoding="utf-8") as status:
        fields = dict(line.split(":", 1) for line in status if ":" in line)
    with open(f"/proc/{pid}/stat", encoding="utf-8") as stat:
        times = stat.read().rsplit(")", 1)[1].split()
    return {
        "rss_kib": int(fields["VmRSS"].split()[0]),
        "peak_rss_kib": int(fields["VmHWM"].split()[0]),
        "cpu_seconds": (int(times[11]) + int(times[12])) / os.sysconf("SC_CLK_TCK"),
        "fds": len(os.listdir(f"/proc/{pid}/fd")),
        **private_memory(pid),
    }


def serve(listener):
    server = uvicorn.Server(uvicorn.Config(
        make_app(URL, TOKEN), log_level="error", lifespan="off", ws="websockets-sansio",
        timeout_graceful_shutdown=5,
    ))
    asyncio.run(server.serve(sockets=[listener]))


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


async def stage(url, count, pid):
    ready = asyncio.Queue()
    release = asyncio.Event()
    before = server_resources(pid)
    started = perf_counter()
    tasks = [asyncio.create_task(conversation(url, i, ready, release)) for i in range(count)]
    try:
        async with asyncio.timeout(30):
            for _ in tasks:
                await ready.get()
            active = server_resources(pid)
            release.set()
            results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    wall_seconds = perf_counter() - started
    await asyncio.sleep(0.1)
    after = server_resources(pid)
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
        "wall_seconds": round(wall_seconds, 3),
        "server_cpu_seconds": round(after["cpu_seconds"] - before["cpu_seconds"], 3),
        "server_before": before, "server_at_barrier": active, "server_after": after,
    }), flush=True)
    return not errors


async def main(counts, seconds, interval):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(2048)
        url = f"ws://127.0.0.1:{listener.getsockname()[1]}/relay"
        server = multiprocessing.get_context("spawn").Process(target=serve, args=(listener,))
        server.start()
    try:
        async with asyncio.timeout(10):
            async with connect(url, additional_headers={"X-Twilio-Signature": SIGNATURE}):
                pass
        deadline = perf_counter() + seconds
        while True:
            for count in counts:
                if not await stage(url, count, server.pid):
                    return 1
            if perf_counter() >= deadline:
                break
            await asyncio.sleep(interval)
    finally:
        if server.is_alive():
            server.terminate()
        await asyncio.to_thread(server.join, 10)
        if server.is_alive():
            server.kill()
            await asyncio.to_thread(server.join)
        server.close()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="*", type=int, default=[10, 50, 100, 500, 1000])
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()
    if any(not 1 <= count <= 1000 for count in args.sessions):
        parser.error("session counts must be in 1..1000")
    if not 0 <= args.seconds <= 7200 or not 0 <= args.interval <= 60:
        parser.error("seconds must be in 0..7200 and interval in 0..60")
    sys.exit(asyncio.run(main(args.sessions, args.seconds, args.interval)))

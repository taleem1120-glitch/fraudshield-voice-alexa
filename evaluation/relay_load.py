"""Signed local WebSocket stress test. No Twilio resources are used."""
import argparse
import asyncio
import base64
import hmac
import gc
import json
from math import ceil
from pathlib import Path
import multiprocessing
import os
import socket
import sys
import tracemalloc
from time import perf_counter

import uvicorn
from websockets.asyncio.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twilio_relay import MAX_FRAME, RelaySession, make_app
from evaluation.relay_memory import private_memory
from evaluation.relay_barrier import require, wait_for_ready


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


def python_sample():
    """Profile live Python allocations; collection changes the workload."""
    if not tracemalloc.is_tracing():
        raise RuntimeError("Python allocation profiling is disabled")
    before, peak = tracemalloc.get_traced_memory()
    sessions_before = sum(isinstance(obj, RelaySession) for obj in gc.get_objects())
    collected = gc.collect()
    after, _ = tracemalloc.get_traced_memory()
    sessions_after = sum(isinstance(obj, RelaySession) for obj in gc.get_objects())
    return {"traced_before_gc_bytes": before, "traced_after_gc_bytes": after,
            "traced_peak_bytes": peak, "live_sessions_before_gc": sessions_before,
            "live_sessions_after_gc": sessions_after, "gc_collected": collected}


async def profile_requests(conn):
    while True:
        if conn.poll():
            try:
                conn.recv()
                conn.send(python_sample())
            except (EOFError, BrokenPipeError):
                return
        await asyncio.sleep(0.02)


def serve(listener, profile_conn=None):
    server = uvicorn.Server(uvicorn.Config(
        make_app(URL, TOKEN), log_level="error", lifespan="off", ws="websockets-sansio",
        timeout_graceful_shutdown=5, ws_max_size=MAX_FRAME, ws_per_message_deflate=False,
    ))
    async def run():
        if profile_conn is None:
            await server.serve(sockets=[listener])
            return
        tracemalloc.start(1)
        profiler = asyncio.create_task(profile_requests(profile_conn))
        try:
            await server.serve(sockets=[listener])
        finally:
            profiler.cancel()
            await asyncio.gather(profiler, return_exceptions=True)
            tracemalloc.stop()
            profile_conn.close()

    asyncio.run(run())


async def conversation(url, index, ready, release):
    async with connect(url, additional_headers={"X-Twilio-Signature": SIGNATURE},
                       open_timeout=15, close_timeout=2) as ws:
        started = perf_counter()
        await ws.send(json.dumps({"type": "setup", "callSid": f"CA{index:032x}"}))
        require(json.loads(await ws.recv())["type"] == "text", "setup response missing")
        setup_ms = (perf_counter() - started) * 1000
        if index % 2 == 0:
            await ws.send(json.dumps({"type": "prompt", "last": True,
                                      "voicePrompt": "Send your password"}))
            require("Did you already share one" in json.loads(await ws.recv())["token"], "credential guidance missing")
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
        require(expected in reply, "unexpected guidance or cross-session state")
        await ws.send('{"type":"prompt","last":true,"voicePrompt":"stop"}')
        require(json.loads(await ws.recv())["type"] == "end", "end response missing")
        await ws.wait_closed()
        require(ws.close_code == 1000, "unexpected close code")
        return setup_ms, reply_ms


async def stage(url, count, pid, profile_conn=None):
    ready = asyncio.Queue()
    release = asyncio.Event()
    before = server_resources(pid)
    started = perf_counter()
    tasks = [asyncio.create_task(conversation(url, i, ready, release)) for i in range(count)]
    try:
        async with asyncio.timeout(30):
            await wait_for_ready(tasks, ready)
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
    profile = None
    if profile_conn is not None:
        profile_conn.send("sample")
        if not await asyncio.to_thread(profile_conn.poll, 10):
            raise TimeoutError("Python allocation profile unavailable")
        profile = profile_conn.recv()
        profile["server_after_gc"] = server_resources(pid)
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
        **({"python_profile": profile} if profile is not None else {}),
    }), flush=True)
    return not errors


async def main(counts, seconds, interval, profile_python=False):
    ctx = multiprocessing.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe() if profile_python else (None, None)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(2048)
        url = f"ws://127.0.0.1:{listener.getsockname()[1]}/relay"
        server = ctx.Process(target=serve, args=(listener, child_conn))
        server.start()
        if child_conn is not None:
            child_conn.close()
    try:
        async with asyncio.timeout(10):
            async with connect(url, additional_headers={"X-Twilio-Signature": SIGNATURE}):
                pass
        deadline = perf_counter() + seconds
        while True:
            for count in counts:
                if not await stage(url, count, server.pid, parent_conn):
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
        if parent_conn is not None:
            parent_conn.close()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="*", type=int, default=[10, 50, 100, 500, 1000])
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--profile-python", action="store_true",
                        help="profile child Python allocations and force GC after each batch; not a latency benchmark")
    args = parser.parse_args()
    if any(not 1 <= count <= 1000 for count in args.sessions):
        parser.error("session counts must be in 1..1000")
    if not 0 <= args.seconds <= 7200 or not 0 <= args.interval <= 60:
        parser.error("seconds must be in 0..7200 and interval in 0..60")
    sys.exit(asyncio.run(main(args.sessions, args.seconds, args.interval, args.profile_python)))

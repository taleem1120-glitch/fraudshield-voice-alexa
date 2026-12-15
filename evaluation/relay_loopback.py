"""Exercise the entire simulated Twilio conversation over loopback WebSockets."""
import asyncio
import base64
import hashlib
import hmac
import json
import socket
from math import ceil
import sys
from pathlib import Path
from time import perf_counter

import uvicorn
from websockets.asyncio.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twilio_relay import make_app


async def main():
    public_url = "wss://relay.example.invalid/relay"
    token = "loopback-fixture-only"
    signature = base64.b64encode(
        hmac.digest(token.encode(), public_url.encode(), hashlib.sha1)
    ).decode()
    latencies = []

    scenarios = [
        [
            ("طلب مني", "ما نوع"),
            ("رمز التحقق", "لا تشارك"),
            ("ما أدري", "راجع نشاط الحساب"),
        ],
        [
            ("طلب مني", "ما نوع"),
            ("English please", "What type"),
            ("   ", "Please describe"),
            ("رمممز التحقققق", "Did you already share one"),
            ("no", "official"),
        ],
    ]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            make_app(public_url, token), log_level="error", lifespan="off",
            ws="websockets-sansio",
        ))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Loopback server exited during startup")
                    await asyncio.sleep(0.01)
            url = f"ws://127.0.0.1:{port}/relay"
            for run in range(10):
                async with asyncio.timeout(5), connect(
                    url, additional_headers={"X-Twilio-Signature": signature},
                ) as ws:
                    async def exchange(event):
                        start = perf_counter()
                        await ws.send(json.dumps(event))
                        reply = json.loads(await ws.recv())
                        latencies.append((perf_counter() - start) * 1000)
                        return reply

                    setup = {"type": "setup", "callSid": "CA" + f"{run:032x}"}
                    assert (await exchange(setup))["type"] == "text"
                    for speech, expected in scenarios[run % len(scenarios)]:
                        reply = await exchange({"type": "prompt", "last": True, "voicePrompt": speech})
                        assert reply["type"] == "text" and reply["last"] is True
                        assert expected in reply["token"]
                    end = await exchange({"type": "prompt", "last": True, "voicePrompt": "توقف"})
                    assert end["type"] == "end"
                    await ws.wait_closed()
                    assert ws.close_code == 1000
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=5)

    ordered = sorted(latencies)
    print(json.dumps({
        "scope": "synthetic transcript frames over loopback; no speech or Twilio call",
        "sessions": 10,
        "round_trips_ms": [round(value, 3) for value in latencies],
        "round_trip_percentiles_ms": {
            f"p{percent}": round(ordered[ceil(percent * len(ordered) / 100) - 1], 3)
            for percent in (50, 95, 99)
        },
    }))


if __name__ == "__main__":
    asyncio.run(main())

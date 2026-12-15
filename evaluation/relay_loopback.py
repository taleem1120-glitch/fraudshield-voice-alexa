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
    interruption_latencies = []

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
                    reply = await exchange({
                        "type": "prompt", "last": True, "voicePrompt": "Send your password",
                    })
                    assert reply["interruptible"] is True
                    start = perf_counter()
                    await ws.send(json.dumps({
                        "type": "interrupt", "utteranceUntilInterrupt": "Synthetic guidance",
                        "durationUntilInterruptMs": 120,
                    }))
                    await ws.send(json.dumps({
                        "type": "interrupt", "utteranceUntilInterrupt": "",
                        "durationUntilInterruptMs": 40,
                    }))
                    await ws.send(json.dumps({
                        "type": "prompt", "last": False, "voicePrompt": "y",
                    }))
                    reply = await exchange({
                        "type": "prompt", "last": True, "voicePrompt": "yes",
                    })
                    interruption_latencies.append((perf_counter() - start) * 1000)
                    guidance = "غيّر كلمة المرور" if run % 2 == 0 else "password"
                    assert guidance in reply["token"]
                    end = await exchange({"type": "prompt", "last": True, "voicePrompt": "توقف"})
                    assert end["type"] == "end"
                    await ws.wait_closed()
                    assert ws.close_code == 1000
            async with asyncio.timeout(5):
                headers = {"X-Twilio-Signature": signature}
                async with connect(url, additional_headers=headers) as interrupted:
                    await interrupted.send(json.dumps(setup))
                    await interrupted.recv()
                    await interrupted.send(json.dumps({
                        "type": "prompt", "last": True, "voicePrompt": "Send your password",
                    }))
                    assert "Did you already share one" in json.loads(await interrupted.recv())["token"]
                    interrupted.transport.abort()
                async with connect(url, additional_headers=headers) as fresh:
                    await fresh.send(json.dumps(setup))
                    await fresh.recv()
                    await fresh.send(json.dumps({
                        "type": "prompt", "last": True, "voicePrompt": "yes",
                    }))
                    assert "This brief check cannot establish safety" in json.loads(await fresh.recv())["token"]
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=5)

    def percentiles(samples):
        ordered = sorted(samples)
        return {
            f"p{percent}": round(ordered[ceil(percent * len(ordered) / 100) - 1], 3)
            for percent in (50, 95, 99)
        }

    print(json.dumps({
        "scope": "synthetic transcript frames over loopback; no speech or Twilio call",
        "completed_conversations": 10,
        "disconnect_and_reconnect_checks": 1,
        "round_trips_ms": [round(value, 3) for value in latencies],
        "round_trip_percentiles_ms": percentiles(latencies),
        "simulated_interrupt_to_reply_percentiles_ms": percentiles(interruption_latencies),
    }))


if __name__ == "__main__":
    asyncio.run(main())

"""Verify local transport limits with synthetic signed clients; no external calls."""
import asyncio
import json
import multiprocessing
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation.relay_load import SIGNATURE, serve
from twilio_relay import MAX_FRAME
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed


def check(condition, message):
    if not condition:
        raise AssertionError(message)


async def validate(url):
    async with connect(url, additional_headers={"X-Twilio-Signature": SIGNATURE},
                       open_timeout=10, close_timeout=2) as ws:
        check(not ws.response.headers.get_all('Sec-WebSocket-Extensions'),
              'compression unexpectedly negotiated')
        setup = json.dumps({'type': 'setup', 'callSid': 'CA' + '0'*32})
        await ws.send(setup)
        check(json.loads(await ws.recv())['type'] == 'text', 'setup failed')
        payload = json.dumps({'type': 'prompt', 'last': True, 'voicePrompt': 'hello', 'padding': ''})
        frame = payload.replace('""', '"' + 'x' * (MAX_FRAME - len(payload.encode())) + '"')
        check(len(frame.encode()) == MAX_FRAME, 'fixture size mismatch')
        await ws.send(frame)
        check(json.loads(await ws.recv())['type'] == 'text', 'boundary frame rejected')
        await ws.send(frame + ' ')
        try:
            await ws.recv()
        except ConnectionClosed as exc:
            check(exc.rcvd is not None and exc.rcvd.code == 1009,
                  'oversized frame was not rejected by transport with 1009')
        else:
            raise AssertionError('oversized frame accepted')
    async with connect(url, additional_headers={"X-Twilio-Signature": SIGNATURE},
                       open_timeout=10, close_timeout=2) as ws:
        await ws.send(setup)
        check(json.loads(await ws.recv())['type'] == 'text', 'new session failed')
        await ws.send('{"type":"prompt","last":true,"voicePrompt":"stop"}')
        check(json.loads(await ws.recv())['type'] == 'end', 'new session end failed')
        await ws.wait_closed()
        check(ws.close_code == 1000, 'unexpected normal closure')


async def main():
    ctx = multiprocessing.get_context('spawn')
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(128)
        url = f'ws://127.0.0.1:{listener.getsockname()[1]}/relay'
        server = ctx.Process(target=serve, args=(listener,))
        server.start()
    try:
        async with asyncio.timeout(20):
            await validate(url)
        print('PASS: compression disabled, exact 8192-byte frame accepted, 8193-byte frame rejected at transport, next session healthy')
    finally:
        if server.is_alive():
            server.terminate()
        await asyncio.to_thread(server.join, 5)
        if server.is_alive():
            server.kill()
            await asyncio.to_thread(server.join)
        server.close()


if __name__ == '__main__':
    asyncio.run(main())

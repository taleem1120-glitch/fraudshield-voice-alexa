import json
import unittest

from twilio_relay import make_app

PUBLIC_URL = "wss://voice.example.invalid/relay"
SETUP = {"type": "setup", "callSid": "CA" + "a" * 32}


def prompt(speech, last=True):
    return {"type": "prompt", "voicePrompt": speech, "last": last}


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def exchange(self, *messages, headers=None, path="/relay", query=b""):
        if headers is None:
            headers = [(b"x-twilio-signature", SIGNATURE)]
        frames = iter([{"type": "websocket.connect"}, *[
            {"type": "websocket.receive", "text": json.dumps(message)} for message in messages
        ], {"type": "websocket.disconnect"}])
        responses = []

        async def receive():
            return next(frames)

        async def send(message):
            responses.append(message)

        app = make_app(PUBLIC_URL, "fixture-only-auth")
        await app({"type": "websocket", "path": path, "headers": headers, "query_string": query},
                  receive, send)
        return responses

    @staticmethod
    def payloads(frames):
        return [json.loads(frame["text"]) for frame in frames if frame["type"] == "websocket.send"]

    async def test_credential_follow_up_and_stop_without_echo(self):
        frames = await self.exchange(SETUP, prompt("Send your OTP verification code 123456."),
                                     prompt("yes"), prompt("stop"))
        outputs = self.payloads(frames)
        self.assertEqual(frames[0]["type"], "websocket.accept")
        self.assertIn("Do not say the code", outputs[1]["token"])
        self.assertIn("change the affected password", outputs[2]["token"])
        self.assertEqual(outputs[-1]["type"], "end")
        self.assertNotIn("123456", json.dumps(outputs))

    async def test_investment_partial_prompt_and_interrupt(self):
        outputs = self.payloads(await self.exchange(
            SETUP, prompt("partial", False), prompt("Guaranteed profits, send USDT"),
            {"type": "interrupt"}, prompt("yes")))
        self.assertEqual(len(outputs), 3)
        self.assertIn("Pause the payment", outputs[1]["token"])
        self.assertIn("Stop all additional payments", outputs[2]["token"])

    async def test_rejects_absent_modified_duplicate_signature_and_ambiguous_route(self):
        for kwargs in ({"headers": []}, {"headers": [(b"x-twilio-signature", b"wrong")]},
                       {"headers": [(b"x-twilio-signature", SIGNATURE)] * 2},
                       {"path": "/other"}, {"query": b"x=1"}):
            self.assertEqual(await self.exchange(SETUP, **kwargs),
                             [{"type": "websocket.close", "code": 1008}])

    async def test_requires_setup_and_bounded_prompt(self):
        for events in ((prompt("call"),), (SETUP, SETUP), (SETUP, prompt("x" * 1001)),
                       (SETUP, prompt("x", "true")), ({"type": "setup", "callSid": []},)):
            self.assertEqual((await self.exchange(*events))[-1],
                             {"type": "websocket.close", "code": 1008})

    async def test_call_state_isolated(self):
        await self.exchange(SETUP, prompt("Send your password"))
        outputs = self.payloads(await self.exchange(SETUP, prompt("yes")))
        self.assertIn("cannot establish safety", outputs[1]["token"])

    def test_production_style_configuration_requires_auth_and_wss(self):
        for url, token in ((PUBLIC_URL, ""), ("ws://example.invalid/relay", "x"),
                           (PUBLIC_URL + "?x=1", "x")):
            with self.assertRaises(ValueError):
                make_app(url, token)


SIGNATURE = b"8DScXlAFjtFNFiFRiPNqSsDXdUw="

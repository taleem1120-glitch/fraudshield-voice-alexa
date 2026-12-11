"""Fail-closed ASGI transport for FraudShield's offline triage core."""
import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
from urllib.parse import urlsplit

from agentic import follow_up_advice, triage

MAX_FRAME = 8192
MAX_PROMPT = 1000
MAX_FRAMES = 64
CALL_SID = re.compile(r"CA[0-9a-fA-F]{32}\Z", re.ASCII)
INTRO = ("This is FraudShield Voice. Describe a suspicious message without saying any "
         "password, verification code, account number or name. Say stop to end.")


class RelaySession:
    def __init__(self):
        self.started = False
        self.pending = None

    def handle(self, message):
        if not isinstance(message, dict):
            raise ValueError("Invalid event")
        kind = message.get("type")
        if kind == "setup":
            sid = message.get("callSid")
            if self.started or not isinstance(sid, str) or not CALL_SID.fullmatch(sid):
                raise ValueError("Invalid setup")
            self.started = True
            return INTRO
        if not self.started:
            raise ValueError("Setup required")
        if kind in {"interrupt", "dtmf", "error"}:
            return None
        if kind != "prompt" or not isinstance(message.get("last"), bool):
            raise ValueError("Invalid prompt")
        speech = message.get("voicePrompt")
        if not isinstance(speech, str) or len(speech) > MAX_PROMPT:
            raise ValueError("Invalid transcript")
        if not message["last"]:
            return None
        speech = speech.strip()
        if not speech:
            return "Please describe the suspicious request, without personal details."
        choice = speech.casefold().rstrip(".!?")
        if choice in {"stop", "end call", "goodbye"}:
            return {"type": "end", "handoffData": "{}"}
        if self.pending and choice in {"yes", "no", "not sure"}:
            report = self.pending
            self.pending = None
            selections = {
                "credential_request": {"yes": "Yes, I shared it", "no": "No, I did not share it"},
                "investment_offer": {"yes": "Yes, I sent money", "no": "No money sent"},
            }
            selection = selections[report["agent_route"]].get(choice, "I'm not sure")
            return follow_up_advice(report, selection) + " Say stop to end."
        report = triage(speech)
        route = report.get("agent_route")
        level = report.get("risk_level")
        self.pending = {"agent_route": route} if route in {"credential_request", "investment_offer"} else None
        if route == "credential_request":
            return ("Do not share verification codes or passwords. Use your provider's official app. "
                    "Did you already share one? Say yes, no, or not sure. Do not say the code.")
        if route == "investment_offer":
            return ("Pause the payment and verify the recipient independently. Did you already send money? "
                    "Say yes, no, or not sure. Do not say any financial details.")
        if level in {"High", "Medium"}:
            return "This request has warning signs. Verify it through an independent, official contact. Say stop to end."
        return ("This brief check cannot establish safety. Verify unexpected requests using the official "
                "app or website. Say stop to end.")


def make_app(public_url, auth_token):
    url = urlsplit(public_url)
    if (url.scheme != "wss" or not url.hostname or url.username or url.password
            or url.query or url.fragment or url.path != "/relay" or not auth_token):
        raise ValueError("Configure the public wss:// host with the /relay path and a Twilio auth token")
    # ConversationRelay signs the externally configured WebSocket URL.
    signature = base64.b64encode(hmac.new(auth_token.encode(), public_url.encode(), hashlib.sha1).digest())

    async def relay(scope, receive, send):
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 404, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            return
        if scope["type"] != "websocket":
            return
        opening = await receive()
        headers = [value for name, value in scope.get("headers", []) if name.lower() == b"x-twilio-signature"]
        if (opening["type"] != "websocket.connect" or scope.get("path") != "/relay"
                or scope.get("query_string") or len(headers) != 1
                or not hmac.compare_digest(headers[0], signature)):
            await send({"type": "websocket.close", "code": 1008})
            return
        await send({"type": "websocket.accept"})
        session = RelaySession()
        for _ in range(MAX_FRAMES):
            try:
                frame = await asyncio.wait_for(receive(), timeout=60)
                if frame["type"] == "websocket.disconnect":
                    return
                raw = frame.get("text")
                if not isinstance(raw, str) or len(raw.encode()) > MAX_FRAME:
                    raise ValueError("Unexpected frame size or encoding")
                response = session.handle(json.loads(raw))
            except (TimeoutError, ValueError, RecursionError):
                await send({"type": "websocket.close", "code": 1008})
                return
            if isinstance(response, dict):
                await send({"type": "websocket.send", "text": json.dumps(response)})
                await send({"type": "websocket.close", "code": 1000})
                return
            if response:
                await send({"type": "websocket.send", "text": json.dumps({
                    "type": "text", "token": response, "last": True, "interruptible": True
                })})
        await send({"type": "websocket.close", "code": 1008})

    return relay


def create_app():
    return make_app(os.environ.get("TWILIO_RELAY_URL", ""), os.environ.get("TWILIO_AUTH_TOKEN", ""))

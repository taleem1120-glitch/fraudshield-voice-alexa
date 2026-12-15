"""Fail-closed ASGI transport for FraudShield's offline triage core."""
import asyncio
import base64
import hashlib
import hmac
import json
import math
import os
import re
import sqlite3
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from agentic import follow_up_advice, triage
from arabic_context import CREDENTIAL, INCOMPLETE_REQUEST, contextual_intent, private_credential_change
from trial_budget import TrialBudget
from voice_intent import ARABIC, MODEL, words

MAX_FRAME = 8192
MAX_JSON_DEPTH = 12
MAX_IDLE_SECONDS = 60
MAX_TRANSPORT_SECONDS = 5
MAX_SESSION_SECONDS = 300
MAX_PROMPT = 1000
MAX_FRAMES = 64
MAX_TRIAL_CALLS = 40
MAX_CONCURRENT_CONNECTIONS = 4
CALL_SID = re.compile(r"CA[0-9a-fA-F]{32}\Z", re.ASCII)
INTRO = ("This is FraudShield Voice. Describe a suspicious message without saying any "
         "password, verification code, account number or name. Say stop to end.")


AR_GUIDANCE = {
    "intro": "هذه خدمة فروود شيلد فويس. صف الرسالة المشبوهة دون ذكر رمز أو كلمة مرور أو بيانات شخصية. قل توقف للإنهاء.",
    "empty": "صف الطلب المشبوه دون ذكر تفاصيل شخصية.",
    "credential_request": "لا تشارك رمز التحقق أو كلمة المرور. افتح تطبيق الجهة الرسمي. هل شاركت الرمز؟ قل نعم أو لا أو لا أعلم، ولا تذكر الرمز.",
    "investment_offer": "أوقف التحويل وتحقق من الجهة عبر مصدر مستقل. هل أرسلت مالاً؟ قل نعم أو لا أو لا أعلم، ولا تذكر بيانات مالية.",
    "risk": "توجد إشارات تستحق الانتباه. تحقق من الطلب عبر قناة رسمية مستقلة. قل توقف للإنهاء.",
    "general": "هذا الفحص لا يثبت أن الطلب آمن. تحقق من الطلب المفاجئ عبر التطبيق أو الموقع الرسمي. قل توقف للإنهاء.",
    "credential_request_yes": "غيّر كلمة المرور عبر الموقع الرسمي، وراجع الجلسات النشطة، واتصل بفريق الاحتيال لدى الجهة.",
    "credential_request_no": "لا ترد على المرسل ولا تشارك أي رمز. راجع الحساب عبر التطبيق الرسمي.",
    "credential_request_not sure": "راجع نشاط الحساب عبر التطبيق الرسمي، واتصل بدعم الجهة عبر قناة موثوقة. لا تذكر أي رمز.",
    "investment_offer_yes": "أوقف المدفوعات الإضافية، واحتفظ بالسجلات، واتصل بمصرفك عبر رقمه الرسمي.",
    "investment_offer_no": "لا تحول الأموال ولا تدفع رسوم سحب. تحقق من الجهة عبر مصدر مستقل.",
    "investment_offer_not sure": "راجع سجل التحويلات عبر تطبيق المصرف الرسمي، واحتفظ بالسجلات. لا ترسل أموالاً إضافية قبل التحقق.",
}
AR_ANSWERS = {
    "نعم": "yes", "اي": "yes", "ايوه": "yes", "اي نعم": "yes",
    "لا": "no", "كلا": "no", "لا اعلم": "not sure", "لست متاكدا": "not sure",
    "ما ادري": "not sure", "ما اعرف": "not sure",
}
EN_FOLLOW_UP = {
    "credential_request": (
        "Do not share verification codes or passwords. Use your provider's official app. "
        "Did you already share one? Say yes, no, or not sure. Do not say the code."
    ),
    "investment_offer": (
        "Pause the payment and verify the recipient independently. Did you already send money? "
        "Say yes, no, or not sure. Do not say any financial details."
    ),
}
LANGUAGE_COMMANDS = {
    "speak english": "en", "english please": "en", "تكلم بالانجليزي": "en",
    "speak arabic": "ar", "arabic please": "ar", "تكلم بالعربي": "ar",
}
AR_STOP = {"توقف", "انه المكالمة", "مع السلامة"}


def _unique_event_fields(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError("Duplicate JSON event field")
        fields[name] = value
    return fields


def _reject_json_constant(_token):
    raise ValueError("Invalid JSON event constant")


def _finite_event_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("Invalid JSON event number")
    return value


def _validate_event_depth(message):
    pending = [(message, 1)]
    while pending:
        value, depth = pending.pop()
        if isinstance(value, (list, dict)):
            if depth > MAX_JSON_DEPTH:
                raise ValueError("JSON event nesting limit exceeded")
            children = value.values() if isinstance(value, dict) else value
            pending.extend((child, depth + 1) for child in children)


class RelaySession:
    def __init__(self):
        self.started = False
        self.pending = None
        self.language = "en"
        self.language_explicit = False
        self.awaiting_request_detail = False

    def handle(self, message):
        if not isinstance(message, dict):
            raise ValueError("Invalid event")
        kind = message.get("type")
        if not isinstance(kind, str):
            raise ValueError("Invalid event type")
        if kind == "setup":
            sid = message.get("callSid")
            if self.started or not isinstance(sid, str) or not CALL_SID.fullmatch(sid):
                raise ValueError("Invalid setup")
            self.started = True
            params = message.get("customParameters")
            if isinstance(params, dict) and params.get("language") in ("ar", "ar-SA"):
                self.language = "ar"
            return AR_GUIDANCE["intro"] if self.language == "ar" else INTRO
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
        choice_ar = " ".join(words(speech))
        awaiting_detail = self.awaiting_request_detail
        self.awaiting_request_detail = False
        if choice_ar in LANGUAGE_COMMANDS:
            self.language = LANGUAGE_COMMANDS[choice_ar]
            self.language_explicit = True
            if self.pending:
                guidance = AR_GUIDANCE if self.language == "ar" else EN_FOLLOW_UP
                return guidance[self.pending["agent_route"]]
            return AR_GUIDANCE["intro"] if self.language == "ar" else INTRO
        if not self.language_explicit and ARABIC.search(speech):
            self.language = "ar"
        if not speech and self.language == "ar":
            return AR_GUIDANCE["empty"]
        if not speech:
            return "Please describe the suspicious request, without personal details."
        choice = speech.casefold().rstrip(".!?")
        choice = AR_ANSWERS.get(choice_ar, choice)
        if choice in {"stop", "end call", "goodbye"} or choice_ar in AR_STOP:
            return {"type": "end", "handoffData": "{}"}
        if self.pending and choice in {"yes", "no", "not sure"}:
            report = self.pending
            self.pending = None
            if self.language == "ar":
                return AR_GUIDANCE[f"{report['agent_route']}_{choice}"]
            selections = {
                "credential_request": {"yes": "Yes, I shared it", "no": "No, I did not share it"},
                "investment_offer": {"yes": "Yes, I sent money", "no": "No money sent"},
            }
            selection = selections[report["agent_route"]].get(choice, "I'm not sure")
            return follow_up_advice(report, selection) + " Say stop to end."
        report = triage(speech)
        route = report.get("agent_route")
        level = report.get("risk_level")
        if route == "credential_request" and level == "Low" and private_credential_change(choice_ar):
            route = None
        if route not in {"credential_request", "investment_offer"}:
            if awaiting_detail and CREDENTIAL.fullmatch(choice_ar):
                route = "credential_request"
            elif not self.pending and choice_ar in INCOMPLETE_REQUEST:
                self.awaiting_request_detail = True
                return ("ما نوع الشيء الذي طلبه منك؟ اذكر نوعه فقط دون ذكر أي رمز أو بيانات شخصية."
                        if self.language == "ar" else
                        "What type of information did they ask for? Name only the type, without any codes or personal details.")
        if route not in {"credential_request", "investment_offer"}:
            cue, self_service = contextual_intent(speech) if ARABIC.search(speech) else (None, False)
            predicted = cue or (None if self_service else MODEL.predict(speech))
            if predicted in {"credential_request", "investment_offer"}:
                route = predicted
        self.pending = {"agent_route": route} if route in {"credential_request", "investment_offer"} else None
        if self.language == "ar":
            if self.pending:
                return AR_GUIDANCE[route]
            return AR_GUIDANCE["risk" if level in {"High", "Medium"} else "general"]
        if route in EN_FOLLOW_UP:
            return EN_FOLLOW_UP[route]
        if level in {"High", "Medium"}:
            return "This request has warning signs. Verify it through an independent, official contact. Say stop to end."
        return ("This brief check cannot establish safety. Verify unexpected requests using the official "
                "app or website. Say stop to end.")


def make_app(public_url, auth_token, *, call_limit=MAX_TRIAL_CALLS, ledger_path=":memory:"):
    if type(call_limit) is not int or not 1 <= call_limit <= MAX_TRIAL_CALLS:
        raise ValueError("Set an explicit development call limit within the configured bounds")
    url = urlsplit(public_url)
    if (url.scheme != "wss" or not url.hostname or url.username or url.password
            or url.query or url.fragment or url.path != "/relay" or not auth_token):
        raise ValueError("Configure the public wss:// host with the /relay path and a Twilio auth token")
    # ConversationRelay signs the externally configured WebSocket URL.
    signature = base64.b64encode(hmac.new(auth_token.encode(), public_url.encode(), hashlib.sha1).digest())

    budget = TrialBudget(ledger_path, call_limit, auth_token, MAX_CONCURRENT_CONNECTIONS,
                         MAX_SESSION_SECONDS + 3 * MAX_TRANSPORT_SECONDS)

    async def dispatch(scope, receive, send):
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 404, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            return
        if scope["type"] != "websocket":
            return
        opening = await asyncio.wait_for(receive(), timeout=MAX_TRANSPORT_SECONDS)
        headers = [value for name, value in scope.get("headers", []) if name.lower() == b"x-twilio-signature"]
        if (opening["type"] != "websocket.connect" or scope.get("path") != "/relay"
                or scope.get("query_string") or len(headers) != 1
                or not hmac.compare_digest(headers[0], signature)):
            await send({"type": "websocket.close", "code": 1008})
            return
        try:
            lease = budget.reserve()
        except sqlite3.Error:
            lease = None
        if lease is None:
            await send({"type": "websocket.close", "code": 1008})
            return
        try:
            await handle_socket(receive, send, lease)
        finally:
            try:
                budget.release(lease)
            except sqlite3.Error:
                # Expiry reclaims the lease if the ledger is temporarily unavailable.
                pass

    async def handle_socket(receive, send, lease):
        await send({"type": "websocket.accept"})
        session = RelaySession()
        deadline = monotonic() + MAX_SESSION_SECONDS
        for _ in range(MAX_FRAMES):
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            try:
                frame = await asyncio.wait_for(receive(), timeout=min(MAX_IDLE_SECONDS, remaining))
                if frame["type"] == "websocket.disconnect":
                    return
                raw = frame.get("text")
                if not isinstance(raw, str) or len(raw.encode()) > MAX_FRAME:
                    raise ValueError("Unexpected frame size or encoding")
                message = json.loads(raw, object_pairs_hook=_unique_event_fields,
                                     parse_constant=_reject_json_constant, parse_float=_finite_event_float)
                _validate_event_depth(message)
                response = session.handle(message)
                if message["type"] == "setup":
                    budget.admit(lease, message["callSid"])
            except (TimeoutError, ValueError, RecursionError, sqlite3.Error):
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

    async def relay(scope, receive, send):
        async def bounded_send(event):
            await asyncio.wait_for(send(event), timeout=MAX_TRANSPORT_SECONDS)

        try:
            await dispatch(scope, receive, bounded_send)
        except (TimeoutError, OSError):
            # A stalled or closed transport cannot reliably receive a close event.
            return

    return relay


def create_app():
    if os.environ.get("TWILIO_ISOLATED_TRIAL_APPROVED") != "yes":
        raise ValueError("The isolated Twilio live trial is disabled")
    limit = os.environ.get("TWILIO_TRIAL_CALL_LIMIT", "")
    if not re.fullmatch(r"[1-9][0-9]?", limit):
        raise ValueError("An explicit development call limit is required")
    ledger = Path(os.environ.get("TWILIO_TRIAL_LEDGER", ""))
    if not ledger.is_absolute() or not ledger.parent.is_dir() or ledger.is_dir():
        raise ValueError("Configure the trial ledger on a private persistent local volume")
    return make_app(os.environ.get("TWILIO_RELAY_URL", ""),
                    os.environ.get("TWILIO_AUTH_TOKEN", ""), call_limit=int(limit), ledger_path=str(ledger))

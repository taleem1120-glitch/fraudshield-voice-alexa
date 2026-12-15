# FraudShield Voice X | Twilio Voice AI Hackathon

An Arabic and English voice triage assistant for people who receive a suspicious request. It explains warning signs, asks a bounded follow-up question, and recommends independent verification or protective steps. A caller's account details and original transcript are unnecessary for the local classification outcome.

## Reproduce the offline build

Use Python 3.12. Run `python -m unittest discover -v`. For the loopback test, install `uvicorn==0.52.1` and `websockets==16.0` in an isolated environment, then run `python evaluation/relay_loopback.py`. The loopback harness binds to 127.0.0.1 only and uses synthetic text frames and a synthetic signature. Run both transcript benchmarks documented in TWILIO_DEVELOPMENT.md.

## Evidence against judging criteria

| Criterion | Acceptance evidence | Current result |
|---|---|---|
| Technological Implementation | Both speech profiles complete a real signed Twilio call with interruption recovery and timed server and speech responses. | Local signed WebSocket tests complete ten simulated conversations. Real voice, JavaScript SDK, streamed AI responses and STT/TTS remain unverified. |
| Design | Users can complete a scenario in either language, recover from interruption and exit. Measure success and first-response latency. | Five Arabic and five English simulations passed. The tested interruption event preserves pending context. Accessibility and speech usability require user testing. |
| Potential Impact | Compare independent labeling and user choice of safe next action in a blind evaluation. | Internal transcript metrics are reproducible. Independent impact evidence and audio data are pending. |
| Innovation / Idea | Demonstrate Arabic and English follow-up and explainable, bounded advice with no echo of sensitive input. | Existing local intent classifier and deterministic guidance have regression tests. Comparisons with competing services are pending. |
| Presentation | A public demonstration shows a complete real call and explains the audience, Twilio integration and limitations. | A draft script is in TWILIO_DEVELOPMENT.md. Recording and an independently accessible judge number remain pending. |

## Trial admission and spending

The deployed application factory refuses startup unless an isolated trial is approved explicitly and a call limit is configured. Use one worker with no auto-reload after account-specific cost and access checks. For an authorized pilot set `TWILIO_ISOLATED_TRIAL_APPROVED=yes` and `TWILIO_TRIAL_CALL_LIMIT` to the manually calculated number of sessions within budget, from 1 to 40. The other environment variables remain documented in TWILIO_DEVELOPMENT.md.

This local guard tracks admitted call counts for the running worker, rejects a repeated CallSid before offering advice, and caps accepted connections and session duration. It stores keyed identifiers in memory and does not store transcripts. Restarts reset the counters. A signed handshake is not a one-time token and rejected calls may already have incurred provider charges. An application-side cap does not cap Twilio billing. Verified provider-side limits, remaining credit, stop rules, and judge access are required before opening a live endpoint. No calls, provider resources or LLM billing were activated. The reported support case 30700826 and $25 credit remain unconfirmed.

## Official references

The rules place the promo request deadline at January 22, 2027 at noon PT and the submission deadline at January 25 at 5 PM PT. The latter is January 26 at 4 AM in Iraq. The rule for judge access extends to February 16 at 5 PM PT. Confirm account-specific credit use and trial restrictions before provisioning. Follow official Twilio protocol documentation for production integration.

- [Official rules](https://twilio.devpost.com/rules)
- [Voice JavaScript SDK and ConversationRelay tutorial](https://www.twilio.com/en-us/blog/developers/tutorials/product/voice-ai-conversationrelay-twilio-voice-sdk)
- [ConversationRelay WebSocket message reference](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages)

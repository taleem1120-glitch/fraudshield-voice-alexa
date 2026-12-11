# FraudShield Voice | Twilio development

The commercial branch retains the MIT-licensed Alexa simulation and adds a ConversationRelay WebSocket adapter. The adapter accepts setup and final speech events, applies the existing triage core and speaks fixed guidance. It keeps only the follow-up category in connection memory. Raw speech is not added to logs, persisted, forwarded to an LLM, or repeated in speech responses by this adapter. Twilio's own transcription and retention settings are separate. Use synthetic prompts during evaluation.

## Competition verification

The official Track 1 requires a real-time interactive voice AI agent or hotline connected to a Twilio number through Conversation Relay, Agent Connect, Media Streams, or Elastic SIP Trunking. Existing projects need significant changes during the submission window. The submission calls for a working project, text description, public open-source repository and a public YouTube demo showing the app functioning. Keep the video under three minutes and include the project's phone number as directed. The submission deadline is January 25, 2027 at 5 PM Pacific Time.

Conversation Relay is excluded from ordinary trial accounts. The rules describe an organizer promo code request route, with requests due January 22 at noon Pacific Time and subject to availability and credit terms. No promo code, phone number, or endpoint has been provisioned for this work. Only proceed with a verified zero-expenditure configuration. The current deterministic core and offline relay do not establish that the project meets the AI-orchestration or live-call judging requirements.

## Run and configure

Run tests with `python -m unittest discover -v`. The ASGI adapter uses only the standard library and existing project modules. For local operation use an ASGI server with WebSocket support, for example Uvicorn with websockets. The validated workspace had Uvicorn 0.52.1 and websockets 16.0.

Set `TWILIO_RELAY_URL` to the exact public `wss://…/relay` URL and set `TWILIO_AUTH_TOKEN` from a secret store. Keep development and production credentials separate. Start `uvicorn twilio_relay:create_app --factory --lifespan off --ws websockets --ws-max-size 8192 --no-access-log` behind TLS. The adapter validates the signature against the configured URL without trusting forwarded headers. It rejects queries, duplicate signature headers and invalid signatures. Validate the actual signed handshake at the intended isolated endpoint before accepting real calls. Bound concurrency and request rates at the ingress before opening a public endpoint.

Configure the isolated number's TwiML with `<Response><Connect><ConversationRelay url="wss://YOUR-DEV-HOST/relay"/></Connect></Response>`. Exercise credential and investment prompts, an interruption, independent calls, and stop. Verify the caller hears responses, measure latency, check provider retention, and record a real call before claiming contest readiness.

- [Official rules](https://twilio.devpost.com/rules)
- [ConversationRelay onboarding](https://www.twilio.com/docs/voice/conversationrelay/onboarding)
- [WebSocket messages](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages)

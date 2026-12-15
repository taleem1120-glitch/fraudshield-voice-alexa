# FraudShield Voice | Twilio development

The commercial branch retains the MIT-licensed Alexa simulation and adds a ConversationRelay WebSocket adapter. The adapter accepts setup and final speech events, applies the existing triage core and speaks fixed guidance. It keeps only the follow-up category in connection memory. Raw speech is not added to logs, persisted, forwarded to an LLM, or repeated in speech responses by this adapter. Twilio's own transcription and retention settings are separate. Use synthetic prompts during evaluation.

## Competition verification

The official Track 1 requires a real-time interactive voice AI agent or hotline connected to a Twilio number through Conversation Relay, Agent Connect, Media Streams, or Elastic SIP Trunking. Existing projects need significant changes during the submission window. The submission calls for a working project, text description, public open-source repository and a public YouTube demo showing the app functioning. Keep the video under three minutes and include the project's phone number as directed. The submission deadline is January 25, 2027 at 5 PM Pacific Time.

Conversation Relay is excluded from ordinary trial accounts. The rules describe an organizer promo code request route, with requests due January 22 at noon Pacific Time and subject to availability and credit terms. No promo code, phone number, or endpoint has been provisioned for this work. Only proceed with a verified zero-expenditure configuration. The current deterministic core and offline relay do not establish that the project meets the AI-orchestration or live-call judging requirements.

## Run and configure

Run tests with `python -m unittest discover -v`. The ASGI adapter uses only the standard library and existing project modules. For local operation use an ASGI server with WebSocket support, for example Uvicorn with websockets. The validated workspace had Uvicorn 0.52.1 and websockets 16.0.

With those versions installed, run `python evaluation/relay_loopback.py`.
It starts a server bound to loopback and verifies ten signed synthetic
sessions from setup through Arabic clarification, protective guidance,
follow-up and normal close. Reported timings measure local WebSocket
round trips for text frames. The test does not contact Twilio or use speech.

Set `TWILIO_RELAY_URL` to the exact public `wss://…/relay` URL and set `TWILIO_AUTH_TOKEN` from a secret store. Keep development and production credentials separate. Start `uvicorn twilio_relay:create_app --factory --lifespan off --ws websockets --ws-max-size 8192 --no-access-log` behind TLS. The adapter validates the signature against the configured URL without trusting forwarded headers. It rejects queries, duplicate signature headers and invalid signatures. Validate the actual signed handshake at the intended isolated endpoint before accepting real calls. Bound concurrency and request rates at the ingress before opening a public endpoint.

Configure the isolated number's TwiML with `<Response><Connect><ConversationRelay url="wss://YOUR-DEV-HOST/relay"/></Connect></Response>`. Exercise credential and investment prompts, an interruption, independent calls, and stop. Verify the caller hears responses, measure latency, check provider retention, and record a real call before claiming contest readiness.

- [Official rules](https://twilio.devpost.com/rules)
- [ConversationRelay onboarding](https://www.twilio.com/docs/voice/conversationrelay/onboarding)
- [WebSocket messages](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages)

## Bilingual model and safety routing

```mermaid
flowchart LR
    A[Caller] --> B[Twilio Conversation Relay]
    B --> C[Signed WebSocket and per-call state]
    C --> D[Deterministic triage]
    C --> E[Local intent model]
    D --> F[Allowlisted response selection]
    E --> F
    F --> B
```

The adapter runs a local multinomial Naive Bayes classifier trained from 24 repository-authored English and Arabic examples in `voice_intent.py`. It abstains on insufficient recognized terms or low model preference. Deterministic credential and investment routes take priority. The model selects a known intent only. It has no tool access, does not generate caller-facing text, and makes no provider calls. Existing English triage remains in place. Arabic and English guidance is written in the adapter. Call context stores the language and pending category only. Incomplete prompts and interrupt notifications leave the current question available.

Configure an appropriate Conversation Relay STT/TTS language in the isolated TwiML for each language trial. Bidirectional speech language switching and actual voice quality are unverified. This branch adds local model inference and a signed transport. It does not establish live Twilio or judging acceptance.

Run `python evaluation/voice_benchmark.py` for baseline and candidate confusion counts. The 24 probes are separate from the training examples and were authored for this project, not independently annotated. They exercise alert behavior on transcripts. They do not represent call audio, population accuracy or a stable performance claim. The candidate scored 6 TP, 3 FP, 6 FN and 9 TN. Arabic recall remains low on these probes and needs independent testing before a field pilot.

## Credit and judge access

The official credit form describes $25 equivalent in supported billing currencies. The rules require applying a promo code during account upgrade or to an already upgraded account. Trial signup does not require a card. No cardless upgrade or risk-free paid-account configuration was verified. The promo deadline is January 25, 2027 at 5 PM Pacific, while judge access must remain free and unrestricted through February 16, 2027 at 5 PM Pacific. This does not establish credit redemption, balance coverage through judging or an eligible unrestricted number.

Media Streams is permitted by the rules and listed among the trial's free units. It is a candidate for limited prototyping with a local speech stack. A judge-accessible zero-cost service, Arabic and English speech validation, and account-specific restrictions remain open. Agent Connect and Elastic SIP Trunking are also permitted. Their end-to-end zero-cost availability was not verified.

### Judge demonstration draft

- 0:00–0:20 | State the scam-triage problem and show the synthetic test number.
- 0:20–1:10 | Run a credential scam scenario, interrupt the answer and confirm follow-up guidance.
- 1:10–2:00 | Run a separate Arabic scenario using the corresponding speech profile, then end the call.
- 2:00–2:30 | Show the local model route and deterministic response boundary. Share only measured live latency and exclude sensitive information.

Before submitting, document where to call, language selection, synthetic phrases, expected outputs and the actual access window. Test the number independently from the entrant account. Document the new transport, bilingual guidance, local model and security tests as changes introduced during the hackathon period.

- [Organizer credit form](https://forms.gle/31np6HKwna7f36hx7)
- [Twilio trial terms](https://www.twilio.com/docs/usage/trials)

## Dialect evaluation and trial status

The current adapter recognizes contextual credential and payment requests across Arabic spellings, Iraqi and Gulf expressions, and mixed English–Arabic messages. A self-service cue suppresses only an additional Arabic model escalation when no request cue exists. Earlier deterministic safeguards take precedence. The project-owned dialect probes are separate from training, with no external annotator or audio transcription.

Run:
- `python evaluation/voice_benchmark.py` (the unchanged original transcript set)
- `python evaluation/voice_benchmark.py evaluation/voice_dialect_cases.json` (20 additional probes)
- `python evaluation/compare_models.py` (word versus character n-gram Naive Bayes, model-only)

Character n-grams are an offline experiment and are not selected by the call adapter. The small probe set is insufficient to decide deployment thresholds. Neither recall on lightly corrupted text nor precision in field calls has been established. The degraded-text probes are manually created variations, not measured speech-to-text errors.

The account owner reported an active trial with 75 voice minutes and a submitted $25 promotional credit request. Approval remains pending. Twilio trial documentation lists Media Streams free units. Trial restrictions and expiration still apply. A bidirectional Media Streams experiment would also need an approved local ASR/TTS stack, a signed WSS endpoint, verified trial caller eligibility and an explicit check of the console's remaining free quotas. No calls or account upgrades were performed. The contest credit expiry and separate judge-access obligation remain unresolved.

## Secure GitHub environment binding

When an approved isolated deployment is ready, in the fork open **Settings → Environments**, define a protected development environment, and restrict deployments to the authorized commercial branch. Under **Environment secrets**, add `TWILIO_AUTH_TOKEN` directly in GitHub. Under **Environment variables**, add the exact public WSS endpoint as `TWILIO_RELAY_URL`. If a later approved provisioning workflow genuinely needs the Account SID, store it in that environment and expose it only to the provisioning step. The relay itself does not need it.

Use a separately reviewed, manually dispatched workflow referencing that environment. Bind the secret with `${{ secrets.TWILIO_AUTH_TOKEN }}` and the endpoint with `${{ vars.TWILIO_RELAY_URL }}` as step environment variables, avoiding arguments, logs and artifacts. Offline CI does not need credentials. Do not paste values into tickets, chat, branch content, or workflow logs. Confirm ingress authorization, correct public URL, signed handshake, and remaining free trial limits before exercising the isolated number.

Obtain written confirmation from the organizer for judge access through February 16 before supplying a trial or promotional number. No purchase or upgrade is implied by these instructions.

An accepted relay session processes incoming frames for up to five minutes, with a sixty-second idle receive limit and the existing frame-count cap. Activity does not reset the overall deadline. A session that exceeds those limits closes without executing later prompts.

### Bilingual relay session

The local relay recognizes “English please”, “Speak English”, “Arabic
please”, “Speak Arabic”, “تكلم بالعربي”, and “تكلم بالانجليزي” as explicit
reply language choices. A switch during a pending credential or payment
question repeats the safety question in the chosen language without losing
its context. This changes response text. Recognition and synthesis voice
selection still depend on the Twilio configuration and require a live call
test before submission.

## Multilingual transcript regression

Compare the relay at `ab8800d` and this revision with
`python evaluation/voice_benchmark.py <path-to-cases>`. Compare the
`candidate` field across revisions. The script's `baseline` field is
the underlying triage core in each revision.

| Project-authored transcript set | Cases | False positives before / after | Detected positives before / after |
| --- | ---: | ---: | ---: |
| Original English and Arabic | 24 | 2 / 1 | 10 / 12 → 12 / 12 |
| Dialect and degraded text | 20 | 1 / 0 | 6 / 10 → 8 / 10 |
| English, Iraqi Arabic and Modern Standard Arabic extension | 24 | 2 / 0 | 11 / 12 → 12 / 12 |

The extension contains new synthetic text, with eight cases per language
group. It was authored in the same development cycle and has no independent
annotator. The test measures text triage on these scenarios. Audio quality,
independent detection accuracy and competitive comparison remain open.

The loopback also delivers consecutive simulated interruption events and
aborts one open connection. It verifies that the next connection starts
without the prior caller's follow-up state.

## Concurrent relay acceptance

Run `python evaluation/relay_load.py 10 50 100 500 1000 1000` on Linux
with the versions listed above. All clients remain connected at a barrier
before releasing the reply workload. Half have a pending credential
follow-up and half have no follow-up. The test verifies that each gets its
own expected reply after consecutive interruptions and then closes normally.

Local measurement at engine revision `387607f` with the load harness:

| Concurrent sessions | Completed | Reply P50 / P95 / P99 (ms) | CPU seconds | RSS after (MiB) |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 10 | 4.60 / 4.66 / 4.66 | 0.034 | 24.7 |
| 50 | 50 | 15.62 / 16.63 / 16.65 | 0.142 | 30.1 |
| 100 | 100 | 34.88 / 37.52 / 37.79 | 0.317 | 41.4 |
| 500 | 500 | 185.15 / 193.41 / 193.89 | 1.795 | 88.5 |
| 1000 | 1000 | 420.84 / 439.50 / 440.54 | 3.518 | 155.7 |
| 1000 repeat | 1000 | 350.02 / 385.92 / 386.18 | 2.663 | 164.6 |

CPU and RSS include the server and simulated clients in one process.
RSS after the repeated 1,000-session batch grew by about 9 MiB. A longer
run that separates client and server memory is needed to assess retention.
These are local text reply latencies under a burst, excluding telephony,
speech recognition and synthesis.

For independent evaluation, freeze the labeled dataset revision before
running `python evaluation/voice_benchmark.py <cases.json> --generalization-gate`.
The Wilson 95% recall lower bound must be at least 0.95 and the FPR upper
bound at most 0.05. The gate rejects missing positive or negative groups.
The existing dialect set fails this statistical gate despite having perfect
observed counts. Keep it as a regression set and report independent
generalization only with separately sourced, licensed and frozen data.

## Separate server resource measurements

The Linux load harness now launches the relay in a separate process and
samples only its CPU time, resident memory and file descriptors. For repeated
bursts, run `python evaluation/relay_load.py 100 500 1000 100 500 1000 100 500 1000`.
For a 30-minute soak, run `python evaluation/relay_load.py 100 --seconds 1800`.
Use 3600 or 7200 seconds for the longer runs. These workloads are local only.

The relay admits up to 1,024 signed WebSocket sessions per process. At
capacity it declines new upgrades without queuing application sessions.
A regression test verifies that disconnecting an admitted client releases
its slot. This is a process-level concurrency cap. Set separate ingress
limits for request rate and per-source abuse before hosted deployment.

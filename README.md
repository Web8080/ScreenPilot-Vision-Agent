<p align="center"><img src="assets/logo.png" alt="ScreenPilot logo" width="140"></p>

# ScreenPilot

Vision-powered computer-use agent that sees the screen, proposes one structured action at a time, and runs it only after a deny-by-default safety check.

![CI](https://github.com/Web8080/ScreenPilot-Vision-Agent/actions/workflows/ci.yml/badge.svg)
![Licence](https://img.shields.io/badge/licence-MIT-blue)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)

Status: prototype. The simulated desktop, safety policy, screen capture with downscale and redaction, structured action schema, brain, OpenRouter, Gemini and offline fake providers, coordinate mapping, and the PyAutoGUI adapter in dry-run mode are implemented and tested (90 tests). The see-think-act loop, approval gate UI and audit trail are roadmap items listed below. The real desktop adapter is mock tested and dry-run proven only, it has not run on a real machine yet.

## Problem and solution

An agent that can click and type anywhere is a liability. ScreenPilot treats safety as the product: dry run by default, human approval per consequential action, hard blocks that approval cannot override, allowlisted apps and domains per task, and screen content treated as data, never as instructions.

The agent takes a plain English task, screenshots the screen, asks a vision model for one structured next action (click, type, scroll, wait, done, coordinates normalized 0 to 1000), policy-checks it, executes it, and repeats until done or a hard cap is reached.

## Key features

- Deny-by-default safety policy: submit, send, delete, pay, purchase and install need human approval per action. Typing passwords, API keys or card numbers, terminal commands, and disabling security software are hard blocked.
- Simulated desktop with fictional UK screens (mail, invoices in GBP, settings, notes) and ground-truth state, so task success is checked by state, not by the model claiming done.
- Provider abstraction, one interface: OpenRouter with a pinned free vision model as default, Gemini AI Studio free tier as fallback through the google-genai SDK, offline fake provider for tests and CI. A shared live call budget caps and paces every live provider together, failed calls included.
- Brain with a fixed system instruction (screen content is data, not instructions), task, rendered history and screenshot, plus a response cache keyed by provider, model, screenshot hash, task and history so repeat runs do not spend free quota twice.
- Strict structured action schema: click, type, scroll, wait, done, coordinates 0 to 1000, unknown fields and out-of-range values rejected, never guessed.
- Screen capture with downscale to 1280 by 800 and optional redaction zones painted out before anything leaves the machine.
- Coordinate mapping from normalized 0 to 1000 to the primary monitor's logical size, so display scaling does not break clicks.
- PyAutoGUI adapter, dry run by default: live control needs an explicit live flag and `dry_run=False` in config, FAILSAFE on, PAUSE between actions, primary monitor only, and every action policy-checked inside the adapter so blocked actions cannot run and consequential actions need per-action approval.
- Every cap and threshold in one config file: step cap 15, wall-clock cap, live call cap inside free quota, temperature 0.

## Quick start

Requirements: Python 3.12 or later.

```bash
python -m pip install -e ".[dev]"
python -m pytest
python scripts/smoke_test.py
```

The smoke test captures a synthetic simulated-desktop screenshot, runs it through the brain with the offline fake provider, and executes the proposed action on the dry-run adapter, which touches nothing. It makes one live OpenRouter call only when a key is set, inside the configured call cap.

Optional extras: `pip install -e ".[desktop]"` for PyAutoGUI real desktop control, `pip install -e ".[gemini]"` for the Gemini provider SDK. Neither is needed for tests or the offline fake.

To enable the live provider, copy `.env.example` to `.env` and add your own free key:

```bash
cp .env.example .env
# then set OPENROUTER_API_KEY in .env, or export it in your shell
```

Keys live in the environment only, never in code. Free-tier providers may review or train on submitted images, so live testing here uses synthetic simulated-desktop screenshots only, never a real desktop.

## Configuration

All caps and thresholds live in `src/screenpilot/config.py`.

| Setting | Default | Meaning |
|---|---|---|
| `max_steps` | 15 | Hard step cap per run |
| `wall_clock_seconds` | 300 | Hard wall-clock cap per run |
| `live_call_cap` | 30 | Live provider calls per day, inside the 50 a day free quota |
| `temperature` | 0.0 | Deterministic model replies where supported |
| `dry_run` | True | No real desktop control without an explicit live flag |
| `coordinate_scale` | 1000 | Model coordinates are normalized 0 to 1000 |
| `screenshot_max_width` / `screenshot_max_height` | 1280 / 800 | Screenshots downscale to fit these bounds |
| `redaction_zones` | empty | Screen zones painted out before sending, normalized coordinates |
| `action_pause_seconds` | 0.5 | PyAutoGUI PAUSE between live actions |
| `gemini_model` | `gemini-2.5-flash` | Gemini AI Studio free tier fallback model |
| `openrouter_model` | `google/gemma-4-31b-it:free` | Pinned free vision model, verified against the live model list |
| `OPENROUTER_API_KEY` | empty | Environment only |
| `GEMINI_API_KEY` | empty | Environment only |

## System design

### High-Level Design

```mermaid
flowchart TB
    subgraph Client["Operator machine"]
        CLI["Command line and approval prompt, roadmap"]
        LOOP["See-think-act loop, roadmap"]
        CAPTURE["Capture, redact, downscale"]
        BRAIN["Brain, system instruction, history, cache"]
        POLICY["Safety policy, deny by default"]
        SIM["Simulated desktop, fictional screens"]
        ADAPTER["PyAutoGUI adapter, dry run default, primary monitor"]
    end
    subgraph Providers["Vision providers, HTTPS, synchronous"]
        OR["OpenRouter free vision model, default"]
        GEM["Gemini AI Studio free tier, fallback"]
        FAKE["Offline fake provider, tests and CI"]
    end
    CLI --> LOOP
    LOOP --> CAPTURE
    CAPTURE -->|"downscaled screenshot PNG"| BRAIN
    BRAIN -->|"task, history, screenshot, HTTPS"| OR
    BRAIN -->|"task, history, screenshot, HTTPS"| GEM
    BRAIN -->|"task, history, screenshot"| FAKE
    OR -->|"one JSON action"| POLICY
    GEM -->|"one JSON action"| POLICY
    FAKE -->|"one JSON action"| POLICY
    POLICY -->|"allow or approved"| SIM
    POLICY -->|"allow or approved"| ADAPTER
    POLICY -->|"block"| CLI
```

No database yet. Run state is in memory. The audit trail design (hash-linked records, screenshot hashes not screenshots) lands with the loop and will use SQLite, single file, no server. First bottleneck is provider latency and free quota, not local compute. Scaling path is more operators on separate machines, each with its own key and quota, never shared quota evasion.

### Low-Level Design

```mermaid
classDiagram
    class Config {
        +max_steps int
        +live_call_cap int
        +dry_run bool
        +api_key(provider) str
    }
    class Action {
        +type ActionType
        +x int
        +y int
        +text str
        +target_label str
        +validate(scale) list
    }
    class SafetyPolicy {
        +config Config
        +check(action) PolicyResult
    }
    class PolicyResult {
        +decision Decision
        +reason str
    }
    class VisionProvider {
        <<protocol>>
        +next_action(task, screenshot, history) ProviderReply
    }
    class OpenRouterProvider {
        +model str
        +calls int
        +available() bool
        +build_request(task, screenshot, history) dict
    }
    class GeminiProvider {
        +model str
        +available() bool
    }
    class FakeVisionProvider {
        +script list
        +calls int
    }
    class Brain {
        +provider VisionProvider
        +cache_hits int
        +decide(task, screenshot, history) ProviderReply
    }
    class HistoryEntry {
        +action_summary str
        +result str
        +render() str
    }
    class LiveCallBudget {
        +calls int
        +remaining int
        +reserve(provider) void
    }
    class Screenshot {
        +png bytes
        +width int
        +height int
        +sha256 str
    }
    class ScreenSize {
        +width int
        +height int
        +contains(x, y) bool
    }
    class PyAutoGuiAdapter {
        +dry_run bool
        +screen_size ScreenSize
        +capture() Screenshot
        +execute(action, approved) ExecutionResult
    }
    class SimulatedDesktop {
        +current str
        +click(x, y) Element
        +type_text(text) bool
        +render_png() bytes
    }
    class Screen {
        +screen_id str
        +title str
        +elements list
    }
    class Element {
        +label str
        +contains(x, y) bool
        +centre() tuple
    }
    VisionProvider <|.. OpenRouterProvider
    VisionProvider <|.. GeminiProvider
    VisionProvider <|.. FakeVisionProvider
    Brain --> VisionProvider
    Brain --> HistoryEntry
    Brain --> Screenshot
    OpenRouterProvider --> LiveCallBudget
    GeminiProvider --> LiveCallBudget
    PyAutoGuiAdapter --> SafetyPolicy
    PyAutoGuiAdapter --> ScreenSize
    PyAutoGuiAdapter --> Screenshot
    SafetyPolicy --> Config
    SafetyPolicy --> Action
    SafetyPolicy --> PolicyResult
    SimulatedDesktop --> Screen
    Screen --> Element
```

Patterns actually used: protocol-based provider abstraction, frozen dataclass config as single source of truth, policy object separating decision from execution, deterministic simulation with ground-truth state, adapter pattern over PyAutoGUI with an injectable backend, shared budget object for live call caps, response cache in the brain.

Design decisions: pinned free model id over the random free router, for repeatable runs. Normalized 0 to 1000 coordinates so display scaling does not break clicks. Policy checked before execution, never after. Rejected: letting the model execute directly, storing screenshots by default, paid providers.

## Security and governance

Threat model: prompt injection through screen content, a model proposing destructive actions, secret leakage through typing, and quota abuse. Controls implemented: deny by default, per-action human approval for consequential actions, hard blocks for secrets, shell and security tampering, app and domain allowlists, step and call caps, keys from environment only, secret scan in CI. Screen text telling the agent to ignore its task is data, and the resulting action is policy-checked like any other.

## AI design

Model architecture: no model is trained here. A hosted vision model receives a screenshot plus task and history, and returns one JSON action. Data: fictional simulated-desktop screens only, generated in code, no real user data, no training data. Training: none, pretrained hosted model called over HTTPS. Evaluation: simulated tasks checked against ground-truth state, fake-model and live-model results reported separately, never blended. MLOps: pinned model id, temperature 0, call budget enforced in code, offline fake fallback. AI governance: safety policy, human approval, hard blocks and audit design above.

## Testing

```bash
python -m pytest
```

90 tests cover policy decisions (allow, approval, hard block, allowlists), simulated desktop rendering and state transitions, action schema validation, capture downscale and redaction, coordinate mapping, brain system instruction, history and cache, OpenRouter and Gemini transports against mock clients (no live calls), shared live call budget cap and pacing, the PyAutoGUI adapter against a mock backend (dry run, live gating, failsafe and pause, approval and block enforcement, primary-monitor capture), config caps, and documentation drift (this README must keep its System design diagrams and Honest limitations section). CI runs the suite on Python 3.12 and 3.13 and scans for committed secrets.

## Honest limitations

- The desktop is simulated. Screens are fictional, rendered in code, with a small fixed set of apps. Success on the simulated desktop does not prove success on a real desktop.
- The see-think-act loop, approval gate UI and audit trail are not built yet. They are roadmap items.
- The PyAutoGUI adapter is unit tested with a mock backend and proven in dry run only. It has not controlled a real mouse or keyboard, and real capture has not run on a real machine. Live mode needs both the adapter live flag and `dry_run=False`, and it should first be run on the target machine with a harmless task.
- The live OpenRouter path is implemented but has not been run against the live API from this repository yet, because no key is configured in the build environment. Live results will be reported only from real runs, labelled live, separate from offline fake results.
- The Gemini provider transport is wired through the google-genai SDK and tested against a mock client only. It has not been run against the live Gemini API, because no key is configured in the build environment.
- The safety policy matches labels and text patterns. A consequential button with an unusual label can slip past the approval list, and a harmless label containing a blocked word can be refused. The allowlist and human approval are the backstops, not the word lists alone.
- Free-tier providers may review or train on submitted images. Only synthetic screenshots are used for live testing here. Do not send real desktop screenshots to a free provider without accepting that.
- Single monitor, single operator, step cap 15 by design. Long multi-app workflows are out of scope for v1.
- Customer deployment still needs: the real desktop adapter proven on the target machine, audit trail storage, approval UI, and per-task allowlist setup. Labelled Customer deployment design and Roadmap below.

## Roadmap

Implemented: config with all caps in one file, deny-by-default safety policy, simulated desktop foundation with fictional UK screens, screen capture with downscale and redaction, strict structured action schema, brain with system instruction, history and response cache, OpenRouter, Gemini and offline fake providers behind one interface with a shared live call budget, coordinate mapping to logical screen size, PyAutoGUI adapter in dry-run mode with failsafe, pause and primary monitor only, tests and CI.

Roadmap: see-think-act loop with approval gate and hash-linked audit trail, command line, simulated tasks end to end, evaluation suite with adversarial injection screens, live evaluation inside free quota on synthetic screenshots only, run trace report.

Customer deployment design: per-machine install, operator approval console, audit retention policy, allowlist administration.

## Contributing

Development setup is the Quick start above. Run `python -m pytest` before opening a pull request. Keep caps in `config.py`, keep the policy deny by default, and update both system design diagrams in the same commit as any architecture change.

## Support

Open a GitHub issue for bugs and questions. For security concerns, open an issue titled security and do not include keys, screenshots of real desktops, or personal data.

## Author and licence

Author: Victor Ibhafidon

Licence: [MIT](LICENSE)

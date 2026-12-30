<p align="center"><img src="assets/logo.png" alt="ScreenPilot logo" width="140"></p>

# ScreenPilot

Vision-powered computer-use agent that sees the screen, proposes one structured action at a time, and runs it only after a deny-by-default safety check.

![CI](https://github.com/Web8080/ScreenPilot-Vision-Agent/actions/workflows/ci.yml/badge.svg)
![Licence](https://img.shields.io/badge/licence-MIT-blue)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)

Status: prototype. The simulated desktop, safety policy and provider abstraction are implemented and tested. The see-think-act loop, approval gate, audit trail and real desktop adapter are roadmap items listed below. Nothing in this repository controls a real desktop yet.

## Problem and solution

An agent that can click and type anywhere is a liability. ScreenPilot treats safety as the product: dry run by default, human approval per consequential action, hard blocks that approval cannot override, allowlisted apps and domains per task, and screen content treated as data, never as instructions.

The agent takes a plain English task, screenshots the screen, asks a vision model for one structured next action (click, type, scroll, wait, done, coordinates normalized 0 to 1000), policy-checks it, executes it, and repeats until done or a hard cap is reached.

## Key features

- Deny-by-default safety policy: submit, send, delete, pay, purchase and install need human approval per action. Typing passwords, API keys or card numbers, terminal commands, and disabling security software are hard blocked.
- Simulated desktop with fictional UK screens (mail, invoices in GBP, settings, notes) and ground-truth state, so task success is checked by state, not by the model claiming done.
- Provider abstraction, one interface: OpenRouter with a pinned free vision model as default, Gemini AI Studio free tier as fallback, offline fake provider for tests and CI.
- Every cap and threshold in one config file: step cap 15, wall-clock cap, live call cap inside free quota, temperature 0.

## Quick start

Requirements: Python 3.12 or later.

```bash
python -m pip install -e ".[dev]"
python -m pytest
python scripts/smoke_test.py
```

The smoke test renders a synthetic simulated-desktop screenshot and runs the offline fake provider. It makes one live OpenRouter call only when a key is set, inside the configured call cap.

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
| `openrouter_model` | `google/gemma-4-31b-it:free` | Pinned free vision model, verified against the live model list |
| `OPENROUTER_API_KEY` | empty | Environment only |
| `GEMINI_API_KEY` | empty | Environment only |

## System design

### High-Level Design

```mermaid
flowchart TB
    subgraph Client["Operator machine"]
        CLI["Command line and approval prompt"]
        LOOP["See-think-act loop, roadmap"]
        POLICY["Safety policy, deny by default"]
        SIM["Simulated desktop, fictional screens"]
        ADAPTER["Real desktop adapter, roadmap, dry run first"]
    end
    subgraph Providers["Vision providers, HTTPS, synchronous"]
        OR["OpenRouter free vision model, default"]
        GEM["Gemini AI Studio free tier, fallback"]
        FAKE["Offline fake provider, tests and CI"]
    end
    CLI --> LOOP
    LOOP -->|"screenshot PNG"| OR
    LOOP -->|"screenshot PNG"| GEM
    LOOP -->|"screenshot PNG"| FAKE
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
    SafetyPolicy --> Config
    SafetyPolicy --> Action
    SafetyPolicy --> PolicyResult
    SimulatedDesktop --> Screen
    Screen --> Element
```

Patterns actually used: protocol-based provider abstraction, frozen dataclass config as single source of truth, policy object separating decision from execution, deterministic simulation with ground-truth state.

Design decisions: pinned free model id over the random free router, for repeatable runs. Normalized 0 to 1000 coordinates so display scaling does not break clicks. Policy checked before execution, never after. Rejected: letting the model execute directly, storing screenshots by default, paid providers.

## Security and governance

Threat model: prompt injection through screen content, a model proposing destructive actions, secret leakage through typing, and quota abuse. Controls implemented: deny by default, per-action human approval for consequential actions, hard blocks for secrets, shell and security tampering, app and domain allowlists, step and call caps, keys from environment only, secret scan in CI. Screen text telling the agent to ignore its task is data, and the resulting action is policy-checked like any other.

## AI design

Model architecture: no model is trained here. A hosted vision model receives a screenshot plus task and history, and returns one JSON action. Data: fictional simulated-desktop screens only, generated in code, no real user data, no training data. Training: none, pretrained hosted model called over HTTPS. Evaluation: simulated tasks checked against ground-truth state, fake-model and live-model results reported separately, never blended. MLOps: pinned model id, temperature 0, call budget enforced in code, offline fake fallback. AI governance: safety policy, human approval, hard blocks and audit design above.

## Testing

```bash
python -m pytest
```

Tests cover policy decisions (allow, approval, hard block, allowlists), simulated desktop rendering and state transitions, provider availability and reply parsing, config caps, and documentation drift (this README must keep its System design diagrams and Honest limitations section). CI runs the suite on Python 3.12 and 3.13 and scans for committed secrets.

## Honest limitations

- The desktop is simulated. Screens are fictional, rendered in code, with a small fixed set of apps. Success on the simulated desktop does not prove success on a real desktop.
- The see-think-act loop, approval gate UI, audit trail and real desktop adapter are not built yet. They are roadmap items, and no code here controls a real mouse or keyboard.
- The live OpenRouter path is implemented but has not been run against the live API from this repository yet, because no key is configured in the build environment. Live results will be reported only from real runs, labelled live, separate from offline fake results.
- The Gemini provider checks key availability only. Its transport is not wired yet and it raises a clear unavailable error.
- The safety policy matches labels and text patterns. A consequential button with an unusual label can slip past the approval list, and a harmless label containing a blocked word can be refused. The allowlist and human approval are the backstops, not the word lists alone.
- Free-tier providers may review or train on submitted images. Only synthetic screenshots are used for live testing here. Do not send real desktop screenshots to a free provider without accepting that.
- Single monitor, single operator, step cap 15 by design. Long multi-app workflows are out of scope for v1.
- Customer deployment still needs: the real desktop adapter proven on the target machine, audit trail storage, approval UI, and per-task allowlist setup. Labelled Customer deployment design and Roadmap below.

## Roadmap

Implemented: config with all caps in one file, deny-by-default safety policy, simulated desktop foundation with fictional UK screens, provider abstraction with OpenRouter, Gemini availability check and offline fake, tests and CI.

Roadmap: screenshot capture and downscale, structured action schema hardening, brain with system instruction and history, coordinate mapping, PyAutoGUI adapter in dry-run mode with failsafe, see-think-act loop with approval gate and hash-linked audit trail, evaluation suite with adversarial injection screens, run trace report.

Customer deployment design: per-machine install, operator approval console, audit retention policy, allowlist administration.

## Contributing

Development setup is the Quick start above. Run `python -m pytest` before opening a pull request. Keep caps in `config.py`, keep the policy deny by default, and update both system design diagrams in the same commit as any architecture change.

## Support

Open a GitHub issue for bugs and questions. For security concerns, open an issue titled security and do not include keys, screenshots of real desktops, or personal data.

## Author and licence

Author: Victor Ibhafidon

Licence: [MIT](LICENSE)

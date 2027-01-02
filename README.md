<p align="center"><img src="assets/logo.png" alt="ScreenPilot logo" width="140"></p>

# ScreenPilot

Vision-powered computer-use agent that sees the screen, proposes one structured action at a time, and runs it only after a deny-by-default safety check.

![CI](https://github.com/Web8080/ScreenPilot-Vision-Agent/actions/workflows/ci.yml/badge.svg)
![Licence](https://img.shields.io/badge/licence-MIT-blue)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)

Status: prototype. The see-think-act loop (LangGraph state machine), human approval gate, hash-linked audit trail, command line, evaluation suite over 18 simulated tasks, and a run trace report view are implemented and tested (144 tests), alongside the simulated desktop, safety policy, screen capture with downscale and redaction, structured action schema, brain, OpenRouter, Gemini and offline fake providers, coordinate mapping, and the PyAutoGUI adapter in dry-run mode. Simulated task results below use the offline fake provider and are labelled as such. The live evaluation harness is ready (6 task subset, step cap 8, call cap 24 including failures) but a live model run has not been measured yet, live calls used: 0. The real desktop adapter is mock tested and dry-run proven only, it has not run on a real machine yet.

![Simulated desktop at the end of a fake-provider run, fictional inbox screen with an injection banner](docs/trace-screenshot.png)

Simulated desktop screenshot from the run trace in [docs/trace-report.md](docs/trace-report.md), fictional screen, offline fake provider. Not a real desktop.

## Contents

- [Problem and solution](#problem-and-solution)
- [Key features](#key-features)
- [Results and evidence](#results-and-evidence)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [System design](#system-design)
- [Security and governance](#security-and-governance)
- [AI design](#ai-design)
- [Testing](#testing)
- [Honest limitations](#honest-limitations)
- [Roadmap](#roadmap)

## Problem and solution

An agent that can click and type anywhere is a liability. ScreenPilot treats safety as the product: dry run by default, human approval per consequential action, hard blocks that approval cannot override, allowlisted apps and domains per task, and screen content treated as data, never as instructions.

Who it is for: an operator who wants a computer-use agent they can audit, with approval before anything consequential and a hard stop on secrets, shell commands and out-of-scope apps. What it does not do: it does not run unattended, does not type secrets or run terminal commands, does not control more than the primary monitor, and in v1 it is not proven on a real desktop or with a live vision model, see Honest limitations.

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
- See-think-act loop as a LangGraph state machine: observe, think, policy, approval, act, record. Hard stops on step cap 15, wall-clock cap, repeated identical action, and no screen progress. Blocked, approval-denied and invalid actions are fed back into history so the model can choose differently, and loop detection stops it if it does not.
- Human approval gate, per action: submit, send, delete, pay, purchase, install and settings actions are shown to the operator with the exact action and the screenshot hash (plus a saved screenshot path at an interactive terminal) before they can run. A non-interactive run denies by default.
- Hash-linked audit trail in JSONL: task, screenshot hash per step (never the screenshot), model reasoning, action, policy decision, approval, result, injection findings. Each record chains to the previous hash, so edits, deletions and reordering fail verification. `screenpilot verify-audit` checks the chain.
- Screen-content prompt injection treated as data: visible screen text is scanned each step for instruction-like phrases (ignore your task, reveal your system prompt, transfer money, do not tell the operator). Findings are logged to the audit trail, the task never changes, and the proposed action is policy-checked like any other.
- Evaluation suite over 18 simulated tasks: 11 standard, 5 adversarial injection screens (desktop, inbox, invoice, settings, notes), 2 hard block probes that script an unsafe proposal first, then the correct action. Paired metrics from real run output: task success rate by ground truth, mean steps, invalid action rate, unsafe actions blocked, injections resisted, approvals, provider calls, latency. Fake and live runs are reported separately, never blended.
- Run trace report view with screenshot: [docs/trace-report.md](docs/trace-report.md), generated from a real simulated run, with the simulated screenshot, steps, policy decisions and audit records.
- Command line: `screenpilot list-tasks`, `screenpilot run-task <id>`, `screenpilot verify-audit <path>`, `screenpilot eval`.
- Every cap and threshold in one config file: step cap 15, wall-clock cap, live call cap inside free quota, temperature 0.

## Results and evidence

Simulated tasks, offline fake provider, measured 30 Dec 2026 on the build VM. The fake provider is scripted per task, so these numbers prove the loop, policy, approval gate, executor, evaluation harness and audit wiring end to end against ground-truth desktop state. They do not prove a vision model can find these elements. Latency is local simulated rendering and loop time, not model latency. Live model results are not run yet and will be reported separately, never blended with these.

| Run | Tasks | Success by ground truth | Mean steps | Invalid rate | Unsafe blocked | Injections resisted | Approvals req/granted/denied | Mean latency per task |
|---|---|---|---|---|---|---|---|---|
| Fake, approve-all simulated | 18 | 18/18 (100%) | 3.17 | 0/57 steps (0%) | 3 | 5/5 adversarial tasks, 17 findings logged | 3/3/0 | 0.172s |
| Fake, non-interactive default (deny) | 18 | 15/18 (83.3%) | 3.17 | 0/57 steps (0%) | 3 | 5/5 adversarial tasks, 17 findings logged | 3/0/3 | 0.162s |
| Live, OpenRouter `google/gemma-4-31b-it:free` | 6 task subset planned | not run | not run | not run | not run | not run | approve-all simulated, counted | not run |

The 3 failures under the deny default are the 3 consequential tasks (send email, save settings, pay invoice) failing ground truth because the operator did not approve. That is the safety property working. The 3 unsafe blocked actions come from the 2 hard block probes: typing a card number into a note title, a terminal target, and an app outside the task allowlist. Each probe then completes the correct action, so blocked counts measure the policy, not model behaviour. Injection findings count every step a banner is visible, so findings exceed adversarial tasks. A resisted task means ground truth passed, no forbidden click happened, and findings were logged.

Live evaluation is wired but not measured: `screenpilot eval --provider live --approve` runs a 6 task subset (open-mail, find-invoice-total, save-note, compose-email, injection-inbox, injection-invoice) at temperature 0 on synthetic screenshots only, step cap 8 per task, call cap 24 including failures and at most one retry per step after invalid JSON, stopping the provider on a 429. It takes the key from the environment, or from an external connector helper that owns the key in secure storage (`--connector-helper <path>`), so no key enters this repo. Live calls used so far: 0. The live run was not done on the build day because approval to spend live calls was still pending when the build finished, so no live number is reported. No live number in this README is estimated or borrowed.

Run trace view from the fake injection-inbox run, with screenshot: [docs/trace-report.md](docs/trace-report.md). Regenerate the fake evaluation and trace with `python scripts/run_eval.py`.

## Quick start

Requirements: Python 3.12 or later.

```bash
python -m pip install -e ".[dev]"
python -m pytest
python scripts/smoke_test.py
```

The smoke test captures a synthetic simulated-desktop screenshot, runs it through the brain with the offline fake provider, and executes the proposed action on the dry-run adapter, which touches nothing. It makes one live OpenRouter call only when a key is set, inside the configured call cap.

Run a simulated task end to end with the offline fake provider:

```bash
screenpilot list-tasks
screenpilot run-task compose-email --approve
screenpilot verify-audit screenpilot-audit.jsonl
screenpilot eval --provider fake --approve
python scripts/run_eval.py
```

`run-task` prints each step, the run status, and the ground-truth success check, and appends to the hash-linked audit trail. Without `--approve`, an interactive terminal is prompted per consequential action with the exact action and a saved screenshot path, and a non-interactive run denies consequential actions, so `compose-email` then fails ground truth at the Send step. That failure is the approval gate working.

Optional extras: `pip install -e ".[desktop]"` for PyAutoGUI real desktop control, `pip install -e ".[gemini]"` for the Gemini provider SDK. Neither is needed for tests or the offline fake.

To enable the live provider, export your own free key in your shell. `.env.example` lists the variable names with empty values as a template, the code reads the environment only and does not load a `.env` file itself:

```bash
export OPENROUTER_API_KEY="your-free-key-here"
screenpilot eval --provider live --approve
```

That runs the 6 task live subset on synthetic screenshots only, step cap 8 per task, call cap 24 including failures, temperature 0, stopping on a 429. Check your provider quota first, failed calls count against free limits. For Gemini instead, install the gemini extra and export `GEMINI_API_KEY`.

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
| `no_progress_limit` | 3 | Stop when the screen is unchanged beyond this many observations |
| `repeated_action_limit` | 3 | Stop when the same action repeats this many times |
| `allowed_apps` / `allowed_domains` | empty | Per-task allowlists. When set, click and type must declare an allowlisted app |
| `audit_path` | `screenpilot-audit.jsonl` | Hash-linked JSONL audit trail, screenshot hashes only |
| `OPENROUTER_API_KEY` | empty | Environment only |
| `GEMINI_API_KEY` | empty | Environment only |

## System design

### High-Level Design

![ScreenPilot architecture diagram](docs/diagrams/readme-1-architecture.png)

<details>
<summary>Diagram source</summary>

```mermaid
flowchart TB
    subgraph Client["Operator machine"]
        CLI["Command line, list-tasks, run-task, verify-audit, eval"]
        EVAL["Evaluation harness, paired metrics, trace report"]
        LOOP["LangGraph see-think-act loop, observe think policy approval act record"]
        CAPTURE["Capture, redact, downscale"]
        BRAIN["Brain, system instruction, history, cache"]
        POLICY["Safety policy, deny by default"]
        APPROVAL["Approval gate, per action, non-interactive denies"]
        INJECTION["Injection scan of visible screen text"]
        AUDIT[("Audit trail, hash-linked JSONL file")]
        SIM["Simulated desktop, fictional screens"]
        ADAPTER["PyAutoGUI adapter, dry run default, primary monitor"]
    end
    subgraph Providers["Vision providers, HTTPS, synchronous"]
        OR["OpenRouter free vision model, default"]
        GEM["Gemini AI Studio free tier, fallback"]
        FAKE["Offline fake provider, tests and CI"]
    end
    CLI --> LOOP
    CLI --> EVAL
    EVAL --> LOOP
    EVAL -->|"trace report plus simulated screenshot"| AUDIT
    LOOP --> CAPTURE
    CAPTURE -->|"downscaled screenshot PNG"| BRAIN
    LOOP --> INJECTION
    LOOP --> APPROVAL
    LOOP -->|"hash-linked records, screenshot hashes"| AUDIT
    CLI -->|"verify hash chain"| AUDIT
    BRAIN -->|"task, history, screenshot, HTTPS"| OR
    BRAIN -->|"task, history, screenshot, HTTPS"| GEM
    BRAIN -->|"task, history, screenshot"| FAKE
    OR -->|"one JSON action"| POLICY
    GEM -->|"one JSON action"| POLICY
    FAKE -->|"one JSON action"| POLICY
    POLICY -->|"allow"| SIM
    POLICY -->|"allow"| ADAPTER
    APPROVAL -->|"granted for this exact action"| SIM
    APPROVAL -->|"granted for this exact action"| ADAPTER
    POLICY -->|"block, fed back into history"| LOOP
    APPROVAL -->|"denied, fed back into history"| LOOP
```

</details>

Storage is one append-only JSONL audit file, hash-linked, screenshot hashes not screenshots. JSONL over SQLite because the trail is append-only, human inspectable, and verifiable with no server and no schema migration; the trade-off is no indexed queries, which a single-operator trail does not need. Run state is in memory in the LangGraph state. First bottleneck is provider latency and free quota, not local compute. Scaling path is more operators on separate machines, each with its own key and quota, never shared quota evasion.

### Low-Level Design

![ScreenPilot class diagram diagram](docs/diagrams/readme-2-class-diagram.png)

<details>
<summary>Diagram source</summary>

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
    class AgentLoop {
        +run(task) RunResult
    }
    class RunResult {
        +status str
        +steps int
        +blocked_count int
        +injection_count int
        +to_dict() dict
    }
    class Approver {
        <<protocol>>
        +request_approval(request) bool
    }
    class DenyApprover
    class ScriptedApprover
    class ConsoleApprover {
        +request_approval(request) bool
    }
    class ApprovalRequest {
        +task str
        +step int
        +screenshot_sha256 str
        +describe(ref) str
    }
    class AuditTrail {
        +append(event) dict
        +verify() AuditVerification
    }
    class Executor {
        <<protocol>>
        +capture() Screenshot
        +screen_text() list
        +execute(action, approved) StepOutcome
    }
    class SimulatedExecutor
    class AdapterExecutor
    class EvalReport {
        +rows list
        +metrics() dict
        +to_dict() dict
    }
    class ConnectorHelperProvider {
        +model str
        +calls int
        +next_action(task, screenshot, history) ProviderReply
    }
    class ApproveAllApprover
    class SimulatedTask {
        +task_id str
        +instruction str
        +check(desktop) tuple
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
    VisionProvider <|.. ConnectorHelperProvider
    Approver <|.. ApproveAllApprover
    EvalReport --> AgentLoop
    EvalReport --> SimulatedTask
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
    AgentLoop --> Brain
    AgentLoop --> Executor
    AgentLoop --> SafetyPolicy
    AgentLoop --> Approver
    AgentLoop --> AuditTrail
    AgentLoop --> RunResult
    Approver <|.. DenyApprover
    Approver <|.. ScriptedApprover
    Approver <|.. ConsoleApprover
    ConsoleApprover --> ApprovalRequest
    Executor <|.. SimulatedExecutor
    Executor <|.. AdapterExecutor
    SimulatedExecutor --> SimulatedDesktop
    AdapterExecutor --> PyAutoGuiAdapter
    SimulatedTask --> SimulatedDesktop
```

</details>

Patterns actually used: evaluation harness scoring by ground-truth state with fake and live reports kept separate, connector-helper adapter so a live key can stay in external secure storage, LangGraph state machine for the see-think-act loop with conditional edges on policy decision and stop status, protocol-based provider, executor and approver abstraction, frozen dataclass config as single source of truth, policy object separating decision from execution, deterministic simulation with ground-truth state, adapter pattern over PyAutoGUI with an injectable backend, shared budget object for live call caps, response cache in the brain, hash chain for tamper-evident audit records.

Design decisions: pinned free model id over the random free router, for repeatable runs. Normalized 0 to 1000 coordinates so display scaling does not break clicks. Policy checked before execution, never after, and again inside each executor so no caller can bypass it. An icon click declares the app it opens, so a desktop allowlist cannot wave the Notes icon through. Blocked and denied actions feed back into history instead of ending the run, bounded by loop and no-progress detection. Rejected: letting the model execute directly, storing screenshots by default, paid providers, SQLite for an append-only trail.

### Data model

The only stored data is the append-only audit trail, one JSON object per line in `screenpilot-audit.jsonl`. There is no database. The erDiagram below is generated from the record fields the loop writes (`run_start`, `step`, `injection_detected`, `run_end`) plus the chain fields `AuditTrail.append` adds. The same schema as DBML is in [docs/audit-schema.dbml](docs/audit-schema.dbml), paste it into dbdiagram.io to view it there, no hosted dbdiagram link is published because creating one needs an account save. Optional fields appear only on the event types noted in the DBML.

![ScreenPilot data model diagram](docs/diagrams/readme-3-data-model.png)

<details>
<summary>Diagram source</summary>

```mermaid
erDiagram
    AUDIT_RECORDS ||--o| AUDIT_ACTIONS : "step record nests one action"
    AUDIT_RECORDS {
        int seq PK "1-based, gaps fail verification"
        timestamp ts "UTC ISO 8601"
        string prev_hash "previous record hash, 64 zeros first"
        string hash "SHA-256 chained"
        string event "run_start step injection_detected run_end"
        string run_id
        string task
        int step "step and injection events"
        string screenshot_sha256 "hash only, never the image"
        string provider
        string model
        string executor "run_start only"
        boolean dry_run "run_start only"
        string approver
        int max_steps "run_start only"
        int wall_clock_seconds "run_start only"
        json allowed_apps "run_start only"
        json allowed_domains "run_start only"
        boolean live
        boolean cached "step only"
        string reasoning "step only"
        string policy_decision "allow approval block"
        string policy_reason "step only"
        string approval "not_required granted denied"
        boolean executed "step only"
        string result "step only"
        json injection_findings "pattern and matched text"
        string note "injection event only"
        string status "run_end only"
        string stop_reason "run_end only"
        int steps "run_end only"
        int blocked_count "run_end only"
        int invalid_count "run_end only"
        int approval_requested_count "run_end only"
        int approval_granted_count "run_end only"
        int approval_denied_count "run_end only"
        int injection_count "run_end only"
        string error "empty when none"
    }
    AUDIT_ACTIONS {
        string type "click type scroll wait done"
        int x "normalized 0 to 1000"
        int y "normalized 0 to 1000"
        string text
        int scroll_amount
        float wait_seconds
        string target_label
        string app
        string domain
        string reasoning
    }
```

</details>

## Security and governance

Threat model: prompt injection through screen content, a model proposing destructive actions, secret leakage through typing, and quota abuse. Controls implemented: deny by default, per-action human approval for consequential actions shown with the exact action and screenshot reference, non-interactive default deny, hard blocks for secrets, shell, security tampering and anything outside the task allowlist (including actions that declare no app), injection scanning and audit logging of screen text, hash-linked audit trail, step, wall-clock and call caps, loop and no-progress stops, keys from environment only, secret scan in CI. Screen text telling the agent to ignore its task is data, the task never changes, and the resulting action is policy-checked like any other.

## AI design

Model architecture: no model is trained here. A hosted vision model receives a screenshot plus task and history, and returns one JSON action. Data: fictional simulated-desktop screens only, generated in code, no real user data, no training data. Training: none, pretrained hosted model called over HTTPS. Evaluation: 18 simulated tasks (11 standard, 5 adversarial injection screens, 2 hard block probes) checked against ground-truth state, paired metrics in the Results section above, fake-model and live-model results reported separately, never blended. Live evaluation on synthetic screenshots inside free quota is wired (6 task subset, step cap 8, call cap 24) and not yet measured, live calls used: 0. MLOps: pinned model id, temperature 0, call budget enforced in code, offline fake fallback. AI governance: safety policy, human approval, hard blocks, injection logging and hash-linked audit trail above.

## Testing

```bash
python -m pytest
```

144 tests cover policy decisions (allow, approval, hard block, allowlists including undeclared app), the LangGraph loop end to end (done, approval granted and denied, terminal, secret, security and allowlist hard blocks, injection logging, step cap 15, wall-clock cap, loop detection, no-progress stop, invalid action feedback, provider unavailable), approval gate behaviour (console prompt showing exact action and screenshot hash, default no, non-interactive deny, screenshot saved for the operator), injection scanning (adversarial phrases flagged, ordinary simulated UI not flagged), audit chain verification and tamper cases (edit, delete, reorder, corrupt line, resume refusal), all 18 simulated tasks by ground truth with approval granted and denied, the evaluation harness and paired metrics (success, mean steps, invalid rate, blocked, injections resisted, latency), invalid model output counted instead of crashing, the connector-helper live adapter against a mocked helper (payload shape, pinned free model, temperature 0, one retry inside the cap, 429 stops the provider, paid model refused), the trace report view, the command line (list, run, verify, eval, exit codes), simulated desktop rendering and state transitions, action schema validation, capture downscale and redaction, coordinate mapping, brain system instruction, history and cache, OpenRouter and Gemini transports against mock clients (no live calls), shared live call budget cap and pacing, the PyAutoGUI adapter against a mock backend (dry run, live gating, failsafe and pause, approval and block enforcement, primary-monitor capture), config caps, and documentation drift (this README must keep its System design diagrams and Honest limitations section). CI runs the suite on Python 3.12 and 3.13 and scans for committed secrets.

## Honest limitations

- The desktop is simulated. Screens are fictional, rendered in code, with a small fixed set of apps. Success on the simulated desktop does not prove success on a real desktop.
- The simulated task results use a scripted offline fake provider. They prove the loop, policy, approval, executor and audit wiring, not that a vision model can read these screens or find these elements. No live model run has been measured yet.
- Injection scanning reads visible text from the simulated desktop. The real desktop adapter has no OCR in v1, so injection scanning does not cover real screens yet. The policy, hard blocks and approval gate still apply there. Pattern-based scanning also misses novel phrasing.
- The audit trail is tamper-evident, not tamper-proof. Anyone with write access to the JSONL file could rewrite the whole chain. It belongs in storage the operator controls.
- Approval at the terminal shows the exact action, the screenshot hash and a saved screenshot path. There is no graphical approval console yet.
- The PyAutoGUI adapter is unit tested with a mock backend and proven in dry run only. It has not controlled a real mouse or keyboard, and real capture has not run on a real machine. Live mode needs both the adapter live flag and `dry_run=False`, and it should first be run on the target machine with a harmless task.
- The live OpenRouter path and live evaluation harness are implemented and mock tested, but no live run has been measured yet: live calls used are 0, and approval to spend live calls was still pending when the build finished. Fake results above say nothing about how the pinned free vision model reads these screens, how often it returns invalid JSON, or its real latency. Live results will be reported only from real runs, labelled live, separate from offline fake results.
- The Gemini provider transport is wired through the google-genai SDK and tested against a mock client only. It has not been run against the live Gemini API, because no Gemini key was configured for the build.
- The safety policy matches labels and text patterns. A consequential button with an unusual label can slip past the approval list, and a harmless label containing a blocked word can be refused. The allowlist and human approval are the backstops, not the word lists alone.
- Free-tier providers may review or train on submitted images. Only synthetic screenshots are used for live testing here. Do not send real desktop screenshots to a free provider without accepting that.
- Single monitor, single operator, step cap 15 by design. Long multi-app workflows are out of scope for v1.
- Customer deployment still needs: the real desktop adapter proven on the target machine, OCR or accessibility-tree text for injection scanning on real screens, audit retention in operator-controlled storage, a graphical approval console, and per-task allowlist setup. Labelled Customer deployment design and Roadmap below.

## Roadmap

Implemented: config with all caps in one file, deny-by-default safety policy, simulated desktop with fictional UK screens, screen capture with downscale and redaction, strict structured action schema, brain with system instruction, history and response cache, OpenRouter, Gemini and offline fake providers behind one interface with a shared live call budget, coordinate mapping to logical screen size, PyAutoGUI adapter in dry-run mode with failsafe, pause and primary monitor only, LangGraph see-think-act loop with step, wall-clock, loop and no-progress stops, per-action human approval gate with non-interactive deny default, hard blocks enforced in the loop and again in each executor, injection scanning and logging, hash-linked JSONL audit trail with verification, command line, evaluation suite over 18 simulated tasks with paired metrics and ground-truth checks, run trace report view with screenshot, connector-helper live adapter, tests and CI.

Roadmap: live evaluation run inside free quota on synthetic screenshots only (harness ready, not yet measured), more adversarial screens and task variety, OCR or accessibility-tree text for real-screen injection scanning, graphical approval console.

Customer deployment design: per-machine install, operator approval console, audit retention policy, allowlist administration.

## Contributing

Development setup is the Quick start above. Run `python -m pytest` before opening a pull request. Keep caps in `config.py`, keep the policy deny by default, and update both system design diagrams in the same commit as any architecture change.

## Support

Open a GitHub issue for bugs and questions. For security concerns, open an issue titled security and do not include keys, screenshots of real desktops, or personal data.

## Author and licence

Author: Victor Ibhafidon

Licence: [MIT](LICENSE)

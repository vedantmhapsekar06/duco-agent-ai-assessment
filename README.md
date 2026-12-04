# DuCO-Agent

An agentic, multi-modal assistant for **dual-coverage Coordination of Benefits (COB)**. It reads a scanned
physiotherapy invoice, an MRI report, a surgeon's estimate and a voice transcript, coordinates with two mock
insurer APIs, and produces a rupee-exact financial breakdown, pre-authorization letters, a visual cost flow
and a spoken briefing.

All people, providers, insurers, policies and documents are **synthetic**.

## Quick start

```bash
pip install -r requirements-dev.txt
python -m duco_agent                      # reads inputs/, writes outputs/
python -m duco_agent --simulate-faults    # shows recovery from an OCR miss and an insurer outage
python -m pytest -q
```

Python 3.12 or 3.13. OCR runs offline. The WAV briefing uses the built-in Windows voices; on other systems
the briefing is written as text only. `python scripts/generate_mock_inputs.py` regenerates `inputs/`.

## Result for this scenario

| Claim | Billed | Primary pays | Secondary pays | You pay |
|---|---|---|---|---|
| Priya: physiotherapy | ₹30,000 | Insurer1 ₹16,000 | Insurer2 ₹12,000 | ₹2,000 |
| Aarav: ACL surgery | ₹4,50,000 | Insurer2 ₹3,52,000 | Insurer1 ₹98,000 | ₹0 |
| **Total** | **₹4,80,000** | | | **₹2,000** |

Claiming only the primary plan would cost ₹1,16,000. See [`sample_outputs/`](sample_outputs/).

## How the agent works

```mermaid
stateDiagram-v2
  [*] --> Plan
  Plan --> Act: pick an applicable tool that advances an unmet goal
  Act --> Reflect: critic validates the artifact
  Reflect --> Plan: accepted
  Reflect --> Plan: rejected, redo with a new strategy or hints
  Act --> Plan: transient API error, retry
  Reflect --> NeedsHuman: cannot be repaired
  Plan --> Completed: all goals met
```

* **Goals come from the transcript.** Asking only "which plan pays first?" runs no letter drafting.
* **No fixed pipeline.** Each tool declares what it requires and produces; the planner works backwards from the goals.
* **Reflection loops:**
  * Document totals must equal the sum of line items, otherwise extraction is retried
    (raw OCR, then enhanced OCR, then optionally Claude vision), then escalated.
  * The insurer API reviews each pre-authorization request and lists what is missing; the agent revises
    the request from the evidence and resubmits (at most three rounds).
  * Surgical codes must be supported by MRI findings, with matching patient and side.
  * The adjudication is reconciled independently: payments + patient share = allowable expense.
* **Audit trail:** every step, rejection and retry is written to `agent_trace.md` / `.json`.

### Optional LLM planner

```bash
pip install anthropic
python -m duco_agent --planner claude          # Claude chooses among the applicable tools
python -m duco_agent --allow-llm-vision        # Claude vision if offline OCR fails validation
```

The planner sees only artifact names and critic feedback (no patient data) and never computes money; any API
failure falls back to the rule planner. `--allow-llm-vision` **does** send the document image to the API.
These paths are tested with a stand-in client; they have not been run against the live API.

## Layout

| Path | Contents |
|---|---|
| `duco_agent/intake/` | OCR with deskew and row reconstruction, PDF and transcript parsing |
| `duco_agent/coding.py` | CPT inference, ICD-10-CM mapping, clinical support |
| `duco_agent/insurers/` | Mock insurer APIs and `policies.json` |
| `duco_agent/cob/` | Order-of-benefit rules and the Decimal adjudication engine |
| `duco_agent/agent/` | State, tools, planners, critic, orchestrator |
| `duco_agent/outputs/` | Breakdown, letters, cost flow, audio |

## Coordination rules and assumptions

The problem statement gives no benefit schedule, so these terms are **assumptions** (edit `policies.json`):

| Term | Insurer1 (Plan A) | Insurer2 (Plan B) |
|---|---|---|
| Deductible, individual / family | ₹10,000 / ₹25,000 | ₹15,000 / ₹25,000 |
| Patient coinsurance | 20% | 20% |
| Out-of-pocket cap, individual / family | ₹1,00,000 / ₹2,00,000 | ₹1,50,000 / ₹2,50,000 |
| Sum insured | ₹10,00,000 | ₹7,50,000 |
| Pre-auth required | CPT 29888, 29881 (physiotherapy above 12 sessions) | same |
| Benefit reduction without pre-auth | 50% | 50% |

* The plan covering a patient as policyholder is primary; the plan covering them as dependent is secondary.
* Claims are adjudicated by date of service, so physiotherapy consumes family deductible before the surgery.
* Secondary pays the lower of its sole-coverage benefit and the unpaid balance (`standard`); `non_duplication` is also implemented.
* Fee schedules equal the billed charges, and no multiple-procedure reduction is applied (both configurable).
* IRDAI's 2024 Master Circular is reported to let holders of multiple policies choose which to claim first.
  The contractual order is modelled and the reverse order is shown as a scenario; confirm with both policy wordings.

## Limitations

* Insurer APIs, policy terms and documents are mocks; figures are estimates, not a promise of payment.
* The code tables cover only this scenario. CPT/ICD-10 codes inferred for physiotherapy need clinic confirmation.
* Parsers expect layouts like the supplied documents; unfamiliar layouts escalate to a person.
* The surgeon's estimate has no implant, anaesthesia or room charges, so the real bill is likely higher.
* Pre-authorization letters are drafts. A treating surgeon must complete and sign them.

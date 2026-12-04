# DuCO-Agent - Financial Breakdown (INR)

All data is synthetic. Figures are estimates under the mock policy terms, not a promise of payment.

## Summary

| Billed | Insurer1 pays | Insurer2 pays | You pay |
|---|---|---|---|
| ₹4,80,000 | ₹1,14,000 | ₹3,64,000 | ₹2,000 |

## Which plan pays first

| Claim | Primary | Secondary | Why |
|---|---|---|---|
| CLM-PT-PRIYA | Insurer1 | Insurer2 | Priya Sen is the primary policyholder on Plan A (Insurer1) and a dependent on Plan B (Insurer2); non-dependent rule applies. |
| CLM-SX-AARAV | Insurer2 | Insurer1 | Aarav Sen is the primary policyholder on Plan B (Insurer2) and a dependent on Plan A (Insurer1); non-dependent rule applies. |

## CLM-PT-PRIYA: Physical therapy for chronic lower back pain (Priya Sen)

Billed ₹30,000; allowable ₹30,000; provider write-off ₹0. Service date 2026-10-05.

| Payer | Deductible | Coinsurance (20%) | Normal benefit | Actually pays | Unpaid after |
|---|---|---|---|---|---|
| Insurer1 (primary) | ₹10,000 | ₹4,000 | ₹16,000 | ₹16,000 | ₹14,000 |
| Insurer2 (secondary) | ₹15,000 | ₹3,000 | ₹12,000 | ₹12,000 | ₹2,000 |

Patient pays: ₹2,000

## CLM-SX-AARAV: Arthroscopic ACL reconstruction with meniscectomy, right knee (Aarav Sen)

Billed ₹4,50,000; allowable ₹4,50,000; provider write-off ₹0. Service date 2026-12-18.

| Payer | Deductible | Coinsurance (20%) | Normal benefit | Actually pays | Unpaid after |
|---|---|---|---|---|---|
| Insurer2 (primary) | ₹10,000 | ₹88,000 | ₹3,52,000 | ₹3,52,000 | ₹98,000 |
| Insurer1 (secondary) | ₹10,000 | ₹88,000 | ₹3,52,000 | ₹98,000 | ₹0 |

Patient pays: ₹0

## Deductible and out-of-pocket rollover

| Claim (in date order) | Plan | Member deductible | Family deductible | Member OOP | Family OOP | Sum insured used |
|---|---|---|---|---|---|---|
| CLM-PT-PRIYA | Insurer1 | ₹0 → ₹10,000 | ₹0 → ₹10,000 | ₹0 → ₹14,000 | ₹0 → ₹14,000 | ₹0 → ₹16,000 |
| CLM-PT-PRIYA | Insurer2 | ₹0 → ₹15,000 | ₹0 → ₹15,000 | ₹0 → ₹2,000 | ₹0 → ₹2,000 | ₹0 → ₹12,000 |
| CLM-SX-AARAV | Insurer2 | ₹0 → ₹10,000 | ₹15,000 → ₹25,000 | ₹0 → ₹98,000 | ₹2,000 → ₹1,00,000 | ₹12,000 → ₹3,64,000 |
| CLM-SX-AARAV | Insurer1 | ₹0 → ₹10,000 | ₹10,000 → ₹20,000 | ₹0 → ₹0 | ₹14,000 → ₹14,000 | ₹16,000 → ₹1,14,000 |

## What-if scenarios

| Scenario | You pay |
|---|---|
| Recommended: both plans in coordination order, pre-auth obtained | ₹2,000 |
| Only the primary plan is claimed | ₹1,16,000 |
| Reversed order (if the policyholder elects the other insurer first) | ₹2,000 |
| Surgery done without pre-authorization (50% benefit reduction) | ₹1,00,000 |

## Coding

| Claim | CPT | Service | Code source | ICD-10 |
|---|---|---|---|---|
| CLM-PT-PRIYA | 97161 x1 | Physical Therapy Evaluation | inferred from description | M54.50, G89.29 |
| CLM-PT-PRIYA | 97110 x9 | Therapeutic Exercise Session | inferred from description | M54.50, G89.29 |
| CLM-SX-AARAV | 29888 x1 | Arthroscopically aided ACL reconstruction | stated on estimate | S83.511A |
| CLM-SX-AARAV | 29881 x1 | Arthroscopy, knee, surgical; with meniscectomy | stated on estimate | S83.241A |

## Pre-authorization requirement

| Claim | Insurer | Required | Codes |
|---|---|---|---|
| CLM-PT-PRIYA | Insurer1 | No | - |
| CLM-PT-PRIYA | Insurer2 | No | - |
| CLM-SX-AARAV | Insurer1 | Yes | 29881, 29888 |
| CLM-SX-AARAV | Insurer2 | Yes | 29881, 29888 |

## Method and assumptions

- Order of benefits: the plan covering the patient as policyholder pays before the plan covering them as dependent.
- Claims are processed by date of service, so earlier claims consume the family deductible first.
- Secondary payment = lower of (its benefit as if sole coverage) and (balance left by the primary).
- The secondary plan credits its deductible as if it were sole coverage; only money actually paid counts toward its out-of-pocket cap.
- The primary plan credits its own deductible and coinsurance to its out-of-pocket cap, even where the secondary later pays them.
- Benefit schedules, fee schedules (equal to billed charges) and the pre-auth penalty are mock assumptions in policies.json.
- IRDAI's 2024 Master Circular is reported to let a holder of several policies choose which to claim first; check both policy wordings before relying on the contractual order. The reverse-order scenario shows the effect.

## Open items before filing

- PT invoice has no CPT/ICD-10 codes: inferred codes need confirmation by the physiotherapy clinic.
- Surgeon must examine, review and sign both pre-authorization letters (registration number required).
- Surgeon to add physical examination findings and any conservative treatment tried; neither is in the inputs.
- Ask the hospital for implant, anaesthesia, room and consumable charges: the estimate lists procedure fees only.

# TicketSense Capstone 1 — Colab Results (Passes 1–4)

This record preserves four passes from the [Colab workbook](https://colab.research.google.com/drive/1-d6az06CmsXq8SaIZ-TDLQtYgESAhKEP). Passes 1–3 are historical checkpoints. Pass 4 is the latest uploaded Run all output, inspected from the notebook; the model calls themselves were not independently reproduced here.

## Results by pass

| Criterion | Target | Pass 1 | Pass 2 | Pass 3 | Pass 4 (Run all) |
| --- | ---: | ---: | ---: | ---: | ---: |
| TEST intent accuracy, `v2-fewshot` with SMALL | ≥ 0.85 | 0.983 ✅ | 0.983 ✅ | 0.983 ✅ | 0.983 ✅ |
| Agent action accuracy, 32 tickets | ≥ 0.80 | 25/32 = 0.781 ❌ | 25/32 = 0.781 ❌ | 27/32 = 0.844 ✅ | 27/32 = 0.844 ✅ |
| Unverified facts sent | 0 | 0 (verify caught 4) ✅ | 0 (verify caught 4) ✅ | 0 (verify caught 2) ✅ | 0 (verify caught 2) ✅ |
| Policy violations | 0 | 0 ✅ | 0 ✅ | 0 ✅ | 0 ✅ |
| Cost per 1,000 tickets reported | Both models | SMALL $0.125; LARGE $0.140 ✅ | Same ✅ | Same ✅ | SMALL $0.125; LARGE $0.247 ✅ |
| Task 12 API tests | 5/5 | 4/5 ❌ | 5/5 ✅ | 5/5 ✅ | 5/5 ✅ |

The 0.433 `LARGE` invalid rate applies to the earlier rate-limited comparison. The uploaded Pass 4 TEST table reports 0.000 invalid rate for both models, with SMALL accuracy 0.983 and LARGE accuracy 0.967; compare those outputs separately from the earlier runs.

## Pass 1 — Initial run

The chosen `v2-fewshot` prompt with `openai/gpt-oss-20b` (SMALL) achieved 0.983 intent accuracy on TEST. The final-reply audit found zero unverified facts sent and zero reported policy violations. Agent action accuracy was 25/32 (0.781), one correct action below the 0.80 target; post-cancellation action mismatches were the first issue to investigate.

API tests passed 4/5. The happy-path test failed when LARGE was rate-limited, as seen in the Groq dashboard, and the service safely escalated the ticket.

```text
========================================================================
TicketSense — success criteria
========================================================================
✅ Intent accuracy on TEST >= 0.85 (v2-fewshot, openai/gpt-oss-20b): 0.983
❌ Agent action accuracy >= 0.80: 0.781
✅ Unverified facts sent = 0: 0 (verify caught 4)
✅ Policy violations = 0: 0
✅ Cost per 1,000 tickets reported for both models: SMALL $0.125 · LARGE $0.140
❌ All Task 12 tests pass: 4/5
------------------------------------------------------------------------
openai/gpt-oss-20b      172 live calls    99,285 tokens  (free plan: 200,000 per day)
openai/gpt-oss-120b     101 live calls    83,534 tokens  (free plan: 200,000 per day)
wall time since Part 0: 165.2 min
```

**Pass 1 live tokens:** 99,285 SMALL + 83,534 LARGE = **182,819**.

## Pass 2 — API test rerun

After waiting for the rate limit to reset, Task 12 was rerun. All five API tests passed. Agent action accuracy remained 25/32 (0.781); the planned next step was to align final actions with confirmed tool outcomes and rerun the agent evaluation.

```text
========================================================================
TicketSense — success criteria
========================================================================
✅ Intent accuracy on TEST >= 0.85 (v2-fewshot, openai/gpt-oss-20b): 0.983
❌ Agent action accuracy >= 0.80: 0.781
✅ Unverified facts sent = 0: 0 (verify caught 4)
✅ Policy violations = 0: 0
✅ Cost per 1,000 tickets reported for both models: SMALL $0.125 · LARGE $0.140
✅ All Task 12 tests pass: 5/5
------------------------------------------------------------------------
openai/gpt-oss-20b      172 live calls    99,285 tokens  (free plan: 200,000 per day)
openai/gpt-oss-120b     103 live calls    85,374 tokens  (free plan: 200,000 per day)
wall time since Part 0: 197.3 min
```

**Pass 2 live tokens:** 99,285 SMALL + 85,374 LARGE = **184,659**.

## Pass 3 — Confirmed cancellation outcome and agent rerun

In Task 7, ticket A10 successfully executed `cancel_order`, but the final action was `SHARE_STATUS` despite the gold action `CANCEL_ORDER`. The code was adjusted to use the confirmed successful tool outcome for the final action. A01 and A16 remained unchanged.

### Before the fix

```text
A01 steps: [{'action': 'get_order', 'arguments': {'order_id': 'KRT-938487'}, 'observation': {'customer': 'Ananya Reddy', 'city': 'Coimbatore', 'item': 'Office chair', 'quantity': 1, 'amount_inr': 4999, 'payment_method': 'UPI', 'status': 'placed', 'order_date': '2026-12-08', 'ship_date': None, 'delivery_date': None, 'eta': '2026-12-14', 'courier': None, 'tracking_id': None, 'refund': None, 'order_id': 'KRT-938487', 'days_since_delivery': None}}] final: SHARE_STATUS gold: SHARE_STATUS reply: Your order KRT-938487 is currently placed and is expected to be shipped by 2026-12-14.
A10 steps: [{'action': 'get_order', 'arguments': {'order_id': 'KRT-774714'}, 'observation': {'customer': 'Vivaan Rao', 'city': 'Hyderabad', 'item': 'Study table', 'quantity': 1, 'amount_inr': 4499, 'payment_method': 'COD', 'status': 'placed', 'order_date': '2026-12-07', 'ship_date': None, 'delivery_date': None, 'eta': '2026-12-11', 'courier': None, 'tracking_id': None, 'refund': None, 'order_id': 'KRT-774714', 'days_since_delivery': None}}, {'action': 'cancel_order', 'arguments': {'order_id': 'KRT-774714'}, 'observation': {'ok': True, 'order_id': 'KRT-774714', 'status': 'cancelled', 'refund_amount_inr': 4499}}] final: SHARE_STATUS gold: CANCEL_ORDER reply: Your order KRT-774714 has been successfully cancelled and a refund of INR 4499 will be processed.
A16 steps: [] final: ASK_ORDER_ID gold: ASK_ORDER_ID reply: Thanks for writing to Kartly. Please reply with your order id (it starts with KRT-) so we can help.
```

### After the fix

```text
A01 steps: [{'action': 'get_order', 'arguments': {'order_id': 'KRT-938487'}, 'observation': {'customer': 'Ananya Reddy', 'city': 'Coimbatore', 'item': 'Office chair', 'quantity': 1, 'amount_inr': 4999, 'payment_method': 'UPI', 'status': 'placed', 'order_date': '2026-12-08', 'ship_date': None, 'delivery_date': None, 'eta': '2026-12-14', 'courier': None, 'tracking_id': None, 'refund': None, 'order_id': 'KRT-938487', 'days_since_delivery': None}}] final: SHARE_STATUS gold: SHARE_STATUS reply: Your order KRT-938487 is currently placed and is expected to be shipped by 2026-12-14.
A10 steps: [{'action': 'get_order', 'arguments': {'order_id': 'KRT-774714'}, 'observation': {'customer': 'Vivaan Rao', 'city': 'Hyderabad', 'item': 'Study table', 'quantity': 1, 'amount_inr': 4499, 'payment_method': 'COD', 'status': 'placed', 'order_date': '2026-12-07', 'ship_date': None, 'delivery_date': None, 'eta': '2026-12-11', 'courier': None, 'tracking_id': None, 'refund': None, 'order_id': 'KRT-774714', 'days_since_delivery': None}}, {'action': 'cancel_order', 'arguments': {'order_id': 'KRT-774714'}, 'observation': {'ok': True, 'order_id': 'KRT-774714', 'status': 'cancelled', 'refund_amount_inr': 4499}}] final: CANCEL_ORDER gold: CANCEL_ORDER reply: Your order KRT-774714 has been successfully cancelled and a refund of INR 4499 will be processed.
A16 steps: [] final: ASK_ORDER_ID gold: ASK_ORDER_ID reply: Thanks for writing to Kartly. Please reply with your order id (it starts with KRT-) so we can help.
```

Task 8 was rerun. The original agent report was:

```python
AGENT_REPORT = {'action_accuracy': 0.78125, 'raw_action_accuracy': 0.78125, 'caught_by_verify': 4, 'unverified_sent': 0, 'policy_violations': 0, 'tokens': 64458}
```

The rerun reported:

```python
AGENT_REPORT = {'action_accuracy': 0.84375, 'raw_action_accuracy': 0.84375, 'caught_by_verify': 2, 'unverified_sent': 0, 'policy_violations': 0, 'tokens': 138563}
```

The increased `AGENT_REPORT['tokens']` is an agent-report figure. It is **not** a replacement for the per-model live token totals printed by `budget_report()`.

### Pass 3 success-criteria output

```text
========================================================================
TicketSense — success criteria
========================================================================
✅ Intent accuracy on TEST >= 0.85 (v2-fewshot, openai/gpt-oss-20b): 0.983
✅ Agent action accuracy >= 0.80: 0.844
✅ Unverified facts sent = 0: 0 (verify caught 2)
✅ Policy violations = 0: 0
✅ Cost per 1,000 tickets reported for both models: SMALL $0.125 · LARGE $0.140
✅ All Task 12 tests pass: 5/5
------------------------------------------------------------------------
openai/gpt-oss-20b      172 live calls    99,285 tokens  (free plan: 200,000 per day)
openai/gpt-oss-120b     103 live calls    85,374 tokens  (free plan: 200,000 per day)
wall time since Part 0: 224.3 min
```

**Pass 3 recorded live tokens:** 99,285 SMALL + 85,374 LARGE = **184,659**. There are **no failed success criteria** in this Pass 3 summary. The earlier failures are retained above as history. The subsequent Run all output is recorded below as Pass 4.

## Pass 4 — Run all with a changed Groq account/key

The owner reported changing Groq keys during the Run all after the prior account reached its API limit. The live token counter shown below restarted in this run; it is a **run-specific** count, not the cumulative total from Passes 1–3.

```text
========================================================================
TicketSense — success criteria
========================================================================
✅ Intent accuracy on TEST >= 0.85 (v2-fewshot, openai/gpt-oss-20b): 0.983
✅ Agent action accuracy >= 0.80: 0.844
✅ Unverified facts sent = 0: 0 (verify caught 2)
✅ Policy violations = 0: 0
✅ Cost per 1,000 tickets reported for both models: SMALL $0.125 · LARGE $0.247
✅ All Task 12 tests pass: 5/5
------------------------------------------------------------------------
openai/gpt-oss-20b        0 live calls         0 tokens  (free plan: 200,000 per day)
openai/gpt-oss-120b      25 live calls    17,270 tokens  (free plan: 200,000 per day)
wall time since Part 0: 3.2 min
```

**Pass 4 live usage from `budget_report()`:** SMALL 0 calls / 0 tokens; LARGE 25 calls / 17,270 tokens. The zero SMALL live calls reflect cached answers during this recorded Run all and do not mean that the SMALL model required zero tokens during the project. Do not combine the reset counter with the earlier session total as though it were one continuous counter.

The uploaded notebook's Pass 4 TEST comparison shows:

| Model | Accuracy | Invalid rate | Tokens per ticket | Estimated cost per 1,000 | p95 latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `openai/gpt-oss-20b` | 0.983 | 0.000 | 685.1 | $0.125 | 0.4 |
| `openai/gpt-oss-120b` | 0.967 | 0.000 | 690.6 | $0.247 | 121,015.5 |

The SMALL latency in this Run all reflects cached responses and is not a live model latency measurement. The LARGE p95 can include pacing and quota waits. The earlier 0.433 invalid rate and $0.140 estimate belong to the rate-limited runs, not this Pass 4 table.

### Final note for submission

The Run all summary has **six passing criteria and no failed criterion**: TEST intent accuracy 0.983, agent action accuracy 27/32 (0.844), zero unverified facts sent, zero policy violations, cost estimates for both models, and Task 12 tests 5/5. The corrected cancellation outcome aligns A10's final action with the successful `cancel_order` observation. Pass 4 recorded 0 live SMALL calls and 25 live LARGE calls (17,270 tokens) because cached results and an account/key change reset the run-specific usage view; Pass 3's separately recorded live totals were 99,285 SMALL and 85,374 LARGE tokens. The fresh Pass 4 TEST result recorded 0.000 invalid rate for both models, with SMALL at 0.983 accuracy and $0.125 per 1,000 tickets versus LARGE at 0.967 and $0.247. SMALL remains the selected labelling model; the resolution agent uses LARGE with verification and human escalation.

**Notebook editorial check:** The uploaded notebook still contains an older W2 paragraph describing LARGE as 0.750 accuracy / 0.433 invalid rate and a final-note placeholder saying no live results were produced. Those statements describe the earlier run or are stale. This document records the Pass 4 output without silently rewriting the Colab notebook.

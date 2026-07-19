---
name: booking-middleware-platform
description: Use when writing, reviewing, or refactoring any code in the booking middleware platform project — including the generic booking engine, domain configs (seat/slot/capacity/standing-event), the API gateway, the adaptive concurrency controller, LLM-based fraud scoring, the anomaly detector, or the evaluation harness comparing against a static rate-limiting baseline.
---

# Booking middleware platform — project conventions

## Core architectural constraint (do not violate)

This platform's central claim is: **one generic booking engine, serving multiple booking
domains (seat, slot, capacity, standing-event) through configuration — not through
per-domain code branches.**

- Never add `if domain == "seat"` style conditionals inside `src/engine/`. Domain-specific
  behavior belongs in `config/domains/*.yaml`, consumed through the `domain_adapter`
  interface.
- If a new requirement seems to need engine code changes for a specific domain, stop and
  flag it — that likely means the adapter interface is incomplete, not that the engine
  needs a special case.
- Adding a fifth domain later should require only a new YAML file, zero engine changes.

## Directory map

```
src/gateway/            entry point, auth, request validation, rate-limit + fraud pre-filter wiring
src/engine/              generic engine: booking_engine, config_loader, domain_adapter, state_store
src/concurrency_controller/   AI #1 — adaptive rate limits, worker threads, queue size
src/fraud_scoring/       AI #2 — rule-based pre_filter (sync) + llm_scorer (async, off booking path)
src/anomaly_detector/    AI #3 — statistical detection over aggregate booking patterns
src/data/                shared DB models, migrations, queue client
evaluation/              offline only — never imported by src/
config/domains/          one YAML per booking domain
config/rate_limit_defaults.yaml   static limits, also used as the experimental baseline
config/fraud_rules.yaml           pre-filter thresholds
```

## Module contracts

**`domain_adapter.py`** — defines the interface every domain config must satisfy
(booking unit type, hold duration, cancellation rule, capacity rule). Write this
interface before writing any domain config or engine logic that consumes it.

**`booking_engine.py`** — implements reserve/commit/cancel purely against the adapter
interface. It should never import anything from `config/domains/` directly by name.

**Fraud scoring** — `pre_filter.py` is synchronous and sits on the booking request path;
it must return in the sub-millisecond/low-millisecond range (simple rule checks only,
no network calls). `llm_scorer.py` is only ever invoked from `async_queue_worker.py`,
never from the gateway or engine directly. **The booking response must never wait on
the LLM call.**

**Concurrency controller** — reads real-time signals (`signal_collector.py`) and maps
them to decisions (`policy.py`). It replaces `rate_limit_defaults.yaml`'s static values
at runtime — the static config remains untouched, since evaluation needs it as the
baseline.

**Anomaly detector** — operates on aggregate/statistical features
(`feature_extractor.py`), not per-request rules. It's a separate concern from the fraud
pre-filter, which looks at individual requests.

**Evaluation (`evaluation/`)** — must not import from `src/` internals. It should
observe the system the same way an external client or log reader would, so its
presence never changes latency or behavior in `src/`.

## Hard "don't do this" rules

- Don't put fraud/anomaly logic inside `src/engine/` — they're layered on top, not
  fused in.
- Don't call `llm_scorer.py` synchronously from any request-handling path.
- Don't hardcode rate limits inside `src/gateway/middleware.py` — always route through
  either the static config (baseline mode) or the concurrency controller (adaptive mode),
  selectable, so the two are comparable in `evaluation/run_experiment.py`.
- Don't let `evaluation/` write to the same tables `src/data/models.py` defines for live
  bookings — keep evaluation runs isolated (separate schema/prefix or a dedicated test DB).

## Verification expectations

After implementing or changing the engine: run `tests/test_engine.py` against all four
domain configs and confirm behavior is identical in shape, differing only by config —
no engine code path should be domain-specific.

After implementing fraud scoring: confirm via `tests/test_fraud_scoring.py` that
disabling `llm_scorer.py` (simulating LLM downtime) does not change booking-path latency,
only fraud-label availability.

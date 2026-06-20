# ADR 0002: Split-conformal abstention for cost-asymmetric errors

**Status:** Accepted

## Context

The two screening errors are not symmetric:

- **False positive** (flagging a clean address): costs one analyst review, may delay
  a customer transaction.
- **False negative** (clearing an address with sanctioned or illicit exposure): is
  the OFAC enforcement action, the fine, the consent order.

A fixed confidence cutoff hand-tuned by the developer does not provide any formal
coverage guarantee. At the same time, abstaining too aggressively makes the system
useless by routing everything to a human.

The reference: Yadkori et al., *Mitigating LLM Hallucinations via Conformal
Abstention*, arXiv 2405.01563, 2024.

## Decision

Use **split-conformal abstention** at `alpha = 0.05`.

The nonconformity score for a case is `1 - confidence`, where `confidence` is the
value the determination model places in the fenced JSON block. A high nonconformity
score means the model is uncertain.

The threshold `tau` is the finite-sample-corrected conformal quantile of nonconformity
scores over correctly-decided cases in a **disjoint 40-case calibration split**:

```
rank = ceil((n + 1) * (1 - alpha))
tau  = sorted_nonconformities[rank - 1]   # 1-indexed
```

This is implemented in [`src/defi_agent/conformal.py:compute_tau`](../../src/defi_agent/conformal.py).

The calibration split (40 cases) is generated separately from the 80 eval cases by
`generate_graph.py`, using disjoint `CASE` anchor addresses, so there is no leakage
between calibration and evaluation.

At runtime the `abstain` node computes `nonconformity = 1 - determination.confidence`
and sets `abstained = True` when `nonconformity > tau`. The compiled threshold is
persisted at `config/conformal.json` (written by `make calibrate`).

When `config/conformal.json` does not exist (i.e. before calibration is run), the
system falls back to `DEFAULT_TAU = 0.5` and logs a WARNING. This is a conservative
default: any case where the model is less than 50% confident is abstained.

## Consequences

- **Calibration requires API keys and live calls** (`make calibrate` on the 40-case
  split). The test suite and mocked eval do not recalibrate; they load whatever
  threshold is present or use the default.
- **The 40-case calibration split must remain disjoint from the 80 eval cases.**
  Mixing them would inflate apparent eval performance. The co-generation in
  `generate_graph.py` enforces this structurally.
- **Alpha = 0.05 targets at most 5% miscoverage** on correctly-decided calibration
  cases. The empirical abstention rate is reported (not gated) in the eval summary.
- **`tau` is a single scalar.** There is no per-typology or per-tier threshold.
  A more granular calibration could reduce unnecessary abstention on clearly-clean
  cases, but is out of MVP scope.
- **Timeout on approval gate does not flow through conformal logic.** A timed-out
  freeze is a separate fail-safe (always → `pending` → `review`), not controlled by
  `tau`.

# heta layer-to-task-type agent — Filippo's notes

## How to run it

```powershell
# 1. venv + deps
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. API key (.env, not committed)
# .env: ANTHROPIC_API_KEY=sk-ant-...

# 3. run
python run.py                          # all 3 implementations
python run.py --impl impl_A_hasselt    # a single one, for smoke-testing (repeatable flag)

# 4. score against dev labels (impl_A only — the other two are blind)
python score.py predictions.jsonl labels_dev.csv --detail
```

`run.py` writes one JSON line per layer decision to `predictions.jsonl`, and prints cumulative
token usage to stderr when it finishes.

## Dev score, and what I expect on the two blind implementations

**Dev score (`impl_A_hasselt`, scored against `labels_dev.csv`):**

```
TOTAL COST 12   (0.50 per layer over 24 layers)
all-review baseline: 21   ·   perfect: 0
21/24 -> 22/24 correct, 100% coverage, 0% blast radius (no real work ever misrouted)
```

**What I expect on `impl_B_liege` (blind, French) and `impl_C_partner` (blind, English):**
I'd expect a **similar cost-per-layer, roughly 0.5–0.8**, so something like **11–18 total cost on
B (22 layers)** and **12–19 on C (24 layers)** — not lower than dev, possibly a bit higher. My
reasoning:
- The agent never hardcodes task-type logic and reads each catalogue's own `description` field
  rather than guessing from layer names, so the language change (nl → fr / en) shouldn't cause a
  systematic failure by itself — I did spot-check a handful of B/C decisions in `predictions.jsonl`
  by hand and the `reason`/`evidence` read as sensible given each catalogue.
- The one failure mode I *know* is still present (see below — miscalibrated confidence on
  genuinely ambiguous layers) is a reasoning limitation, not a language-specific one, so I'd expect
  it to show up proportionally on B/C too if they contain their own equivalents of
  `reserve_laag`/`kabel_glasvezel_OUD_v1`.
- The real unknown is "different granularity" (per the brief) — B/C could have layer types or
  schema shapes I never saw in dev, which is exactly the case a hardcoded rule would fail on and
  this agent is designed not to have any.

I'd rather give this honest range than a confident single number I can't actually verify without
the withheld labels.

## Biggest remaining failure classes, and why I left them

1. **Miscalibrated confidence on genuinely ambiguous layers.** In dev, the agent initially got all
   3 known ambiguous layers wrong (`reserve_laag`, `kabel_glasvezel_OUD_v1`,
   `bestaande_buis_hergebruik`) — it built a plausible-sounding story for each one and committed
   to `exclude` at 0.85–0.95 confidence instead of flagging `review`. I rewrote the system prompt's
   "review" framing around general triggers (info that only exists outside the file: a pending
   external survey, an authority question between two coexisting data versions, or a layer with
   zero features) instead of anything tied to these specific Dutch names, which fixed 1 of the 3.
   The remaining 2 are still wrong, cost `+6` each (`DECIDED_ON_AMBIGUOUS`, the cheapest wrong
   outcome — zero blast radius either time). **I stopped tuning here on purpose**: with ~30 minutes
   left, chasing the last 2 *specific dev layers* risked writing prompt language that overfits to
   this dev set's naming instead of generalizing to blind, which the brief lists as priority #1.
2. **No persisted execution trace.** The only artifact of a run is the final `reason`/`evidence`
   strings in `predictions.jsonl` — there's no log of which layers were sampled, in what order, or
   how many turns each implementation took. For a `review` decision in particular, a human
   reviewer currently has no way to see *what the agent actually looked at* before flagging it,
   only its final justification. Cut for time; see below.
3. **No partial-failure resilience across implementations.** `run.py` loops over all
   implementations and writes `predictions.jsonl` once at the very end. If one implementation ever
   hits `MAX_TURNS` or keeps failing `submit_decisions` validation, the whole run crashes and even
   the already-computed decisions for earlier implementations are lost, since nothing is written
   incrementally.

## What I cut for time, and what the next four hours would go on

Cut, in rough priority order for the next session:
- **Structured logging** of the tool-call trace per implementation (layer, tool, turn number,
  timestamp) — directly fixes failure class 2 above, and is the single highest-value thing I'd add
  first, since it makes every `review` decision auditable.
- **Per-implementation isolation in `run.py`**: wrap each `run_implementation` call in try/except
  and write `predictions.jsonl` incrementally (or per-implementation files merged at the end),
  so one bad implementation can't erase already-finished work.
- **A real automated test suite** (`tests/test_tools.py`, `tests/test_schema.py` with actual
  `pytest` assertions) — right now `tools.py`/`schema.py` were verified manually against real data
  during development, not locked in with regression tests.
- **Caching within one implementation's session**: `describe_layer` and `sample_features` both
  call `gpd.read_file` independently, so if Claude inspects the same layer with both tools it reads
  the file twice. Not a correctness bug, just wasted I/O — worth fixing once a real run's tool-call
  pattern is visible in the logging above.
- **A second, more principled pass at the review-calibration problem** — e.g. asking the model for
  a brief explicit self-check ("would this decision survive someone asking you to justify it using
  ONLY the file?") rather than relying on prompt wording alone. Deliberately not attempted now, for
  the overfitting reason explained above.
- Re-adding the deferred `ManifestConfig` file-existence validator (checks `geopackage`/`catalogue`
  paths from `manifest.json` actually exist on disk) — low risk here since the 3 files are known
  good, but cheap correctness hardening.

## Token cost

One full run across all 3 implementations (70 layer decisions total):

```
65,808 input tokens  ×  $3  / 1M tok = $0.197
15,772 output tokens ×  $15 / 1M tok = $0.237
                                        -------
                                        ≈ $0.43 total  (~$0.14 per implementation, ~$0.006/layer)
```

## Which AI coding tools I used, and where I had to correct or override them

I used **GitHub Copilot Chat (Claude Sonnet 4.5)** throughout, but not to generate the
implementation for me — I wrote essentially all of `config.py`, `tools.py`, `schema.py`,
`llm_client.py`, `orchestrator.py` and `run.py` by hand. Copilot's role was: explaining design
tradeoffs *before* I wrote each file, then reviewing what I'd written and catching mistakes. Some
concrete examples of real bugs it caught in my code (not stylistic nitpicks):
- An early `list_layers` called `gpd.read_file` (loads one layer's full feature data) instead of
  `gpd.list_layers` (reads just the layer metadata) — would have returned the wrong thing entirely.
- A field-name mismatch (`layer_name` vs. the `layer` key `score.py` actually expects) that would
  have made every single scored prediction register as "missing implementation and/or layer".
- The system-prompt wording for the review-calibration fix above was drafted by Copilot after I
  asked it to diagnose *why* the 3 dev layers were misclassified; I read its reasoning against the
  actual `reason`/`evidence` text and the real `labels_dev.csv` notes before accepting it.

Where I overrode or diverged from what it suggested: I chose `pydantic.BaseModel` over the
`dataclass` it originally used for `llm_client.py` (for consistency with `config.py`/`schema.py`);
I picked `list[str]` with a plain `= []` default for `evidence` over the `Field(default_factory=list)`
it initially proposed, once it explained pydantic (unlike a bare Python function/dataclass default)
safely deep-copies mutable defaults per instance; and I made the final call to stop tuning the
system prompt at 22/24 instead of continuing to chase the last 2 dev-only failures, to avoid
overfitting to this dev set instead of generalizing to blind. In general, Copilot tended to suggest more features/robustness than I had time to implement — I deliberately kept scope narrow to what I could ship correctly in the time available, rather than accept every suggestion.

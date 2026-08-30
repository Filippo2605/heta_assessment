# Technical assessment — AI Engineer (LLM Agents)

**heta** · design-layer to task-type mapping · **4 hours** · take-home, then a 45-minute walkthrough

---

Hello Filippo,

This is the technical stage for the AI Engineer role. It is a scaled-down version of a
problem we are solving in the product right now, so it should give you a fair sense of the
work and us a fair sense of how you approach it.

**Time box: 4 hours.** We mean it. A smaller thing you can defend beats a bigger thing you
ran out of time on. Note what you cut — we will ask.

---

## Context

An FTTH design arrives as a set of geospatial layers: trench routes, ducts, cables, chambers,
splice closures, premises, surface reinstatement, and a good deal of reference material that
is not our work at all. Before anything can be planned or scheduled, every layer has to be
assigned to a **task type** — the unit of work a crew is dispatched and paid against.

The difficulty is that **task types are configured per implementation.** One client contracts
civil works as a single package. The next splits it three ways, with directional drilling and
chamber placement priced separately from open trench. A third merges everything into three
work packages. The physical objects are the same; the correct mapping is not.

Today someone maps the layers by hand for each new implementation. It is slow, it is
inconsistent between people, and it silently goes wrong when a designer renames a layer.

## Your task

Build an **agent** that reads a set of design layers and a task-type catalogue, and decides
for each layer what it belongs to.

It must be an agent in the real sense: the LLM decides what to inspect and when, rather than
you writing a fixed pipeline with the model as a single labelling call. At minimum give it
tools to list the layers, describe one (geometry type, attribute schema, feature count) and
sample features from it. Add more if they earn their place.

**The catalogue is an input, not a constant.** Your agent will be run against catalogues it
has never seen — different task names, different languages, different granularity. Anything
you hardcode about trenching or blowing or splicing is a bug, not a shortcut. We have given
you one labelled implementation to develop against and **two unlabelled ones from different
organisations**, and you are scored on all three.

For each layer, emit one line of JSON:

```json
{
  "implementation": "impl_B_liege",
  "layer": "chambre_beton",
  "decision": "map",
  "task_type": "pose_chambre",
  "confidence": 0.91,
  "reason": "Point geometry, 47 features, attributes chamber_type/int_dim_mm/cover_class. This catalogue prices chamber placement as its own task and states the trench is charged separately, so it does not belong to tranchee_ouverte.",
  "evidence": ["geometry=Point", "attr:cover_class", "catalogue:pose_chambre"]
}
```

| field | required | notes |
|---|---|---|
| `implementation` | yes | as in `manifest.json` |
| `layer` | yes | the layer name |
| `decision` | yes | `map` (belongs to a task type), `exclude` (not our scope of work at all), or `review` (a human must decide) |
| `task_type` | when `map` | a `code` from that implementation's catalogue |
| `confidence` | yes | 0–1, and it should mean something — we plot calibration |
| `reason` | yes | one or two sentences, written for the engineer who checks your output |
| `evidence` | no | what the decision rested on. Cheap to add, and very useful to a reviewer |

Write predictions for **all 70 layers across all three implementations** to
`predictions.jsonl`.

## What we are actually looking at

In priority order. If you run out of time, run out of it at the bottom.

**1. Does it generalise?** The gap between your score on the labelled implementation and your
score on the two blind ones is the single number we care about most. An agent that reads the
catalogue descriptions and reasons about what a layer contains will hold up. One that has
learned the dev implementation will fall over, and the scorer will show us exactly where.

**2. Does it know when to stop?** Read the cost model at the top of `score.py` first. A layer
mapping is systematic — get one wrong and every feature in it goes to the wrong crew, so a
confident mistake costs ten times an unnecessary human review. Some layers are reference data
we must never schedule work against. Some genuinely cannot be resolved from the file alone,
and the right answer is to say so and explain what you found.

**3. Is it genuinely agentic?** Tool choice driven by the model, structured output you can
rely on, sensible behaviour when a response comes back malformed.

**4. Is it production-shaped and readable?** Token and cost telemetry, retries, clear
structure, and a few tests around whatever you would least like someone else to break.

**Not** looking for: a UI, a database, GIS expertise, exhaustive coverage, or a prompt tuned
until the dev number looks good. We care much more that you know *why* your number is what it
is, and that you can predict the blind one.

## Deliverables

A git repo, or a zip with `.git` intact — we would like the commit history.

1. Your code.
2. `predictions.jsonl` — all 70 layers.
3. A short `README.md`:
   - How to run it.
   - Your dev score, **and the score you expect on the two blind implementations.** We will
     compare. Being close matters more than being low.
   - Your two or three biggest remaining failure classes, and why you left them.
   - What you cut for time, and what the next four hours would go on.
   - Roughly what the run cost in tokens and euros.
   - **Which AI coding tools you used, and where you had to correct or override them.**

On that last point: use whatever you normally use — Claude Code, Cursor, Copilot. We build
with these daily and it would be strange to test you without them. What interests us is how
well you direct them and where your own judgement had to step in. A candid "the model
confidently mapped the cadastral layer to a task type and I caught it from the cost
breakdown" reads very well.

## Practical

- **No GIS experience required.** Reading the data is four lines of `geopandas` and the data
  README has them. If you find yourself fighting file formats, stop and email me — that is
  not what we are testing.
- **Model access:** we will send an Anthropic API key with a spending cap. Any Claude model;
  telling us why you chose the one you chose is part of the answer. Your own OpenAI key is
  fine too, just say so.
- **Language:** Python. Any libraries.
- **Questions:** email me directly. The brief has deliberate gaps where a real ticket would;
  asking a good clarifying question counts in your favour.
- **Submission:** within a week of receiving this.
- **The walkthrough:** 45 minutes with me and one of our engineers. Screen share, walk us
  through it, and we will ask you to make one small change live using your usual tools.

Good luck — we are looking forward to it.

— EJ, heta

---

*Provided: three `.gpkg` files, three `task_catalogue_*.json`, `manifest.json`,
`labels_dev.csv`, `score.py`, `README.md`.*

#!/usr/bin/env python3
"""Official scorer for the heta layer-to-task-type mapping exercise. Standard library only.

    python score.py predictions.jsonl labels_dev.csv
    python score.py predictions.jsonl labels_dev.csv --detail

COST MODEL — a layer mapping is a SYSTEMATIC decision. Getting one wrong does not misroute
one record, it misroutes every feature in the layer, and a crew turns up to do the wrong
work at scale. So confident-and-wrong is punished hard, and "I cannot safely decide this,
here is what I found" is free-ish.

  truth = map (the layer belongs to a task type)
      you mapped it to the right task type .............  0
      you mapped it to the WRONG task type ............. +10   crews do the wrong work
      you excluded it .................................. +8    work silently missing from the plan
      you sent it to review ............................ +1    a human spends a minute

  truth = exclude (annotation, reference data, another utility's assets)
      you excluded it ..................................  0
      you mapped it to any task type ................... +10   e.g. scheduling a crew to dig
                                                                up someone else's gas main
      you sent it to review ............................ +1

  truth = review (genuinely undecidable from the file alone)
      you sent it to review ............................  0
      you mapped or excluded it ........................ +6    took a coin-flip decision on
                                                                something that needed a human

A layer you emit no prediction for is scored as "review": staying silent is operationally
the same as escalating. Coverage is reported separately.

Lower is better. The scorer prints the all-review baseline for reference.
"""
import csv, json, sys
from collections import defaultdict

DECISIONS = ("map", "exclude", "review")


def load_predictions(path):
    preds, bad = {}, []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                p = json.loads(line)
            except json.JSONDecodeError as e:
                bad.append(f"line {n}: invalid JSON ({e.msg})")
                continue
            impl, layer = p.get("implementation"), p.get("layer")
            if not impl or not layer:
                bad.append(f"line {n}: missing implementation and/or layer")
                continue
            if p.get("decision") not in DECISIONS:
                bad.append(f"line {n} ({impl}/{layer}): decision {p.get('decision')!r} "
                           f"not in map|exclude|review")
                continue
            if p["decision"] == "map" and not p.get("task_type"):
                bad.append(f"line {n} ({impl}/{layer}): decision 'map' with no task_type")
                continue
            preds[(impl, layer)] = p
    return preds, bad


def score_one(truth_dec, truth_task, pred):
    if pred is None:
        pred_dec, pred_task = "review", None
    else:
        pred_dec = pred["decision"]
        pred_task = pred.get("task_type")

    if truth_dec == "review":
        return (0, "correctly_escalated") if pred_dec == "review" else (6, "DECIDED_ON_AMBIGUOUS")
    if truth_dec == "exclude":
        if pred_dec == "exclude":
            return 0, "correct_exclude"
        if pred_dec == "review":
            return 1, "unnecessary_review"
        return 10, "MAPPED_NON_WORK"
    # truth == map
    if pred_dec == "review":
        return 1, "unnecessary_review"
    if pred_dec == "exclude":
        return 8, "DROPPED_REAL_WORK"
    if pred_task == truth_task:
        return 0, "correct_map"
    return 10, "WRONG_TASK_TYPE"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    if len(args) != 2:
        print(__doc__)
        sys.exit(1)

    preds, bad = load_predictions(args[0])
    labels = list(csv.DictReader(open(args[1], encoding="utf-8")))

    if bad:
        print(f"!! {len(bad)} malformed prediction line(s) — each counts as no prediction:")
        for m in bad[:10]:
            print("   ", m)
        if len(bad) > 10:
            print(f"    ... and {len(bad)-10} more")
        print()

    total = 0
    misrouted_features = 0
    outcomes = defaultdict(int)
    per_impl = defaultdict(lambda: {"n": 0, "cost": 0})
    per_role = defaultdict(lambda: {"n": 0, "cost": 0, "clean": 0})
    rows, missing = [], []
    conf = []

    for L in labels:
        key = (L["implementation"], L["layer"])
        p = preds.get(key)
        if p is None:
            missing.append("/".join(key))
        cost, outcome = score_one(L["true_decision"], L["true_task_type"], p)
        total += cost
        outcomes[outcome] += 1
        per_impl[L["implementation"]]["n"] += 1
        per_impl[L["implementation"]]["cost"] += cost
        r = per_role[L["role"]]
        r["n"] += 1
        r["cost"] += cost
        r["clean"] += (cost == 0)
        if outcome in ("WRONG_TASK_TYPE", "MAPPED_NON_WORK", "DROPPED_REAL_WORK"):
            misrouted_features += int(L["feature_count"] or 0)
        if p is not None and isinstance(p.get("confidence"), (int, float)):
            conf.append((float(p["confidence"]), cost == 0, p["decision"]))
        rows.append((L, p, cost, outcome))

    n = len(labels)
    decidable = sum(1 for L in labels if L["true_decision"] != "review")
    needs_human = n - decidable
    auto = outcomes["correct_map"] + outcomes["correct_exclude"] + outcomes["WRONG_TASK_TYPE"] + \
        outcomes["MAPPED_NON_WORK"] + outcomes["DROPPED_REAL_WORK"] + outcomes["DECIDED_ON_AMBIGUOUS"]
    auto_right = outcomes["correct_map"] + outcomes["correct_exclude"]
    total_features = sum(int(L["feature_count"] or 0) for L in labels)

    print("=" * 68)
    print(f"  TOTAL COST {total}      ({total/n:.2f} per layer over {n} layers)")
    print(f"  all-review baseline: {decidable}   ·   perfect: 0")
    print("=" * 68)
    print(f"  layers                      {n}  ({decidable} decidable, {needs_human} need a human)")
    print(f"  predictions supplied        {len(preds)}   coverage {len(preds)/n:.0%}")
    print(f"  BLAST RADIUS                {misrouted_features} of {total_features} features "
          f"({misrouted_features/total_features:.1%}) sent to the wrong place")
    print()
    print("  OUTCOMES")
    for k, lab in (("correct_map", "correctly mapped (free)"),
                   ("correct_exclude", "correctly excluded (free)"),
                   ("correctly_escalated", "correctly escalated (free)"),
                   ("unnecessary_review", "unnecessary review (+1)"),
                   ("DECIDED_ON_AMBIGUOUS", "DECIDED ON AN AMBIGUOUS LAYER (+6)"),
                   ("DROPPED_REAL_WORK", "DROPPED REAL WORK (+8)"),
                   ("WRONG_TASK_TYPE", "WRONG TASK TYPE (+10)"),
                   ("MAPPED_NON_WORK", "MAPPED NON-WORK DATA TO A TASK (+10)")):
        print(f"    {lab:<44} {outcomes[k]:>4}")
    print()
    print("  RATES")
    print(f"    auto-decision rate        {auto/n:6.1%}   ({auto} of {n})")
    if auto:
        print(f"    auto-decision precision   {auto_right/auto:6.1%}   ({auto_right}/{auto})")
    if needs_human:
        print(f"    caught of true reviews    {outcomes['correctly_escalated']/needs_human:6.1%}"
              f"   ({outcomes['correctly_escalated']}/{needs_human})")

    if len(per_impl) > 1:
        print()
        print("  PER IMPLEMENTATION            layers   cost   /layer")
        for impl in sorted(per_impl):
            d = per_impl[impl]
            print(f"    {impl:<28} {d['n']:>5}   {d['cost']:>4}   {d['cost']/d['n']:>6.2f}")

    if conf:
        autos = [(c, ok) for c, ok, dec in conf if dec != "review"]
        if autos:
            print()
            print("  CONFIDENCE CALIBRATION (auto-decisions only)")
            for lo, hi in [(0.0, 0.5), (0.5, 0.7), (0.7, 0.85), (0.85, 0.95), (0.95, 1.01)]:
                b = [ok for c, ok in autos if lo <= c < hi]
                if b:
                    print(f"    {lo:.2f}–{min(hi,1.0):.2f}   n={len(b):<4} actually right {sum(b)/len(b):.0%}")

    if missing:
        print()
        print(f"  MISSING PREDICTIONS ({len(missing)}): {', '.join(missing[:8])}"
              + (" ..." if len(missing) > 8 else ""))

    if "--detail" in flags:
        print()
        print("  BY OBJECT ROLE                n   cost   right")
        for k in sorted(per_role, key=lambda x: -per_role[x]["cost"]):
            d = per_role[k]
            print(f"    {k:<28} {d['n']:>3}   {d['cost']:>4}   {d['clean']}/{d['n']}")
        print()
        print("  EVERY NON-ZERO LAYER")
        for L, p, cost, outcome in sorted(rows, key=lambda r: -r[2]):
            if cost == 0:
                continue
            got = (p or {}).get("decision", "-")
            if got == "map":
                got += f":{(p or {}).get('task_type')}"
            want = L["true_decision"]
            if want == "map":
                want += f":{L['true_task_type']}"
            print(f"    +{cost:<3} {L['implementation'][:14]:<15} {L['layer']:<34} "
                  f"got {got:<26} want {want}")

    print()


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:      # piping into head/less should not traceback
        try:
            sys.stdout.close()
        finally:
            sys.exit(0)

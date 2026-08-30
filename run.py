"""Entry point: run the agent over implementations in manifest.json and write
predictions.jsonl. Requires ANTHROPIC_API_KEY to be set.

Usage:
    python run.py                         # all implementations in manifest.json
    python run.py --impl impl_A_hasselt   # just one (repeatable), for smoke-testing
"""
from __future__ import annotations

import argparse
import sys
from dotenv import load_dotenv
from heta_agent.config import load_manifest
from heta_agent.llm_client import ClaudeClient
from heta_agent.orchestrator import run_implementation


# -----------------------------------------------------


OUTPUT_PATH = "predictions.jsonl"
load_dotenv()


# -----------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--impl", action="append", help="restrict to this implementation (repeatable)")
    args = parser.parse_args()

    manifest = load_manifest()
    if args.impl:
        unknown = set(args.impl) - set(manifest)
        if unknown:
            raise SystemExit(f"unknown implementation(s): {sorted(unknown)}")
        manifest = {name: manifest[name] for name in args.impl}

    client = ClaudeClient()

    all_decisions = []
    for name, impl in manifest.items():
        print(f"--- {name} ({impl.split}) ---", file=sys.stderr)
        all_decisions.extend(run_implementation(impl, client))

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        for d in all_decisions:
            f.write(d.model_dump_json(exclude_none=True) + "\n")

    usage = client.total_usage
    print(
        f"wrote {len(all_decisions)} decisions to {OUTPUT_PATH} "
        f"({usage.input_tokens} in / {usage.output_tokens} out tokens)",
        file=sys.stderr,
    )
    return 0


# -----------------------------------------------------


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""release-notes-forge / module vocabulary helper.

The config's `modules:` list is a controlled vocabulary: curation must reuse an
existing module, and a genuinely new area is appended only after human review.
This catches drift — any module in the data that is NOT in the vocabulary is
either a typo/synonym to fix, or a real new module to review-and-append.

  --list      print the current vocabulary
  (default)   scan --data and report modules used but not in the vocabulary
"""
from __future__ import annotations
import argparse, glob, sys
from collections import Counter
from pathlib import Path
import yaml


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--data")
    ap.add_argument("--list", action="store_true", help="print the vocabulary and exit")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    vocab = list(cfg.get("modules", []) or [])

    if args.list or not args.data:
        print("Module vocabulary (%d):" % len(vocab))
        for m in vocab:
            print(f"  - {m}")
        return 0

    used = Counter()
    for f in glob.glob(str(Path(args.data) / "*.yaml")):
        for e in (yaml.safe_load(Path(f).read_text(encoding="utf-8")) or {}).get("entries", []):
            if e.get("module"):
                used[e["module"]] += 1

    unknown = {m: n for m, n in used.items() if m not in vocab}
    if not unknown:
        print(f"✓ all {len(used)} module(s) in use are within the vocabulary")
        return 0
    print("⚠ modules used but NOT in the vocabulary "
          "(fix typo/synonym, or review + append to config modules:):")
    for m, n in sorted(unknown.items(), key=lambda kv: -kv[1]):
        print(f"  - {m}  ×{n}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

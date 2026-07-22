#!/usr/bin/env python3
"""release-notes-forge / PBI back-fill.

For each curated entry, resolve its source commit hashes and pull any numeric PBI
id out of the commit subject+body (e.g. #166257, #pbi155745), so the rendered
card can show a #PBI badge sales can cross-reference. Best-effort: entries whose
commits never carried a PBI number simply get no badge.

Rewrites data/<version>.yaml in place, adding `pbi: [...]` to entries that resolve
any. Idempotent.
"""
from __future__ import annotations
import argparse, re, subprocess
from pathlib import Path
import yaml

PBI_NUM = re.compile(r"#(?:pbi)?(\d{4,})", re.IGNORECASE)


def git_msg(repo: str, h: str) -> str:
    try:
        return subprocess.run(["git", "-C", repo, "show", "-s", "--format=%s%n%b", str(h)],
                              capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--data", required=True)
    args = ap.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    repo = cfg.get("repo_path", ".")

    total = 0
    for f in sorted(Path(args.data).glob("*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        changed = False
        for e in doc.get("entries", []):
            found: list[str] = []
            for h in e.get("source", []):
                for m in PBI_NUM.findall(git_msg(repo, h)):
                    if m not in found:
                        found.append(m)
            if found:
                if e.get("pbi") != found:
                    e["pbi"] = found
                    changed = True
                total += len(found)
        if changed:
            f.write_text(yaml.dump(doc, allow_unicode=True, sort_keys=False,
                                   default_flow_style=False), encoding="utf-8")
            print(f"  updated {f.name}")
    print(f"Back-filled {total} PBI references")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

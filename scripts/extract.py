#!/usr/bin/env python3
"""release-notes-forge / extract stage.

Deterministically pull *candidate functional units* out of a git repo for each
version tag in a range. A "functional unit" is the granularity a customer cares
about -- roughly one merged feature/fix branch or one PBI-tagged commit -- NOT a
raw commit. Output is JSON the curation stage (AI draft + human review) turns
into data/<version>.yaml.

Project-specific rules (tag pattern, branch include/exclude, PBI pattern,
customer detection) live in the project's .config.yaml, never here -- that is
what makes the skill portable across ecscore / ecs-ten / any repo.
"""
from __future__ import annotations
import argparse, json, re, subprocess, sys
from pathlib import Path

import yaml


def git(repo: str, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True, text=True, check=True,
    )
    return out.stdout


# Merge subject shapes we must handle:
#   Merge branch 'fix/foo' into develop
#   Merge feature/bar into develop
#   Merge feature/baz: 到期風險 Dashboard   (ecs-ten inline description)
MERGE_RE = re.compile(
    r"^Merge\s+(?:branch\s+)?'?(?P<branch>[^'\s:]+)'?"
    r"(?:\s+into\s+\S+)?(?::\s*(?P<desc>.+))?$"
)


def load_config(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def tags_in_range(repo: str, cfg: dict) -> list[str]:
    pat = re.compile(cfg["tag_pattern"])
    all_tags = [t for t in git(repo, "tag").splitlines() if pat.match(t)]
    # sort by version-ish creation date
    dated = []
    for t in all_tags:
        d = git(repo, "show", "-s", "--format=%ci", t).strip().splitlines()[-1]
        dated.append((d, t))
    dated.sort()
    ordered = [t for _, t in dated]
    rng = cfg.get("range", {})
    ft, tt = rng.get("from_tag"), rng.get("to_tag")
    if ft and ft in ordered:
        ordered = ordered[ordered.index(ft):]
    if tt and tt in ordered:
        ordered = ordered[: ordered.index(tt) + 1]
    return ordered


def tag_date(repo: str, tag: str) -> str:
    line = git(repo, "show", "-s", "--format=%ci", tag).strip().splitlines()[-1]
    return line.split()[0]


def units_between(repo: str, prev: str | None, tag: str, cfg: dict) -> list[dict]:
    fu = cfg["functional_unit"]
    inc = [re.compile(p) for p in fu.get("merge_branch_include", [])]
    exc = [re.compile(p) for p in fu.get("merge_branch_exclude", [])]
    pbi = re.compile(fu["pbi_pattern"]) if fu.get("pbi_pattern") else None
    rng = f"{prev}..{tag}" if prev else tag

    units: list[dict] = []
    seen_branch: set[str] = set()

    # 1) merged feature/fix branches -> strongest functional-unit signal
    merges = git(repo, "log", rng, "--merges",
                 "--pretty=format:%h\x1f%s\x1f%b\x1e")
    for rec in merges.split("\x1e"):
        rec = rec.strip()
        if not rec:
            continue
        h, subj, body = (rec.split("\x1f") + ["", ""])[:3]
        m = MERGE_RE.match(subj.strip())
        if not m:
            continue
        branch = m.group("branch")
        norm = re.sub(r"^worktree-", "", branch)  # strip auto-worktree prefix
        if not any(r.search(norm) for r in inc):
            continue
        if any(r.search(norm) for r in exc):
            continue
        if branch in seen_branch:
            continue
        seen_branch.add(branch)
        units.append({
            "hash": h,
            "kind": "merge",
            "branch": branch,
            "merge_desc": (m.group("desc") or "").strip(),
            "body": body.strip()[:400],
        })

    # 2) PBI-tagged non-merge commits (features shipped straight to trunk)
    if pbi:
        commits = git(repo, "log", rng, "--no-merges",
                      "--pretty=format:%h\x1f%s\x1e")
        for rec in commits.split("\x1e"):
            rec = rec.strip()
            if not rec:
                continue
            h, subj = (rec.split("\x1f") + [""])[:2]
            if pbi.search(subj):
                units.append({
                    "hash": h, "kind": "pbi", "subject": subj.strip(),
                })

    return units


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True, help="output dir for raw/<version>.json")
    args = ap.parse_args()

    cfg = load_config(args.config)
    repo = cfg.get("repo_path", ".")
    tags = tags_in_range(repo, cfg)
    if not tags:
        print("No tags matched range", file=sys.stderr)
        return 1

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    prev = git(repo, "describe", "--tags", "--abbrev=0", tags[0] + "^").strip() \
        if tags else None
    print(f"Product: {cfg.get('product')}  versions: {len(tags)}  "
          f"({tags[0]} .. {tags[-1]}), baseline prev={prev}")

    for i, tag in enumerate(tags):
        p = prev if i == 0 else tags[i - 1]
        units = units_between(repo, p, tag, cfg)
        payload = {
            "version": tag,
            "released": tag_date(repo, tag),
            "prev": p,
            "product": cfg.get("product"),
            "unit_count": len(units),
            "units": units,
        }
        (outdir / f"{tag}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {tag:16} <- {p or '(root)':16} units={len(units)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""release-notes-forge / extract stage.

Deterministically pull *candidate functional units* out of a git repo for each
version tag in a range. A "functional unit" is the granularity a customer cares
about -- roughly one merged feature/fix branch or one PBI-tagged commit -- NOT a
raw commit. Output is JSON the curation stage (AI draft + human review) turns
into data/<version>.yaml.

Versions already curated are SEALED: if data/<tag>.yaml exists, this stage skips
the tag entirely (and removes any stale raw/<tag>.json). A reviewed file is a
decision -- `entries: []` means "reviewed, nothing to tell customers", and units
absent from it were left out on purpose. Only an explicit --recurate <tags>
re-opens one, which the agent may pass only when the human names the version or
range. This is what keeps curation from drifting back over reviewed text.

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


def git_ok(repo: str, *args: str) -> str | None:
    """Run git, returning None instead of raising when the command fails.

    For probes where "no answer" is a legitimate outcome (e.g. asking for the
    tag before the first one, which does not exist in a young repo).
    """
    out = subprocess.run(
        ["git", "-C", repo, *args], capture_output=True, text=True,
    )
    return out.stdout.strip() if out.returncode == 0 else None


def baseline_prev(repo: str, first_tag: str) -> str | None:
    """The tag preceding `first_tag`, or None to mean "from the repo's start".

    Two ways there is legitimately no earlier tag, both of which used to crash
    the whole run on a young repo:
      * `first_tag` sits on the root commit, so `<tag>^` is not a valid object;
      * there is history before it but nothing in it is tagged
        ("No tags can describe …").
    Returning None makes units_between() diff from the root commit instead,
    which is the right reading of "everything up to the first release".
    """
    return git_ok(repo, "describe", "--tags", "--abbrev=0", f"{first_tag}^")


# Merge subject shapes we must handle:
#   Merge branch 'fix/foo' into develop
#   Merge feature/bar into develop
#   Merge feature/baz: 到期風險 Dashboard   (ecs-ten inline description)
#   Merge: AI 合約審閱助手 POC               (ecs-ten bare-colon, no branch name)
MERGE_RE = re.compile(
    r"^Merge"
    r"(?:\s+(?:branch\s+)?'?(?P<branch>[^'\s:]+)'?(?:\s+into\s+\S+)?)?"
    r"(?::\s*(?P<desc>.+))?$"
)


def load_config(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def tags_in_range(repo: str, cfg: dict) -> tuple[list[str], list[str]]:
    """Version tags matching the config, chronologically, narrowed to `range`.

    Returns (tags, warnings). A `range` bound that matches no tag is reported
    rather than silently ignored -- quietly widening to every version is how a
    typo'd from_tag turns into a full re-extract nobody asked for.
    """
    pat = re.compile(cfg["tag_pattern"])
    all_tags = [t for t in git(repo, "tag").splitlines() if pat.match(t)]
    # sort by version-ish creation date
    dated = []
    for t in all_tags:
        d = git(repo, "show", "-s", "--format=%ci", t).strip().splitlines()[-1]
        dated.append((d, t))
    dated.sort()
    ordered = [t for _, t in dated]

    warnings: list[str] = []
    rng = cfg.get("range", {})
    ft, tt = rng.get("from_tag"), rng.get("to_tag")
    for label, bound in (("from_tag", ft), ("to_tag", tt)):
        if bound and bound not in ordered:
            warnings.append(
                f"range.{label}: '{bound}' matches no tag in this repo — bound "
                f"ignored. Check the spelling, or that the tag is fetched "
                f"(`git fetch --tags`) and matches tag_pattern "
                f"'{cfg['tag_pattern']}'."
            )
    if ft and ft in ordered:
        ordered = ordered[ordered.index(ft):]
    if tt and tt in ordered:
        ordered = ordered[: ordered.index(tt) + 1]
    return ordered, warnings


def tag_date(repo: str, tag: str) -> str:
    line = git(repo, "show", "-s", "--format=%ci", tag).strip().splitlines()[-1]
    return line.split()[0]


def units_between(repo: str, prev: str | None, tag: str, cfg: dict) -> list[dict]:
    fu = cfg["functional_unit"]
    inc = [re.compile(p) for p in fu.get("merge_branch_include", [])]
    exc = [re.compile(p) for p in fu.get("merge_branch_exclude", [])]
    pbi = re.compile(fu["pbi_pattern"]) if fu.get("pbi_pattern") else None
    conv_types = fu.get("include_conventional_types") or []
    conv = re.compile(r"^(?:" + "|".join(conv_types) + r")(?:\([^)]*\))?!?:") \
        if conv_types else None
    rng = f"{prev}..{tag}" if prev else tag

    units: list[dict] = []
    seen_branch: set[str] = set()
    seen_hash: set[str] = set()
    branch_commits: set[str] = set()  # full hashes that arrived via a topic branch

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
        branch = m.group("branch")            # may be None ('Merge: <desc>')
        desc = (m.group("desc") or "").strip()
        # Skip structural mainline merges (e.g. 'Merge branch develop' onto master,
        # or a bare 'Merge' with no topic) — their side is the trunk, not a branch.
        if branch in ("develop", "master") or (not branch and not desc):
            continue
        norm = re.sub(r"^worktree-", "", branch) if branch else ""
        # Record commits that arrived via this topic merge so the direct-commit
        # scan (block 3) doesn't re-surface them.
        if conv:
            parents = git(repo, "rev-list", "--parents", "-n", "1", h).split()
            if len(parents) >= 3:
                for sh in git(repo, "rev-list", f"{parents[1]}..{parents[2]}").split():
                    branch_commits.add(sh)
        # Capture as a unit: a named branch matching include (and not exclude), OR a
        # 'Merge: <desc>' topic merge (no branch name but carries a description).
        included = bool(branch) and any(r.search(norm) for r in inc) \
            and not any(r.search(norm) for r in exc)
        desc_merge = (not branch) and bool(desc)
        if not (included or desc_merge):
            continue
        if branch:
            if branch in seen_branch:
                continue
            seen_branch.add(branch)
        units.append({
            "hash": h,
            "kind": "merge",
            "branch": branch or "",
            "merge_desc": desc,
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
                seen_hash.add(h)

    # 3) direct conventional-commit fixes/features committed straight to the trunk
    #    (no merge, no PBI). Exclude commits that arrived via a topic branch (block 1
    #    recorded them) — those are already covered by their merge unit. What remains
    #    was committed directly, and would otherwise be silently missed.
    if conv:
        commits = git(repo, "log", rng, "--no-merges",
                      "--pretty=format:%h\x1f%H\x1f%s\x1e")
        for rec in commits.split("\x1e"):
            rec = rec.strip()
            if not rec:
                continue
            h, full, subj = (rec.split("\x1f") + ["", "", ""])[:3]
            if h in seen_hash or full in branch_commits:
                continue
            if conv.match(subj.strip()):
                units.append({
                    "hash": h, "kind": "commit", "subject": subj.strip(),
                })
                seen_hash.add(h)

    return units


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True, help="output dir for raw/<version>.json")
    ap.add_argument("--data", default=None,
                    help="curated data dir; a version with data/<tag>.yaml is "
                         "SEALED and skipped (default: <out>/../data)")
    ap.add_argument("--recurate", default="",
                    help="comma-separated tags (or 'all') to extract even though "
                         "they are sealed — only when the human explicitly asks "
                         "to re-curate that version/range")
    args = ap.parse_args()

    cfg = load_config(args.config)
    repo = cfg.get("repo_path", ".")
    tags, warnings = tags_in_range(repo, cfg)
    for w in warnings:
        print(f"⚠ {w}", file=sys.stderr)
    if not tags:
        pat = cfg["tag_pattern"]
        total = len(git(repo, "tag").splitlines())
        print(f"✗ No version tags to extract in {Path(repo).resolve()}.\n"
              f"  tag_pattern '{pat}' matched none of the {total} tag(s) there.",
              file=sys.stderr)
        if total:
            print("  Tags present (first 10): "
                  + ", ".join(git(repo, "tag").split()[:10]), file=sys.stderr)
            print("  → Fix tag_pattern in the config to match how this product "
                  "tags releases.", file=sys.stderr)
        else:
            print("  → This repo has no tags at all. Run `git fetch --tags`, or "
                  "check repo_path in the config.", file=sys.stderr)
        return 1

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    datadir = Path(args.data) if args.data else outdir.parent / "data"

    # A version whose data/<tag>.yaml exists has been through human review; its
    # content -- including `entries: []` and the units the reviewer deliberately
    # left out -- is a decision, not a gap. Extract refuses to re-open it so the
    # curation stage cannot silently rewrite reviewed customer-facing text.
    unlock = {t.strip() for t in args.recurate.split(",") if t.strip()}
    unlock_all = "all" in unlock
    sealed = {
        t for t in tags
        if (datadir / f"{t}.yaml").exists() and not (unlock_all or t in unlock)
    }

    prev = baseline_prev(repo, tags[0])
    baseline = prev if prev else "(repo start — no earlier tag)"
    print(f"Product: {cfg.get('product')}  versions: {len(tags)}  "
          f"({tags[0]} .. {tags[-1]}), baseline prev={baseline}")

    pending: list[str] = []
    for i, tag in enumerate(tags):
        p = prev if i == 0 else tags[i - 1]
        if tag in sealed:
            # drop any raw left by an earlier run so nothing invites re-curation
            stale = outdir / f"{tag}.json"
            if stale.exists():
                stale.unlink()
            print(f"  {tag:16} [sealed ✓ curated — skipped]")
            continue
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
        pending.append(tag)
        print(f"  {tag:16} <- {p or '(root)':16} units={len(units)}")

    if pending:
        print(f"→ {len(pending)} version(s) to curate: {', '.join(pending)}"
              f"  ({len(sealed)} sealed)")
    else:
        print(f"→ nothing to curate — all {len(sealed)} version(s) in range are "
              f"sealed. data/ is up to date; re-render only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

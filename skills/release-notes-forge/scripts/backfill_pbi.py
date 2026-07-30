#!/usr/bin/env python3
r"""release-notes-forge / PBI back-fill.

For each curated entry, resolve its source commit hashes and pull any numeric PBI
id out of the commit subject+body (e.g. #166257, #pbi155745), so the rendered
card can show a #PBI badge sales can cross-reference. Best-effort: entries whose
commits never carried a PBI number simply get no badge.

Rewrites data/<version>.yaml in place, adding `pbi: [...]` to entries that resolve
any. Idempotent.

What counts as a PBI id is product-specific, so the pattern comes from the
project's `functional_unit.pbi_pattern` rather than a constant here. ecs-ten uses
6-digit ids, and a hardcoded `\d{4,}` swallowed an upstream GitHub issue
reference (`#1553`) quoted in a commit body — putting an id on a customer-facing
card that sales cannot look up anywhere.
"""
from __future__ import annotations
import argparse, re, subprocess
from pathlib import Path
import yaml

# Fallback only — used when the project's config declares no pbi_pattern.
PBI_NUM_DEFAULT = re.compile(r"#(?:pbi)?(\d{4,})", re.IGNORECASE)


def build_pbi_re(cfg: dict) -> re.Pattern[str]:
    """Honour functional_unit.pbi_pattern, ensuring it captures the number.

    extract.py only needs to *detect* a PBI, so a project's pattern legitimately
    has no capture group for the digits (e.g. '#(pbi)?\\d{6,}'). Here we need the
    number itself, so wrap the digit run when the pattern doesn't capture it.
    """
    raw = ((cfg.get("functional_unit") or {}).get("pbi_pattern") or "").strip()
    if not raw:
        return PBI_NUM_DEFAULT
    wrapped = re.sub(r"(\\d(?:\{[\d,]*\}|\+|\*)?)", r"(\1)", raw, count=1)
    for pat in (wrapped, raw):
        try:
            c = re.compile(pat, re.IGNORECASE)
        except re.error:
            continue
        if c.groups >= 1:
            return c
    print(f"⚠ pbi_pattern {raw!r} cannot capture a number — using the default")
    return PBI_NUM_DEFAULT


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
    pbi_re = build_pbi_re(cfg)

    total = 0
    for f in sorted(Path(args.data).glob("*.yaml")):
        text = f.read_text(encoding="utf-8")
        doc = yaml.safe_load(text) or {}
        pending: list[tuple[dict, list[str]]] = []
        for e in doc.get("entries", []):
            found: list[str] = []
            for h in e.get("source", []):
                for m in pbi_re.finditer(git_msg(repo, h)):
                    # A project pattern may carry extra groups (e.g. the optional
                    # 'pbi' literal in '#(pbi)?\d{6,}'), so take the first group
                    # that is all digits rather than the first non-empty one.
                    num = next((g for g in m.groups() if g and g.isdigit()), None)
                    if num and num not in found:
                        found.append(num)
            if found:
                if e.get("pbi") != found:
                    pending.append((e, found))
                total += len(found)
        if not pending:
            continue  # nothing to add — leave the curated file byte-identical
        # Insert `pbi:` textually so hand-written formatting (flow-style source
        # lists, 2-space list indent) survives; a yaml.dump round-trip would
        # rewrite every line of a human-reviewed file for a one-line addition.
        lines = text.split("\n")
        for e, found in reversed(pending):
            title = e.get("title", "")
            idx = next((i for i, ln in enumerate(lines)
                        if ln.lstrip().startswith("- title:") and title in ln), None)
            if idx is None:
                print(f"  ⚠ {f.name}: cannot locate entry {title!r} — skipped")
                continue
            indent = " " * (len(lines[idx]) - len(lines[idx].lstrip()) + 2)
            end = next((j for j in range(idx + 1, len(lines))
                        if lines[j].strip() and not lines[j].startswith(indent)),
                       len(lines))
            body = lines[idx:end]
            keep = [ln for ln in body if not re.match(rf"{indent}pbi:", ln)]
            keep.append(f"{indent}pbi: [{', '.join(repr(str(x)) for x in found)}]")
            lines[idx:end] = keep
        f.write_text("\n".join(lines), encoding="utf-8")
        print(f"  updated {f.name}")
    print(f"Back-filled {total} PBI references")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

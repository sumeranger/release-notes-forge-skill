# release-notes-forge

A Claude Code plugin that turns a product repo's **git version tags** into
**curated, client-facing release notes** — the "what changed between versions"
a salesperson shows a customer, in business language, filtered to what that
customer actually gets.

## Why

Git changelog tools are abundant but developer-facing (commit granularity,
engineering language). The hard part of a *customer* release note is not
extraction — it's **translation + curation**. This plugin splits the job into
three stages and puts the human where they add value (reviewing a short YAML),
not where they don't (hand-editing HTML).

```
① extract (machine)   →   ② curate (AI draft + human review)   →   ③ render
   git → raw/*.json         data/*.yaml  ← SSOT                     site HTML
```

**`data/*.yaml` is the single source of truth.** HTML is regenerated from it.

## Install

The canonical source is the remote git repo. Clone it (to any location you like),
then register the clone as a marketplace — `/plugin marketplace add` does not
accept `ssh://` URLs, so the two-step clone-then-add is required; the clone is
just a local checkout of the remote, not a local-only origin.

```bash
# Step 1 (shell): clone the remote to a stable location
git clone ssh://git@gitlab.webpat.co:2222/hank.hsueh/release-notes-forge-skill.git \
  ~/repo/release-notes-forge-skill
```

```
# Step 2 (Claude Code): add the clone + install
/plugin marketplace add ~/repo/release-notes-forge-skill
/plugin install release-notes-forge@release-notes-forge-skill
```

Update later: `git pull` in the clone, then `/plugin update`.

Then, from any product repo, invoke the `release-notes-forge` skill (or ask
Claude to "prepare client release notes for <version range>").

## Usage (run with $PWD at the product repo)

`${CLAUDE_PLUGIN_ROOT}` is set by Claude Code to the installed plugin's path — no
machine-specific path is baked in anywhere.

```bash
P="${CLAUDE_PLUGIN_ROOT}"   # resolved by Claude Code at run time
python3 "$P/scripts/extract.py"      --config release-notes/.config.yaml --out  release-notes/raw
# … AI drafts release-notes/data/*.yaml, a human reviews …
python3 "$P/scripts/backfill_pbi.py" --config release-notes/.config.yaml --data release-notes/data
python3 "$P/scripts/render.py"       --config release-notes/.config.yaml --data release-notes/data \
                                     --out release-notes/site/index.html
```

## Portability

Everything project-specific lives in the product repo's
`release-notes/.config.yaml` — tag pattern, customer model, branch include/
exclude, PBI pattern. The scripts and skill never change between projects.

`examples/poc/` holds two real worked outputs — **ECS Core** (v8, per-customer
builds) and **ECS Ten** (v10, single SaaS) — with different tag schemes and
commit conventions, demonstrating the config is the only difference.

## Rendered output features

Version-range picker · customer / module / change-type filters · full-text
search · behavior-change highlighting · 🔒 admin-only badges · #PBI
cross-reference badges · **export current view** as a standalone HTML to hand a
client (client-side, data never leaves).

See `skills/release-notes-forge/SKILL.md` for the full pipeline and schema.

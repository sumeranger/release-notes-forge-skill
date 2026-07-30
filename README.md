# release-notes-forge

An [agent skill](https://github.com/vercel-labs/skills) that turns a product
repo's **git version tags** into **curated, client-facing release notes** — the
"what changed between versions" a salesperson shows a customer, in business
language, filtered to what that customer actually gets.

## 👀 Preview

See what the skill produces before you install:
**[`examples/demo/preview.html`](examples/demo/preview.html)** — a single
self-contained HTML file. Download it and open in any browser, or just send the
file to whoever needs to see it (no server, no account; it's the same kind of
self-contained page the skill's **Export** button produces).

Pick a version range, filter by customer / module / change-type, export a
client-ready HTML. The demo uses **fictional data** (Contoso 合約雲 with
Northwind / Fabrikam / Tailspin as customers) and showcases every feature:
⚠️ behaviour-change highlighting, 🔒 admin-only badges, #PBI cross-reference
badges, per-customer scoping, and behind-the-scenes ("幕後強化") entries.

Prefer email? The same data also renders to **Markdown** for a mail thread — see
[`examples/demo/preview.md`](examples/demo/preview.md) (`render_md.py`).

## Why

Git changelog tools are abundant but developer-facing (commit granularity,
engineering language). The hard part of a *customer* release note is not
extraction — it's **translation + curation**. This skill splits the job into
three stages and puts the human where they add value (reviewing a short YAML),
not where they don't (hand-editing HTML).

```
① extract (machine)   →   ② curate (AI draft + human review)   →   ③ render
   git → raw/*.json         data/*.yaml  ← SSOT                     site HTML
```

**`data/*.yaml` is the single source of truth.** HTML is regenerated from it.

## Install

Installed with the [Skills CLI](https://github.com/vercel-labs/skills) straight
from the git remote — no central registry, no clone step. It pulls over your
existing SSH access to the private GitLab.

```bash
# into the current project (./.<agent>/skills/), or add --global for ~
npx skills add ssh://git@gitlab.webpat.co:2222/ecs-services1/release-notes-forge-skill.git
```

The skill is **self-contained** — its `scripts/` ship inside the skill directory,
so the extract / render / back-fill tooling installs alongside `SKILL.md`. Update
later by re-running the same `npx skills add`.

Then, from any product repo, invoke the `release-notes-forge` skill (or ask your
agent to "prepare client release notes for <version range>").

## Usage (run with $PWD at the product repo)

Scripts resolve against the installed skill's directory — no machine-specific
path is baked in anywhere. `$S` below is wherever the Skills CLI placed the skill
(e.g. `.claude/skills/release-notes-forge`).

```bash
S="<installed-skill-dir>"
python3 "$S/scripts/extract.py"      --config release-notes/.config.yaml --out  release-notes/raw
# … AI drafts release-notes/data/*.yaml, a human reviews …
python3 "$S/scripts/backfill_pbi.py" --config release-notes/.config.yaml --data release-notes/data
python3 "$S/scripts/render.py"       --config release-notes/.config.yaml --data release-notes/data \
                                     --out release-notes/site/index.html
```

Curation only ever touches versions with **no** `data/<version>.yaml`. A version
that already has one has been human-reviewed and is **sealed** — `extract.py`
skips it (`[sealed ✓ curated — skipped]`) so the AI cannot rewrite approved
customer-facing text or "fill gaps" the reviewer left on purpose. Re-open one
deliberately with `--recurate v8.2607.1` (or `--recurate all`).

## Portability

Everything project-specific lives in the product repo's
`release-notes/.config.yaml` — tag pattern, customer model, branch include/
exclude, PBI pattern. The scripts and skill never change between projects.

`examples/demo/` holds a complete worked output on fictional data — a `.config.yaml`
plus per-version `data/*.yaml` and the rendered `preview.html` — so you can see the
whole pipeline's shape (config → SSOT → HTML) before pointing it at a real repo.

## Rendered output features

Version-range picker · customer / module / change-type filters · full-text
search · behavior-change highlighting · 🔒 admin-only badges · #PBI
cross-reference badges · **export current view** as a standalone HTML to hand a
client (client-side, data never leaves).

See `skills/release-notes-forge/SKILL.md` for the full pipeline and schema.

## Version history

| version | change |
|---|---|
| 1.2.1 | Fix: `backfill_pbi.py` ignored the project's `pbi_pattern` and hardcoded `\d{4,}`, so an upstream GitHub issue quoted in a commit body (`#1553`) landed on a customer card as a PBI sales cannot look up. It now honours the configured pattern (wrapping the digit run when the pattern has no capture group), picks the digit group rather than the first non-empty one, and inserts `pbi:` textually so a one-line addition no longer reformats a human-reviewed YAML file. |
| 1.2.0 | Range picker reads **old → new** (older version on the left, matching the arrow); title, export filename and the Markdown header follow the same direction. Internal/engineering cards get a distinct look when revealed — hatched background, muted left edge and an 「內部」 corner tag — so they never read as customer-facing at a glance. |
| 1.1.1 | Fix: a first version tag with no earlier tag (root-commit tag, or untagged history before it) crashed the run — it now means "from the repo's start". Diagnostics: a `range` bound matching no tag warns instead of silently widening to every version, and "no tags" says which pattern missed which tags. |
| 1.1.0 | **Curated versions are sealed** — `extract.py` skips any version with an existing `data/<v>.yaml` (and clears stale raw), so curation never rewrites human-reviewed text; `--recurate <tags>\|all` re-opens one on request. |
| 1.0.0 | Initial: extract → curate → render (HTML + Markdown), controlled `modules:` vocabulary, `foreign_products:`, internal entries hidden-by-default with a viewer toggle. |

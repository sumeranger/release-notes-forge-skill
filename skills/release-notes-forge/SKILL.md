---
name: release-notes-forge
version: 1.2.1
description: >
  Turn a product repo's git version tags into curated, client-facing release
  notes. Invoke when someone needs "what changed between versions" written for
  customers (not developers) — a sales-facing changelog, version-diff summary,
  or "prepare release notes for vX". Three stages: extract (git → functional
  units), curate (AI drafts business-language YAML, human reviews), render
  (interactive self-contained HTML). Portable — all project-specific rules live
  in the product repo's release-notes/.config.yaml, never in the skill.
---

# release-notes-forge

Sales needs to tell a customer "here's what changed between the version you have
and the one we're shipping" — in language a legal/department head understands,
filtered to what *that* customer actually gets. Git has the raw truth but in
developer language and commit granularity. This skill bridges the gap.

This skill is self-contained: its scripts live in `scripts/` next to this file.
Resolve `scripts/<name>.py` against this skill's base directory (the agent
provides it on activation) to get the absolute path. Run every stage with `$PWD`
at the **product repo root** (the one that contains, or will contain,
`release-notes/`).

## Core principle: three stages, one seam

```
① extract (machine)   →   ② curate (AI draft + human review)   →   ③ render
   git → raw/*.json         data/*.yaml  ← THE SSOT                site HTML
```

**The YAML in `release-notes/data/` is the single source of truth**, not the
HTML. HTML is a derivative you regenerate anytime. Humans review the YAML (a few
lines each), never hand-edit HTML. Non-negotiable — it is what keeps curation
effort from rotting.

## Layout inside the product repo (committed)

```
release-notes/
├── .config.yaml          # project-specific rules (the portability seam)
├── data/                 # SSOT — curated YAML, one file per version, diffable
│   └── v8.2607.3.yaml
└── site/                 # derivative — regenerated; may be .gitignore'd
    └── index.html
```

## Stage ① — extract

`python3 scripts/extract.py --config release-notes/.config.yaml --out release-notes/raw`

Pulls **functional units** (not raw commits) per version: merged feature/fix
branches + PBI-tagged commits, filtered by `.config.yaml`. Deterministic, no AI.
Emits `raw/<version>.json`. The `feat/* fix/*` merge branches (merged `--no-ff`)
are the natural feature boundaries; include/exclude patterns drop plumbing
(dockerfile, tests, mocks, CI, docs).

**Curated versions are sealed — extract skips them.** A version with an existing
`data/<version>.yaml` has been through human review, so extract prints
`[sealed ✓ curated — skipped]`, writes no raw for it, and deletes a stale
`raw/<version>.json` from an earlier run. You therefore only ever see raw for
versions that still need curating; when everything in range is sealed it says so
and there is nothing to do.

## The sealing rule (read before touching `data/`)

**An existing `data/<version>.yaml` is frozen. Never read, edit, add to, or "fill
gaps in" it.** The reviewed file is a *decision*, and that includes what is
*not* in it:

- `entries: []` means **"reviewed — nothing worth telling customers"**. It does
  not mean "not done yet".
- A unit present in git but absent from the YAML was **left out on purpose**. The
  raw-vs-data difference is the *product* of human review, not a gap in it.

So **never diff raw against `data/` hunting for missed units**, and never patch an
old version because a commit looks customer-relevant. Silently rewriting reviewed
customer-facing text is the worst failure this skill can have: sales may hand a
client wording nobody approved, and it recurs on every invocation. A genuine
omission staying frozen is recoverable any time by asking; unreviewed text
reaching a customer is not.

**Curate only versions that have no `data/` file.** Re-open a sealed version
*only* when the human explicitly names it — "re-curate v8.2605.x", "redo
v8.2607.1":

```bash
python3 scripts/extract.py --config … --out … --recurate v8.2607.1   # or: --recurate all
```

Absent that explicit instruction, `--recurate` is off limits. (The human can also
simply delete the YAML.) Mechanical stages are **not** restricted —
`backfill_pbi.py` and `render.py` are deterministic and idempotent, so they always
process every version. What is frozen is *AI judgement*, not recomputation.

### "update" / "refresh" with no new version

`update` means: fetch tags → curate each base tag that has **no** `data/` file →
re-render. If there are none, say so plainly and stop:

> 已 fetch tags：最新 base tag 仍是 vX.Y.Z。無待策展版本。無事可做。

Do **not** survey, list, or comment on what older versions left out — report no
raw-vs-data difference unless the human asks for an audit. Volunteering that list
is how an agent talks itself into editing sealed files.

## Stage ② — curate (the value stage)

For each `raw/<version>.json`, draft `data/<version>.yaml`, translating
engineering language to business language and classifying each entry. **Then a
human (PM / sales) reviews.** Never auto-publish without review. Read commit
bodies with `git -C <repo_path> show <hash>` when a unit is unclear.

`raw/` holds *only* versions that still need curating (sealed ones are skipped
upstream), so every file you find there is yours to draft — and if `raw/` is
empty, curation is done, not pending.

Per-entry schema:

```yaml
- title: 系統管理中心
  type: feature | improvement | fix | behavior-change   # behavior-change = ⚠ customer-sensitive
  module: 系統管理
  customer_scope: all            # or [northwind] when clearly customer-specific
  client_visible: true           # false = hidden by default, revealed by the viewer's toggle
  hidden_reason: 工程模式          # when client_visible:false — why (工程模式/內部重構/系統整合…)
  audience: admin                # optional; admin = 系統管理員 badge (not a general-user capability)
  summary: 一句話，客戶讀得懂「對我的影響」
  source: [f2a3b4c]              # hashes; multiple = deduped from several commits
```

Curation rules:
- **Dedupe** units describing one change into one entry (list all hashes in `source`).
- **Strip jargon** — the reader is a legal/department head, not an engineer.
- Prefer **`behavior-change`** when a rename / permission-default / workflow shift
  is involved — customers fear these most.
- **Keep important changes, hide the internal ones — don't lose them.** Internal /
  refactor / infrastructure work and **feature-flagged / engineering-mode experiments
  not yet shipped to customers** (e.g. a Passkey spike behind an engineering toggle)
  stay in the data as `client_visible: false` with a `hidden_reason`
  (工程模式 / 內部重構 / 系統整合 …). They are **hidden by default** and revealed by the
  viewer's "顯示內部／工程項目" toggle — so every notable change is captured, but sales
  see only the customer-facing set. **Drop entirely only true trivia** with no
  reviewable value: typo fixes, version bumps, copyright-tool tweaks, pure build/CI
  config.
- **`audience` is product-specific — declared in config `audiences:`.** Only set
  `audience` to a value listed there; if the list is empty the product has no
  visibility tiers (e.g. everything is governed by a permission registry) so
  **never tag audience**. A product's *engineering-mode / RD-internal* tier is
  not-yet-shipped → keep it as `client_visible: false` + `hidden_reason: 工程模式`
  (hidden by default), don't emit it as an audience.
- **Foreign products (`foreign_products:` in config).** When repos are shared, this
  repo's history contains other products' work. A change that belongs to a listed
  foreign product is **not** this product's release note — **drop it by default**
  (report what you dropped as foreign). Keep it only if it lands in shared
  functionality this product's users also see; if unsure, `customer_scope: review`.
- Always emit a file per version, even if `entries: []`.

**`module` — reuse the controlled vocabulary (kills drift).** The config's
`modules:` list is the canonical set. Every entry's `module` MUST be one of them —
map the change to the closest existing module, do **not** invent a finer synonym
(no `審核作業`/`分案流程` when `合約簽核` exists; no `郵件通知` when `通知` exists).
Only when a change belongs to a genuinely new business area with no fit: propose a
new module, **list it in your report for human review**, and on approval append it
to `config modules:` (the vocabulary only grows, never silently renamed).
`python3 scripts/modules.py --config … --data …` reports any module not in the vocab.

**`customer_scope` — detect signals; when unsure, ask, don't guess `all`.** A wrong
`all` can show customer A a customer-B feature (a red line). Look for binding
signals: a `known_customers` name in the branch/commit/body, a `Customization/<customer>/`
path, `CustomAction` / vendor-specific config keys, customer-suffixed files. If a
clear signal → scope to that customer. **No signal at all → `all`.** A signal but
ambiguous scope → set `customer_scope: review` and flag it for the human — never
silently default to `all`.

## Stage ②·5 — back-fill PBI (optional, automatic)

`python3 scripts/backfill_pbi.py --config release-notes/.config.yaml --data release-notes/data`

Resolves each entry's `source` commits and attaches any numeric PBI id found in
the messages, so cards show a `#PBI` badge sales cross-reference. Idempotent;
entries whose commits carried no PBI simply get none.

## Stage ③ — render

`python3 scripts/render.py --config release-notes/.config.yaml --data release-notes/data --out release-notes/site/index.html`

One self-contained HTML: version-range picker, customer/module/type filters,
search, behavior-change highlighting, admin/PBI badges, and **export current
view** (client-side — generates a standalone HTML to hand a client; data never
leaves). Content-only by default; add `--standalone` for a full HTML document to
host or open directly.

## Stage ③b — render Markdown (for email)

`python3 scripts/render_md.py --config release-notes/.config.yaml --data release-notes/data`

Same SSOT, email-friendly Markdown for a mail thread. Prints to stdout (or `--out
file.md`). Filter the slice a customer should get:
`--from` / `--to` (version range), `--customer <name>`, `--types behavior-change,feature`,
`--include-internal`. Groups by version then change type, with ⚠ / 🔒 / #PBI /
限客戶 markers — same classification as the HTML.

## Config schema (`release-notes/.config.yaml`)

```yaml
product: Contoso 合約雲
repo_path: .                          # the product repo itself
tag_pattern: '^v3\.\d{4}\.\d+$'       # base version tags only
has_customers: true                   # per-customer builds?
customer_suffix_pattern: '_(?P<customer>[a-z0-9]+)$'
known_customers: [northwind, fabrikam, tailspin]
audiences: [系統管理員]                # visibility tiers this product has; [] = none (don't tag audience)
foreign_products: []                  # other products sharing this repo; their work is dropped from these notes
functional_unit:
  merge_branch_include: ['^feat(ure)?/', '^fix/', '^chore/rename']
  merge_branch_exclude: ['dockerfile', 'test', 'mock', 'docs?/']
  pbi_pattern: '#(pbi)?\d+'
range: {from_tag: v3.2604.1, to_tag: v3.2607.1}   # omit to cover all tags
modules:                              # controlled module vocabulary (grows via review)
  - 合約簽核
  - 通知
  - 報表
  - 系統管理
```

A complete worked example (fictional data) lives in the source repo
(`ecs-services1/release-notes-forge-skill`) under `examples/demo/` — config +
per-version `data/*.yaml` + rendered `preview.html` / `preview.md` — showing the
whole pipeline's shape. (`npx skills add` installs only the skill directory, so
the example stays in the repo, not in your project.)

## Publish (phase 2, optional)

The `data/*.yaml` schema is the stable seam. Today stage ③ renders static HTML;
later a central internal web service can consume the identical YAML (git = SSOT,
service DB = projection rebuilt from an idempotent, authenticated POST on tag).
The skill's output never changes. Do not build the service before the static
flow proves sales will use it.

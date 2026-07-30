#!/usr/bin/env python3
"""release-notes-forge / markdown render stage.

Same SSOT (`data/<version>.yaml`), a different carrier: an email-friendly
Markdown digest sales can paste into a mail thread. Mirrors the HTML renderer's
classification — versions newest-first, grouped by change type, with ⚠ behaviour
-change, 🔒 admin-only, #PBI and per-customer markers.

Filters via CLI so sales can hand a customer exactly the slice that applies:
  --from / --to     version range (inclusive)
  --customer        keep only entries scoped to `all` or this customer
  --types           comma list, e.g. behavior-change,feature (default: all)
  --include-internal also list client_visible:false entries (marked 幕後強化)
Writes --out, or stdout if omitted.
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
import yaml

TYPE_ORDER = ["behavior-change", "feature", "improvement", "fix"]
TYPE_LABEL = {
    "behavior-change": "⚠️ 行為變更",
    "feature": "新功能",
    "improvement": "改善",
    "fix": "修正",
}


def load_versions(data_dir: Path) -> list[dict]:
    versions = []
    for f in sorted(data_dir.glob("*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        doc.setdefault("entries", [])
        versions.append(doc)
    versions.sort(key=lambda d: (str(d.get("released", "")), str(d.get("version", ""))),
                  reverse=True)
    return versions


def in_range(order: list[str], version: str, frm: str | None, to: str | None) -> bool:
    if version not in order:
        return True
    hi = order.index(to) if to in order else 0
    lo = order.index(frm) if frm in order else len(order) - 1
    if hi > lo:
        hi, lo = lo, hi
    i = order.index(version)
    return hi <= i <= lo


def entry_line(e: dict, has_customers: bool) -> str:
    marks = []
    if e.get("audience"):
        marks.append("🔒 " + str(e["audience"]))
    for n in e.get("pbi", []):
        marks.append(f"#{n}")
    scope = e.get("customer_scope")
    if has_customers and isinstance(scope, list):
        marks.append("限 " + "、".join(str(s) for s in scope))
    if e.get("client_visible") is False:
        marks.append(e.get("hidden_reason") or "幕後強化")
    module = f"（{e['module']}）" if e.get("module") else ""
    tail = ("　" + "　".join(marks)) if marks else ""
    return f"- **{e.get('title','')}**{module}{tail}\n  {e.get('summary','')}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out")
    ap.add_argument("--from", dest="frm")
    ap.add_argument("--to")
    ap.add_argument("--customer")
    ap.add_argument("--types", help="comma list; default all")
    ap.add_argument("--include-internal", action="store_true")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    product = cfg.get("product", "Product")
    has_customers = bool(cfg.get("has_customers", False))
    versions = load_versions(Path(args.data))
    order = [v["version"] for v in versions]
    want_types = set(args.types.split(",")) if args.types else set(TYPE_ORDER)

    def keep(e: dict) -> bool:
        if not args.include_internal and e.get("client_visible") is False:
            return False
        if e.get("type") not in want_types:
            return False
        if has_customers and args.customer:
            sc = e.get("customer_scope")
            if isinstance(sc, list) and args.customer not in sc:
                return False
        return True

    sel = []
    for v in versions:
        if not in_range(order, v["version"], args.frm, args.to):
            continue
        kept = [e for e in v.get("entries", []) if keep(e)]
        if kept:
            sel.append((v, kept))

    hi = args.to or (order[0] if order else "")
    lo = args.frm or (order[-1] if order else "")
    n_change = sum(len(k) for _, k in sel)
    n_behavior = sum(1 for _, k in sel for e in k if e.get("type") == "behavior-change")

    from datetime import date
    out = [f"# {product} 版本變動說明"]
    # 舊 → 新（順著版號變大的方向讀，與 HTML 的區間選擇器一致）
    span = f"{lo} → {hi}" if hi != lo else hi
    out.append(f"版本區間 {span}｜產生日期 {date.today().isoformat()}"
               f"｜共 {len(sel)} 個版本、{n_change} 項變動"
               + (f"（含 {n_behavior} 項行為變更）" if n_behavior else ""))
    if args.customer:
        out.append(f"適用客戶：{args.customer}")
    if n_behavior:
        out.append("\n> ⚠️ 標示「行為變更」的項目會改變既有操作或名稱，請特別留意。")

    for v, kept in sel:
        out.append(f"\n## {v['version']}（{v.get('released','')}）")
        by_type: dict[str, list[dict]] = {}
        for e in kept:
            by_type.setdefault(e.get("type"), []).append(e)
        for t in TYPE_ORDER:
            if t not in by_type:
                continue
            out.append(f"\n**{TYPE_LABEL[t]}**")
            out += [entry_line(e, has_customers) for e in by_type[t]]

    text = "\n".join(out) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}: {len(sel)} versions, {n_change} entries", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""release-notes-forge / render stage.

Turn the curated data/<version>.yaml (SSOT) into ONE self-contained interactive
HTML page for the sales team: pick a version range, filter by customer / module
/ change-type, search, and export the current view as a standalone HTML file to
hand a client (做法 B — all client-side, no backend, data never leaves).

Output is content-only (a <style> block + markup + <script>), so it works both
opened directly in a browser and wrapped by the Artifact publisher.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path

import yaml


def load_versions(data_dir: Path) -> list[dict]:
    versions = []
    for f in sorted(data_dir.glob("*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        doc.setdefault("entries", [])
        versions.append(doc)
    # newest first by released date then version string
    versions.sort(key=lambda d: (str(d.get("released", "")), str(d.get("version", ""))),
                  reverse=True)
    return versions


TEMPLATE = r"""<style>
:root{
  --bg:#f5f6f8; --surface:#ffffff; --surface-2:#eef1f5; --line:#dbe0e8;
  --ink:#1c2430; --ink-soft:#54606f; --ink-faint:#8792a1;
  --accent:#155e63; --accent-soft:#e2eff0;
  --feature:#2f5fd0; --feature-bg:#e7edfb;
  --improve:#0f7d8c; --improve-bg:#dcf0f2;
  --fix:#3f7d3a; --fix-bg:#e4f1e2;
  --behavior:#a6621a; --behavior-bg:#f8ecd9; --behavior-edge:#d9932e;
  --internal-ink:#5b5470; --internal-edge:#9a90b8; --internal-line:#c9c2da;
  --internal-bg:#f7f6fa; --internal-chip:#ebe7f3; --internal-stripe:rgba(122,110,158,.07);
  --shadow:0 1px 2px rgba(20,30,45,.06),0 4px 16px rgba(20,30,45,.05);
  --radius:10px;
  --sans:"PingFang TC","Microsoft JhengHei","Noto Sans TC","Segoe UI",system-ui,-apple-system,sans-serif;
  --num:"SF Mono",ui-monospace,"Cascadia Code","Roboto Mono",Menlo,monospace;
}
@media (prefers-color-scheme:dark){
  :root{
    --bg:#12161c; --surface:#1a2028; --surface-2:#222a34; --line:#2f3946;
    --ink:#e7ecf2; --ink-soft:#a6b1bf; --ink-faint:#6f7c8c;
    --accent:#5fc6c9; --accent-soft:#183436;
    --feature:#8fb0f2; --feature-bg:#1d2a45;
    --improve:#5fc6c9; --improve-bg:#123236;
    --fix:#89c184; --fix-bg:#1a2f1c;
    --behavior:#e6b667; --behavior-bg:#332715; --behavior-edge:#d9932e;
    --internal-ink:#b9b0d4; --internal-edge:#6d6390; --internal-line:#463f5c;
    --internal-bg:#1b1a24; --internal-chip:#272334; --internal-stripe:rgba(150,138,190,.09);
    --shadow:0 1px 2px rgba(0,0,0,.3),0 6px 20px rgba(0,0,0,.35);
  }
}
:root[data-theme="light"]{
  --bg:#f5f6f8; --surface:#ffffff; --surface-2:#eef1f5; --line:#dbe0e8;
  --ink:#1c2430; --ink-soft:#54606f; --ink-faint:#8792a1;
  --accent:#155e63; --accent-soft:#e2eff0;
  --feature:#2f5fd0; --feature-bg:#e7edfb; --improve:#0f7d8c; --improve-bg:#dcf0f2;
  --fix:#3f7d3a; --fix-bg:#e4f1e2;
  --behavior:#a6621a; --behavior-bg:#f8ecd9; --behavior-edge:#d9932e;
  --internal-ink:#5b5470; --internal-edge:#9a90b8; --internal-line:#c9c2da;
  --internal-bg:#f7f6fa; --internal-chip:#ebe7f3; --internal-stripe:rgba(122,110,158,.07);
  --shadow:0 1px 2px rgba(20,30,45,.06),0 4px 16px rgba(20,30,45,.05);
}
:root[data-theme="dark"]{
  --bg:#12161c; --surface:#1a2028; --surface-2:#222a34; --line:#2f3946;
  --ink:#e7ecf2; --ink-soft:#a6b1bf; --ink-faint:#6f7c8c;
  --accent:#5fc6c9; --accent-soft:#183436;
  --feature:#8fb0f2; --feature-bg:#1d2a45; --improve:#5fc6c9; --improve-bg:#123236;
  --fix:#89c184; --fix-bg:#1a2f1c;
  --behavior:#e6b667; --behavior-bg:#332715; --behavior-edge:#d9932e;
  --internal-ink:#b9b0d4; --internal-edge:#6d6390; --internal-line:#463f5c;
  --internal-bg:#1b1a24; --internal-chip:#272334; --internal-stripe:rgba(150,138,190,.09);
  --shadow:0 1px 2px rgba(0,0,0,.3),0 6px 20px rgba(0,0,0,.35);
}
*{box-sizing:border-box}
.rnf{font-family:var(--sans);color:var(--ink);background:var(--bg);
  line-height:1.6;-webkit-font-smoothing:antialiased;min-height:100vh}
.rnf-num{font-family:var(--num);font-variant-numeric:tabular-nums}
.rnf-shell{display:grid;grid-template-columns:288px 1fr;gap:0;max-width:1240px;margin:0 auto}
@media(max-width:820px){.rnf-shell{grid-template-columns:1fr}}

/* ---- control rail ---- */
.rnf-rail{position:sticky;top:0;align-self:start;height:100vh;overflow-y:auto;
  padding:28px 22px;border-right:1px solid var(--line);background:var(--surface)}
@media(max-width:820px){.rnf-rail{position:static;height:auto;border-right:none;
  border-bottom:1px solid var(--line)}}
.rnf-brand{font-size:12px;letter-spacing:.14em;text-transform:uppercase;
  color:var(--accent);font-weight:600;margin:0 0 2px}
.rnf-product{font-size:22px;font-weight:700;margin:0 0 22px;letter-spacing:-.01em}
.rnf-ctl{margin-bottom:20px}
.rnf-ctl > label{display:block;font-size:11px;letter-spacing:.08em;
  text-transform:uppercase;color:var(--ink-faint);font-weight:600;margin-bottom:7px}
.rnf-range{display:flex;align-items:center;gap:8px}
.rnf select,.rnf input[type=search]{width:100%;font-family:var(--sans);font-size:13px;
  color:var(--ink);background:var(--surface-2);border:1px solid var(--line);
  border-radius:8px;padding:8px 10px}
.rnf-range span{color:var(--ink-faint);font-size:12px}
.rnf-chips{display:flex;flex-wrap:wrap;gap:6px}
.rnf-chip{font-size:12px;padding:5px 10px;border-radius:999px;border:1px solid var(--line);
  background:var(--surface-2);color:var(--ink-soft);cursor:pointer;user-select:none;
  transition:background .12s,color .12s,border-color .12s}
.rnf-chip[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:#fff}
:root[data-theme=dark] .rnf-chip[aria-pressed=true],
@media(prefers-color-scheme:dark){.rnf-chip[aria-pressed=true]{color:#0c1418}}
.rnf-export{width:100%;margin-top:6px;font-family:var(--sans);font-size:13px;font-weight:600;
  color:#fff;background:var(--accent);border:none;border-radius:8px;padding:11px;
  cursor:pointer;transition:filter .12s}
.rnf-export:hover{filter:brightness(1.08)}
.rnf-hint{font-size:11px;color:var(--ink-faint);margin-top:8px;line-height:1.5}

/* ---- main ---- */
.rnf-main{padding:32px 40px 80px}
@media(max-width:820px){.rnf-main{padding:24px 20px 60px}}
.rnf-head{margin-bottom:6px;font-size:26px;font-weight:700;letter-spacing:-.02em;text-wrap:balance}
.rnf-sub{color:var(--ink-soft);font-size:14px;margin:0 0 26px}
.rnf-stats{display:flex;flex-wrap:wrap;gap:14px;margin:0 0 30px}
.rnf-stat{flex:1;min-width:120px;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--radius);padding:14px 16px;box-shadow:var(--shadow)}
.rnf-stat b{display:block;font-family:var(--num);font-variant-numeric:tabular-nums;
  font-size:26px;font-weight:700;line-height:1.1}
.rnf-stat span{font-size:12px;color:var(--ink-faint)}
.rnf-stat.warn b{color:var(--behavior)}

.rnf-ver{margin-bottom:34px}
.rnf-verhd{display:flex;align-items:baseline;gap:12px;padding-bottom:9px;
  border-bottom:1px solid var(--line);margin-bottom:16px;position:sticky;top:0;
  background:linear-gradient(var(--bg),var(--bg) 70%,transparent);z-index:1}
@media(max-width:820px){.rnf-verhd{position:static}}
.rnf-vertag{font-family:var(--num);font-size:17px;font-weight:700;color:var(--ink)}
.rnf-verdate{font-family:var(--num);font-size:12px;color:var(--ink-faint)}
.rnf-vercount{margin-left:auto;font-size:12px;color:var(--ink-faint)}

.rnf-cards{display:grid;gap:12px}
.rnf-card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);
  padding:15px 17px;box-shadow:var(--shadow);position:relative}
.rnf-card.behavior{border-left:3px solid var(--behavior-edge)}

/* 內部／工程項目：開啟切換後與客戶項同列，必須一眼分辨得出來。
   用「斜紋底 + 左緣灰紫 + 標籤」這組中性訊號，刻意不用橘色——橘色是
   behavior-change 專用的客戶警示，不能被稀釋。內部項同時也可能是
   behavior-change，故左緣色以 .internal 後置覆蓋，兩者不會互搶。 */
.rnf-card.internal{
  border-style:dashed;border-color:var(--internal-line);
  border-left:3px solid var(--internal-edge);
  background:
    repeating-linear-gradient(135deg,
      var(--internal-stripe) 0 6px, transparent 6px 14px),
    var(--internal-bg);
  box-shadow:none}
.rnf-card.internal .rnf-title{color:var(--ink-soft)}
.rnf-card.internal .rnf-hidden-flag{font-style:normal;font-weight:600;
  color:var(--internal-ink);background:var(--internal-chip);
  border:1px solid var(--internal-edge);padding:2px 8px;border-radius:6px}
/* 卡片右上角的常駐標記，捲動時不必讀標籤也知道這區塊是內部項 */
.rnf-card.internal::after{content:"內部";position:absolute;top:0;right:0;
  font-size:10px;font-weight:700;letter-spacing:.06em;color:var(--internal-ink);
  background:var(--internal-chip);border-left:1px solid var(--internal-edge);
  border-bottom:1px solid var(--internal-edge);
  padding:3px 8px;border-radius:0 var(--radius) 0 8px}
@media(max-width:520px){.rnf-card.internal::after{display:none}}
.rnf-cardtop{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:7px}
.rnf-type{font-size:11px;font-weight:700;padding:3px 9px;border-radius:6px;letter-spacing:.02em}
.rnf-type.feature{color:var(--feature);background:var(--feature-bg)}
.rnf-type.improvement{color:var(--improve);background:var(--improve-bg)}
.rnf-type.fix{color:var(--fix);background:var(--fix-bg)}
.rnf-type.behavior-change{color:var(--behavior);background:var(--behavior-bg)}
.rnf-mod{font-size:11px;color:var(--ink-soft);background:var(--surface-2);
  border:1px solid var(--line);padding:2px 8px;border-radius:6px}
.rnf-scope{font-size:11px;color:var(--accent);border:1px dashed var(--accent);
  padding:2px 7px;border-radius:6px}
.rnf-admin{font-size:11px;font-weight:600;color:var(--behavior);background:var(--behavior-bg);
  border:1px solid var(--behavior-edge);padding:2px 8px;border-radius:6px}
.rnf-pbi{font-family:var(--num);font-variant-numeric:tabular-nums;font-size:11px;
  color:var(--accent);background:var(--accent-soft);padding:2px 7px;border-radius:6px}
.rnf-hidden-flag{font-size:11px;color:var(--ink-faint);font-style:italic}
.rnf-title{font-size:15px;font-weight:650;margin:0 0 4px;line-height:1.4;text-wrap:balance}
.rnf-summary{font-size:13.5px;color:var(--ink-soft);margin:0}
.rnf-src{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap}
.rnf-src code{font-family:var(--num);font-size:10.5px;color:var(--ink-faint);
  background:var(--surface-2);padding:1px 6px;border-radius:4px}
.rnf-empty{color:var(--ink-faint);font-size:14px;padding:40px;text-align:center;
  border:1px dashed var(--line);border-radius:var(--radius)}
.rnf a:focus-visible,.rnf button:focus-visible,.rnf select:focus-visible,
.rnf input:focus-visible,.rnf-chip:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
</style>

<div class="rnf" id="rnfRoot">
 <div class="rnf-shell">
  <aside class="rnf-rail">
    <p class="rnf-brand">Release Notes</p>
    <h1 class="rnf-product" id="rnfProduct"></h1>

    <div class="rnf-ctl">
      <label>版本區間</label>
      <div class="rnf-range">
        <!-- 舊版在左、新版在右：箭頭方向要順著「版號變大」的直覺，
             否則使用者會以為區間選反了。state.from=較舊、state.to=較新。 -->
        <select id="rnfFrom" aria-label="起始版本（較舊）"></select>
        <span aria-hidden="true">→</span>
        <select id="rnfTo" aria-label="結束版本（較新）"></select>
      </div>
    </div>

    <div class="rnf-ctl" id="rnfCustomerCtl" hidden>
      <label>客戶範圍</label>
      <select id="rnfCustomer" aria-label="客戶範圍"></select>
    </div>

    <div class="rnf-ctl">
      <label>變更類型</label>
      <div class="rnf-chips" id="rnfTypes"></div>
    </div>

    <div class="rnf-ctl">
      <label>模組</label>
      <select id="rnfModule" aria-label="模組"></select>
    </div>

    <div class="rnf-ctl">
      <label>搜尋</label>
      <input type="search" id="rnfSearch" placeholder="關鍵字…" aria-label="搜尋">
    </div>

    <div class="rnf-ctl">
      <label>檢視範圍</label>
      <button class="rnf-chip" id="rnfInternal" type="button" aria-pressed="false">
        顯示內部／工程項目</button>
      <p class="rnf-hint" id="rnfInternalHint"></p>
    </div>

    <div class="rnf-ctl">
      <button class="rnf-export" id="rnfExport" type="button">匯出目前檢視</button>
      <p class="rnf-hint">依目前篩選產生一份獨立 HTML，可直接寄給客戶（不含內部項）。</p>
    </div>
  </aside>

  <main class="rnf-main">
    <h2 class="rnf-head" id="rnfHead"></h2>
    <p class="rnf-sub" id="rnfSub"></p>
    <div class="rnf-stats" id="rnfStats"></div>
    <div id="rnfList"></div>
  </main>
 </div>
</div>

<script id="rnfData" type="application/json">__DATA_JSON__</script>
<script>
(function(){
  "use strict";
  var DATA = JSON.parse(document.getElementById("rnfData").textContent);
  var TYPES = [
    {k:"feature",label:"新功能"},{k:"improvement",label:"改善"},
    {k:"fix",label:"修正"},{k:"behavior-change",label:"⚠ 行為變更"}
  ];
  var TYPE_LABEL = {feature:"新功能",improvement:"改善",fix:"修正","behavior-change":"行為變更"};
  var $=function(id){return document.getElementById(id);};
  var state={from:null,to:null,customer:"all",module:"all",search:"",
             types:{feature:true,improvement:true,fix:true,"behavior-change":true},
             showInternal:false};
  var versions=DATA.versions; // newest first

  // ----- populate controls -----
  $("rnfProduct").textContent=DATA.product;
  var vopts=versions.map(function(v){return v.version;});
  var selTo=$("rnfTo"),selFrom=$("rnfFrom");
  vopts.forEach(function(v){
    selTo.appendChild(new Option(v,v)); selFrom.appendChild(new Option(v,v));
  });
  state.to=vopts[0]; state.from=vopts[vopts.length-1];
  selTo.value=state.to; selFrom.value=state.from;

  if(DATA.has_customers){
    $("rnfCustomerCtl").hidden=false;
    var sc=$("rnfCustomer"); sc.appendChild(new Option("全部客戶","all"));
    (DATA.known_customers||[]).forEach(function(c){sc.appendChild(new Option(c,c));});
  }

  var tc=$("rnfTypes");
  TYPES.forEach(function(t){
    var b=document.createElement("button");
    b.className="rnf-chip";b.type="button";b.textContent=t.label;
    b.setAttribute("aria-pressed","true");
    b.addEventListener("click",function(){
      state.types[t.k]=!state.types[t.k];
      b.setAttribute("aria-pressed",String(state.types[t.k]));render();
    });
    tc.appendChild(b);
  });

  var mods={}; versions.forEach(function(v){(v.entries||[]).forEach(function(e){
    if(e.module)mods[e.module]=1;});});
  var sm=$("rnfModule"); sm.appendChild(new Option("全部模組","all"));
  Object.keys(mods).sort().forEach(function(m){sm.appendChild(new Option(m,m));});

  // ----- filtering -----
  function inRange(v){
    var order=vopts; // newest->oldest
    var hi=order.indexOf(state.to), lo=order.indexOf(state.from);
    if(hi>lo){var t=hi;hi=lo;lo=t;}
    var i=order.indexOf(v.version);
    return i>=hi&&i<=lo;
  }
  function passesOtherFilters(e){  // everything except the internal/client_visible gate
    if(!state.types[e.type]) return false;
    if(state.module!=="all" && e.module!==state.module) return false;
    if(DATA.has_customers && state.customer!=="all"){
      var sc=e.customer_scope;
      if(sc && sc!=="all" && Array.isArray(sc) && sc.indexOf(state.customer)<0) return false;
    }
    if(state.search){
      var q=state.search.toLowerCase();
      var hay=((e.title||"")+" "+(e.summary||"")+" "+(e.module||"")+" "
              +(e.pbi||[]).join(" ")).toLowerCase();
      if(hay.indexOf(q)<0) return false;
    }
    return true;
  }
  function entryVisible(e){
    if(!state.showInternal && e.client_visible===false) return false;
    return passesOtherFilters(e);
  }
  function hiddenInRange(){  // internal entries currently hidden by the toggle
    var n=0;
    versions.filter(inRange).forEach(function(v){
      (v.entries||[]).forEach(function(e){
        if(e.client_visible===false && passesOtherFilters(e)) n++;});});
    return n;
  }
  function filtered(){
    return versions.filter(inRange).map(function(v){
      return {version:v.version,released:v.released,
              entries:(v.entries||[]).filter(entryVisible)};
    });
  }

  // ----- render -----
  function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){
    return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
  function card(e){
    var isInternal=e.client_visible===false;
    var cls="rnf-card"+(e.type==="behavior-change"?" behavior":"")+(isInternal?" internal":"");
    var scope=(DATA.has_customers && Array.isArray(e.customer_scope))
      ? '<span class="rnf-scope">限 '+e.customer_scope.map(esc).join(", ")+'</span>' : "";
    var internal=isInternal?'<span class="rnf-hidden-flag">'+esc(e.hidden_reason||"幕後強化")+'</span>':"";
    var admin=e.audience?'<span class="rnf-admin">🔒 '+esc(e.audience)+'</span>':"";
    var pbi=(e.pbi||[]).map(function(n){return '<span class="rnf-pbi">#'+esc(n)+'</span>';}).join("");
    var src=(e.source||[]).map(function(h){return "<code>"+esc(h)+"</code>";}).join("");
    return '<article class="'+cls+'">'
      +'<div class="rnf-cardtop">'
      +'<span class="rnf-type '+esc(e.type)+'">'+esc(TYPE_LABEL[e.type]||e.type)+'</span>'
      +(e.module?'<span class="rnf-mod">'+esc(e.module)+'</span>':"")+scope+admin+pbi+internal
      +'</div>'
      +'<h3 class="rnf-title">'+esc(e.title)+'</h3>'
      +'<p class="rnf-summary">'+esc(e.summary)+'</p>'
      +(src?'<div class="rnf-src">'+src+'</div>':"")
      +'</article>';
  }
  function render(){
    var fv=filtered();
    var nChange=0,nBehavior=0,nVers=0;
    fv.forEach(function(v){if(v.entries.length){nVers++;}
      v.entries.forEach(function(e){nChange++;if(e.type==="behavior-change")nBehavior++;});});

    $("rnfHead").textContent=state.from+" → "+state.to+" 版本變動";
    $("rnfSub").textContent="給客戶的重點變動總覽。橘色標記為需留意的行為/操作變更。";
    $("rnfStats").innerHTML=
       stat(nVers,"個版本")+stat(nChange,"項變動")+stat(nBehavior,"項行為變更",true);

    var list=$("rnfList"),html="";
    fv.forEach(function(v){
      if(!v.entries.length)return;
      html+='<section class="rnf-ver"><div class="rnf-verhd">'
        +'<span class="rnf-vertag">'+esc(v.version)+'</span>'
        +'<span class="rnf-verdate">'+esc(v.released)+'</span>'
        +'<span class="rnf-vercount">'+v.entries.length+' 項</span></div>'
        +'<div class="rnf-cards">'+v.entries.map(card).join("")+'</div></section>';
    });
    list.innerHTML=html||'<div class="rnf-empty">此篩選條件下沒有變動項目。</div>';

    var nHidden=hiddenInRange();
    $("rnfInternalHint").textContent = state.showInternal
      ? "已顯示 "+nHidden+" 項內部／工程項目（一般不對客戶呈現）"
      : (nHidden>0 ? "另有 "+nHidden+" 項內部／工程項目已隱藏，點上方展開"
                   : "此區間無內部／工程項目");
  }
  function stat(n,l,warn){return '<div class="rnf-stat'+(warn?" warn":"")+'"><b>'+n+'</b><span>'+l+'</span></div>';}

  // ----- events -----
  selTo.addEventListener("change",function(){state.to=this.value;render();});
  selFrom.addEventListener("change",function(){state.from=this.value;render();});
  $("rnfModule").addEventListener("change",function(){state.module=this.value;render();});
  var cust=$("rnfCustomer");
  if(cust)cust.addEventListener("change",function(){state.customer=this.value;render();});
  var searchT;
  $("rnfSearch").addEventListener("input",function(){var v=this.value;
    clearTimeout(searchT);searchT=setTimeout(function(){state.search=v;render();},120);});
  $("rnfInternal").addEventListener("click",function(){
    state.showInternal=!state.showInternal;
    this.setAttribute("aria-pressed",String(state.showInternal));render();});

  // ----- export (做法 B) -----
  $("rnfExport").addEventListener("click",function(){
    var fv=filtered().filter(function(v){return v.entries.length;});
    var title=DATA.product+" 版本變動說明 "+state.from+"→"+state.to;
    var css=document.querySelector("style").textContent;
    var body='<div class="rnf"><main class="rnf-main" style="max-width:820px;margin:0 auto">'
      +'<h2 class="rnf-head">'+esc(title)+'</h2>'
      +'<p class="rnf-sub">產生日期 '+new Date().toISOString().slice(0,10)
      +'　橘色標記為需留意的操作/行為變更。</p>';
    fv.forEach(function(v){
      body+='<section class="rnf-ver"><div class="rnf-verhd">'
        +'<span class="rnf-vertag">'+esc(v.version)+'</span>'
        +'<span class="rnf-verdate">'+esc(v.released)+'</span></div><div class="rnf-cards">'
        +v.entries.map(card).join("")+'</div></section>';
    });
    body+='</main></div>';
    var doc='<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
      +'<meta name="viewport" content="width=device-width,initial-scale=1">'
      +'<title>'+esc(title)+'</title><style>body{margin:0}'+css+'</style></head><body>'
      +body+'</body></html>';
    var blob=new Blob([doc],{type:"text/html;charset=utf-8"});
    var a=document.createElement("a");
    a.href=URL.createObjectURL(blob);
    a.download=(DATA.product.replace(/\s+/g,"")+"_"+state.from+"_"+state.to+".html");
    document.body.appendChild(a);a.click();document.body.removeChild(a);
    setTimeout(function(){URL.revokeObjectURL(a.href);},2000);
  });

  render();
})();
</script>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--data", required=True, help="data/ dir with <version>.yaml")
    ap.add_argument("--out", required=True, help="output .html path")
    ap.add_argument("--standalone", action="store_true",
                    help="emit a full HTML document (for hosting / opening directly); "
                         "default is content-only for an Artifact wrapper")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    versions = load_versions(Path(args.data))
    product = cfg.get("product", "Product")
    payload = {
        "product": product,
        "has_customers": bool(cfg.get("has_customers", False)),
        "known_customers": cfg.get("known_customers", []),
        "versions": versions,
    }
    data_json = json.dumps(payload, ensure_ascii=False, default=str)
    # guard against </script> breaking the inline data island
    data_json = data_json.replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA_JSON__", data_json)
    if args.standalone:
        title = f"{product} 版本變動說明"
        html = ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f"<title>{title}</title></head><body>{html}</body></html>")
    Path(args.out).write_text(html, encoding="utf-8")
    n = sum(len(v["entries"]) for v in versions)
    print(f"Rendered {args.out}: {len(versions)} versions, {n} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

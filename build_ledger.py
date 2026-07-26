#!/usr/bin/env python3
# 전국 시군구 커버리지 원장 생성 — 흩어진 산출물을 조인해 "조사한 곳/못한 곳" 단일 표로.
import json, sqlite3, re, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
db = sqlite3.connect(os.path.join(ROOT, "test.db"))

# 1) govs 전체 + tasks 집계
govs = {}  # code -> {name, sido, n_tasks, n_cf}
for code, name, sido in db.execute("SELECT code,name,sido FROM govs"):
    govs[code] = {"name": name, "sido": sido, "n_tasks": 0, "n_cf": 0}
for code, n, cf in db.execute(
    "SELECT gov_code, COUNT(*), SUM(CASE WHEN citizen_facing=1 THEN 1 ELSE 0 END) FROM tasks GROUP BY gov_code"):
    if code in govs:
        govs[code]["n_tasks"] = n
        govs[code]["n_cf"] = cf or 0

# 2) rescan_state: "{sido}|{gov}" -> "미회수(N)" / "회수(N)"
rescan = json.load(open(os.path.join(ROOT, "rescan_state.json")))
def rescan_lookup(sido, name):
    return rescan.get(f"{sido}|{name}")

# 3) jeongyeol report: 전결규칙 별표 추출 상태
jy = json.load(open(os.path.join(ROOT, "jeongyeol_national_report.json")))
jy_map = {f"{r['sido']}|{r['gov']}": r for r in jy}

# 4) registry: 조사 대상(규정 보유) 여부
reg = json.load(open(os.path.join(ROOT, "registry_national.json")))["registry"]
reg_govs = defaultdict(list)
for r in reg:
    reg_govs[f"{r['sido']}|{r['gov']}"].append(r["reg_type"])

# 전남광주통합특별시 매핑 — 원 시도(전라남도/광주광역시)로 조회
GJ_MERGED = "전남광주통합특별시"

def classify(g):
    """상태·사유 판정. return (status, badge, 사유)"""
    sido, name = g["sido"], g["name"]
    # 전남광주 통합본은 registry/rescan상 원 시도명으로 존재 → merged는 별도 처리
    key = f"{sido}|{name}"
    if g["n_tasks"] > 0:
        # 회수 경로 추정
        route = ""
        rs = rescan_lookup(sido, name)
        if rs and rs.startswith("회수"):
            route = "심층 재스캔 회수"
        elif key in jy_map and jy_map[key].get("status") == "추출":
            route = "전결규칙 별표"
        return ("보유", "🟢", route or "확보")
    # 미보유 — 왜?
    if sido == GJ_MERGED:
        return ("내부훈령", "⬛", "공개 자치법규에 읍면동 분장 부재 확정 → 정보공개청구 대상")
    if sido == "울산광역시":
        return ("내부훈령", "⬛", "행정기구규칙·전결규칙 별표 전수 확인 결과 동 사무 부재(2026-07-12 확정)")
    rs = rescan_lookup(sido, name)
    if rs and rs.startswith("미회수"):
        n = re.search(r"\((\d+)\)", rs)
        cand = int(n.group(1)) if n else 0
        if cand == 0:
            return ("미회수", "🟠", "심층 재스캔 완료 — 별표에 읍면동 후보 시트 0건")
        return ("미회수", "🟠", f"심층 재스캔 완료 — 후보 {cand}행 검토했으나 읍면동 사무 미검출")
    jr = jy_map.get(key)
    if jr and jr.get("status") == "미추출":
        return ("미추출", "🟡", f"전결규칙 별표 포맷 미대응({', '.join(f['fmt'] for f in jr.get('files',[])) or '포맷불명'})")
    if key in reg_govs:
        return ("대기", "⚪", f"규정 확보됨({', '.join(sorted(set(reg_govs[key])))}) — 추출 미착수")
    return ("대기", "⚪", "레지스트리 매칭 안 됨 — 조사 미착수")

# 시도 정렬 순서
SIDO_ORDER = ["서울특별시","부산광역시","대구광역시","인천광역시","대전광역시","울산광역시",
              "세종특별자치시","경기도","강원특별자치도","충청북도","충청남도","전북특별자치도",
              "전남광주통합특별시","경상북도","경상남도","제주특별자치도"]
def sido_key(s):
    return (SIDO_ORDER.index(s) if s in SIDO_ORDER else 99, s)

by_sido = defaultdict(list)
for code, g in govs.items():
    st, badge, reason = classify(g)
    g.update(status=st, badge=badge, reason=reason)
    by_sido[g["sido"]].append(g)

# 통계
from collections import Counter
tot = Counter(g["status"] for g in govs.values())
print("상태 분포:", dict(tot))
print("총 govs:", len(govs))

# 마크다운 출력
out = []
out.append("# 전국 커버리지 원장 (조사 상세)\n")
out.append("> `test.db` · `rescan_state.json` · `jeongyeol_national_report.json` · `registry_national.json`를 조인해 자동 생성. "
           "재생성: `python3 build_ledger.py`. **어디를 조사했고 왜 못 건졌는지**의 단일 기준표.\n")
out.append("\n## 상태 범례\n")
out.append("| 배지 | 상태 | 의미 |\n|---|---|---|\n"
           "| 🟢 | **보유** | 위임사무 추출 완료 — 정밀 판정 가능 |\n"
           "| 🟠 | **미회수** | 심층 재스캔까지 마쳤으나 별표에서 읍면동 사무 미검출 (정보공개 후보) |\n"
           "| 🟡 | **미추출** | 전결규칙 별표는 있으나 파일 포맷 미대응 — 재시도 여지 |\n"
           "| ⬛ | **내부훈령 확정** | 공개 자치법규에 읍면동 분장 부재 확정 → 정보공개청구만 가능 |\n"
           "| ⚪ | **조사 대기** | 규정은 확보됐으나 추출 미착수 — 다음 확장 후보 |\n")

# 요약 표
n = len(govs)
out.append("\n## 요약\n")
out.append("| 상태 | 시군구 수 | 비율 |\n|---|---|---|\n")
order = ["보유","미회수","미추출","내부훈령","대기"]
badges = {"보유":"🟢","미회수":"🟠","미추출":"🟡","내부훈령":"⬛","대기":"⚪"}
for st in order:
    c = tot.get(st,0)
    out.append(f"| {badges[st]} {st} | {c} | {c/n*100:.1f}% |\n")
out.append(f"| **합계** | **{n}** | 100% |\n")
tot_tasks = sum(g['n_tasks'] for g in govs.values())
tot_cf = sum(g['n_cf'] for g in govs.values())
out.append(f"\n**위임사무 총 {tot_tasks:,}건 · 판정대상(cf=1) {tot_cf:,}건 · 보유 {tot['보유']}곳**\n")

# 시도별 상세
out.append("\n## 시도별 상세\n")
for sido in sorted(by_sido, key=sido_key):
    rows = sorted(by_sido[sido], key=lambda g:(order.index(g['status']), g['name']))
    held = sum(1 for g in rows if g['status']=='보유')
    label = "전남·광주(통합)" if sido==GJ_MERGED else sido
    out.append(f"\n### {label} — 보유 {held}/{len(rows)}\n")
    out.append("| | 시군구 | 상태 | 위임사무 | 판정대상 | 비고 |\n|---|---|---|--:|--:|---|\n")
    for g in rows:
        nt = f"{g['n_tasks']:,}" if g['n_tasks'] else "—"
        cf = f"{g['n_cf']:,}" if g['n_cf'] else "—"
        out.append(f"| {g['badge']} | {g['name']} | {g['status']} | {nt} | {cf} | {g['reason']} |\n")

open(os.path.join(ROOT, "커버리지_원장.md"), "w").write("".join(out))
print("→ 커버리지_원장.md 생성 완료")

# ── 커버리지 맵 HTML (시도 카드 + 시군구 히트맵 드릴다운) ──────────────
CLS = {"보유":"c-held","미회수":"c-miss","미추출":"c-fmt","내부훈령":"c-hun","대기":"c-wait"}
DOT = {"보유":"d-held","미회수":"d-miss","미추출":"d-fmt","내부훈령":"d-hun","대기":"d-wait"}
STLABEL = {"보유":"보유","미회수":"미회수","미추출":"미추출","내부훈령":"내부훈령 확정","대기":"조사 대기"}
def _bar(counts, cls_map, denom):
    return "".join(f'<span class="{cls_map[st]}" style="width:{counts.get(st,0)/denom*100:.4f}%"></span>'
                   for st in order if counts.get(st,0))
held_all = tot["보유"]
STYLE = """
:root{--bg:#FAF9F6;--surface:#FFFFFF;--surface-2:#F3F1EC;--line:#E4E0D8;--ink:#1B1B1D;--ink-2:#5A5852;--ink-3:#8A877F;--accent:#1F7A70;--accent-soft:#1F7A701a;--s-held:#2E9E6B;--s-miss:#E08A2B;--s-fmt:#C99A06;--s-hun:#5C6672;--s-wait:#B7BCC4;--shadow:0 1px 2px rgba(30,28,24,.05),0 8px 24px -12px rgba(30,28,24,.14);--radius:14px}
@media (prefers-color-scheme:dark){:root{--bg:#141518;--surface:#1D1F23;--surface-2:#24262B;--line:#31343A;--ink:#ECEAE4;--ink-2:#A9A8A2;--ink-3:#73726D;--accent:#4FC7B8;--accent-soft:#4FC7B81f;--s-held:#43C489;--s-miss:#EDA24E;--s-fmt:#DDB52E;--s-hun:#7C8695;--s-wait:#565B63;--shadow:0 1px 2px rgba(0,0,0,.3),0 10px 30px -14px rgba(0,0,0,.5)}}
:root[data-theme="light"]{--bg:#FAF9F6;--surface:#FFFFFF;--surface-2:#F3F1EC;--line:#E4E0D8;--ink:#1B1B1D;--ink-2:#5A5852;--ink-3:#8A877F;--accent:#1F7A70;--accent-soft:#1F7A701a;--s-held:#2E9E6B;--s-miss:#E08A2B;--s-fmt:#C99A06;--s-hun:#5C6672;--s-wait:#B7BCC4}
:root[data-theme="dark"]{--bg:#141518;--surface:#1D1F23;--surface-2:#24262B;--line:#31343A;--ink:#ECEAE4;--ink-2:#A9A8A2;--ink-3:#73726D;--accent:#4FC7B8;--accent-soft:#4FC7B81f;--s-held:#43C489;--s-miss:#EDA24E;--s-fmt:#DDB52E;--s-hun:#7C8695;--s-wait:#565B63}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased;line-height:1.5}
.wrap{max-width:1140px;margin:0 auto;padding:clamp(20px,5vw,56px) clamp(16px,4vw,32px) 80px}.tnum{font-variant-numeric:tabular-nums}
.eyebrow{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700;margin:0 0 10px}
h1{font-size:clamp(26px,4.4vw,40px);line-height:1.12;margin:0 0 12px;font-weight:800;letter-spacing:-.02em;text-wrap:balance}
.sub{color:var(--ink-2);font-size:15px;max-width:60ch;margin:0}.meta{margin-top:14px;font-size:13px;color:var(--ink-3)}.meta code{background:var(--surface-2);padding:2px 6px;border-radius:6px;font-size:12px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:28px 0 20px}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:16px 18px;box-shadow:var(--shadow)}.tile.hero{grid-column:span 2}
.tile .k{font-size:12px;color:var(--ink-2);font-weight:600;display:flex;align-items:center;gap:7px}.tile .v{font-size:clamp(24px,3.4vw,32px);font-weight:800;letter-spacing:-.02em;margin-top:6px}.tile .v small{font-size:15px;font-weight:600;color:var(--ink-3)}
.dot{width:9px;height:9px;border-radius:3px;flex:none}.d-held{background:var(--s-held)}.d-miss{background:var(--s-miss)}.d-fmt{background:var(--s-fmt)}.d-hun{background:var(--s-hun)}.d-wait{background:var(--s-wait)}
.natbar{height:16px;border-radius:8px;overflow:hidden;display:flex;margin:6px 0 4px;border:1px solid var(--line)}.natbar span{height:100%}.natcap{font-size:12px;color:var(--ink-3);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}
.legend{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0 26px}.leg{display:inline-flex;align-items:center;gap:7px;font-size:13px;font-weight:600;color:var(--ink-2);background:var(--surface);border:1px solid var(--line);padding:6px 12px;border-radius:999px;cursor:pointer;transition:.15s;user-select:none}
.leg:hover{border-color:var(--accent)}.leg[aria-pressed="true"]{background:var(--accent-soft);border-color:var(--accent);color:var(--ink)}.leg .cnt{color:var(--ink-3);font-weight:700}.legreset{font-size:12px;color:var(--accent);background:none;border:none;cursor:pointer;font-weight:700;padding:6px 4px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:16px 16px 18px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:12px}
.card h2{font-size:16px;font-weight:800;margin:0;letter-spacing:-.01em;display:flex;justify-content:space-between;align-items:baseline;gap:8px}.card h2 .frac{font-size:13px;font-weight:700;color:var(--ink-2)}.card h2 .frac b{color:var(--s-held)}
.mini{height:6px;border-radius:4px;overflow:hidden;display:flex;background:var(--surface-2)}.mini span{height:100%}.cells{display:flex;flex-wrap:wrap;gap:5px}
.cell{font-size:11.5px;font-weight:600;padding:4px 8px;border-radius:7px;cursor:pointer;border:1px solid transparent;color:#fff;transition:transform .1s,box-shadow .1s;white-space:nowrap;line-height:1.3}
.cell:hover,.cell:focus-visible{transform:translateY(-1px);box-shadow:0 3px 8px -2px rgba(0,0,0,.35);outline:none}.cell.dim{opacity:.16;pointer-events:none}
.c-held{background:var(--s-held)}.c-miss{background:var(--s-miss)}.c-fmt{background:var(--s-fmt)}.c-hun{background:var(--s-hun)}.c-wait{background:var(--s-wait);color:#33373d}
.cell.sel{outline:2px solid var(--ink);outline-offset:1px}
.detail{position:sticky;bottom:0;margin-top:24px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);padding:16px 18px;min-height:64px}
.detail.empty{color:var(--ink-3);font-size:13.5px;display:flex;align-items:center}.detail .dh{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.detail .dh b{font-size:17px;font-weight:800}.detail .dh .sido{color:var(--ink-3);font-size:13px;font-weight:600}
.badge{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;color:#fff}.detail .stats{display:flex;gap:24px;margin:10px 0 8px;flex-wrap:wrap}.detail .stats div{font-size:13px;color:var(--ink-2)}.detail .stats b{display:block;font-size:20px;color:var(--ink);font-weight:800}
.detail .why{font-size:13.5px;color:var(--ink-2);border-top:1px solid var(--line);padding-top:10px;margin-top:2px}.detail .why b{color:var(--ink)}
@media (max-width:520px){.tile.hero{grid-column:span 1}}
"""
tiles = (f'<div class="tile hero"><div class="k">전국 정밀 판정 커버리지</div>'
         f'<div class="v tnum">{held_all}<small> / {n} 시군구 · {held_all/n*100:.1f}%</small></div>'
         f'<div class="natbar">{_bar(tot,CLS,n)}</div>'
         f'<div class="natcap"><span>위임사무 {tot_tasks:,}건</span><span>판정대상(cf) {tot_cf:,}건</span></div></div>')
for st in order:
    tiles += f'<div class="tile"><div class="k"><span class="dot {DOT[st]}"></span>{STLABEL[st]}</div><div class="v tnum">{tot.get(st,0)}<small> 곳</small></div></div>'
legend = "".join(f'<button class="leg" data-st="{st}" aria-pressed="false"><span class="dot {DOT[st]}"></span>{STLABEL[st]} <span class="cnt tnum">{tot.get(st,0)}</span></button>' for st in order)
legend += '<button class="legreset" id="reset" hidden>필터 해제 ✕</button>'
cards = ""
for sido in sorted(by_sido, key=sido_key):
    rows = by_sido[sido]
    counts = {s:sum(1 for g in rows if g["status"]==s) for s in order}
    label = "전남·광주 (통합)" if sido==GJ_MERGED else sido
    rows_sorted = sorted(rows, key=lambda g:(order.index(g["status"]), g["name"]))
    cells = "".join(
        f'<button class="cell {CLS[g["status"]]}" data-st="{g["status"]}" data-name="{g["name"]}" '
        f'data-sido="{label}" data-n="{g["n_tasks"]}" data-cf="{g["n_cf"]}" '
        f'data-reason="{g["reason"].replace(chr(34),"&quot;")}">{g["name"]}</button>' for g in rows_sorted)
    cards += (f'<div class="card"><h2>{label}<span class="frac tnum"><b>{counts["보유"]}</b>/{len(rows)}</span></h2>'
              f'<div class="mini">{_bar(counts,CLS,len(rows))}</div><div class="cells">{cells}</div></div>')
SCRIPT = """
<script>
const D=document.getElementById('detail');
const BADGE={"보유":"var(--s-held)","미회수":"var(--s-miss)","미추출":"var(--s-fmt)","내부훈령":"var(--s-hun)","대기":"var(--s-wait)"};
const LAB={"보유":"보유","미회수":"미회수","미추출":"미추출","내부훈령":"내부훈령 확정","대기":"조사 대기"};
let sel=null;
function show(el){const d=el.dataset;if(sel)sel.classList.remove('sel');sel=el;el.classList.add('sel');
 const nt=d.n!=='0'?Number(d.n).toLocaleString():'—',cf=d.cf!=='0'?Number(d.cf).toLocaleString():'—';D.className='detail';
 D.innerHTML=`<div class="dh"><b>${d.name}</b><span class="sido">${d.sido}</span><span class="badge" style="background:${BADGE[d.st]}">${LAB[d.st]}</span></div>`+
 `<div class="stats"><div>위임사무<b class="tnum">${nt}</b></div><div>판정대상(cf)<b class="tnum">${cf}</b></div></div>`+
 `<div class="why"><b>사유</b> · ${d.reason}</div>`;}
document.querySelectorAll('.cell').forEach(c=>c.addEventListener('click',()=>show(c)));
const reset=document.getElementById('reset');let active=new Set();
function apply(){document.querySelectorAll('.cell').forEach(c=>c.classList.toggle('dim',active.size>0&&!active.has(c.dataset.st)));reset.hidden=active.size===0;}
document.querySelectorAll('.leg').forEach(b=>b.addEventListener('click',()=>{const st=b.dataset.st;if(active.has(st)){active.delete(st);b.setAttribute('aria-pressed','false');}else{active.add(st);b.setAttribute('aria-pressed','true');}apply();}));
reset.addEventListener('click',()=>{active.clear();document.querySelectorAll('.leg').forEach(b=>b.setAttribute('aria-pressed','false'));apply();});
</script>"""
BODY = (f'<div class="wrap"><header class="top"><p class="eyebrow">민원어디 · 데이터 커버리지</p>'
        f'<h1>전국 읍·면·동 위임사무 조사 지도</h1>'
        f'<p class="sub">228개 시군구를 어디까지 조사했고, 못 건진 곳은 왜인지 — 상태별로 색을 입힌 전수 지도. 셀을 누르면 근거와 건수가 열립니다.</p>'
        f'<p class="meta">기준일 2026-07-12 · <code>test.db</code>·<code>rescan_state.json</code>·<code>jeongyeol_national_report.json</code>·<code>registry_national.json</code> 조인 자동 생성</p></header>'
        f'<section class="tiles">{tiles}</section><div class="legend">{legend}</div><section class="grid">{cards}</section>'
        f'<div class="detail empty" id="detail">시군구 셀을 클릭하면 상태·위임사무 건수·판정 사유가 여기에 표시됩니다.</div></div>{SCRIPT}')
standalone = ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width,initial-scale=1">'
              '<title>민원어디 — 전국 커버리지 지도</title><style>' + STYLE + '</style></head><body>' + BODY + '</body></html>')
open(os.path.join(ROOT, "index.html"), "w").write(standalone)   # GitHub Pages 랜딩
print("→ index.html (커버리지 지도) 생성 완료")

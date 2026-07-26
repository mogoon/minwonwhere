#!/usr/bin/env python3
"""미확보 지자체 전량 재시도 — 두 경로:
A) 레지스트리 사각(행정기구설치규칙 미수집) 재검색: "{gov} 행정기구" / "{gov} 직제" 변형 쿼리
   → 본문 fetch → extract_national.process 재사용
B) 캐시된 별표 파일(raw_annex_national/) 심층 재스캔: 시트명이 아니라 셀 내용으로
   읍면동 섹션 탐지 + 열(column) 모드 파싱 추가

usage: .venv/bin/python rescan_national.py --oc YOUR_OC
출력: extracted_national/ 추가분 + rescan_report.json
"""
import argparse, json, pathlib, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, ".")
import annex_national as ax
import extract_national as xn
from extract_jo import tag_cf, split_condition

RAWN = pathlib.Path("raw_national")
RAWA = pathlib.Path("raw_annex_national")
OUT = pathlib.Path("extracted_national")

EMD_CELL = re.compile(r"읍\s*[ㆍ·]?\s*면|읍면동?|동\s*장|행정복지센터|주민센터|동\s*주민")

def api(oc, path, **p):
    qs = urllib.parse.urlencode({"OC": oc, "type": "JSON", **p})
    with urllib.request.urlopen(f"https://www.law.go.kr/DRF/{path}?{qs}", timeout=60) as r:
        return json.load(r)

def have_set():
    out = set()
    for p in OUT.glob("*_dong_tasks_auto.json"):
        d = json.loads(p.read_text(encoding="utf-8"))
        out.add((d["sido"], d["gov"]))
    return out

# ── A) 레지스트리 사각 재검색 ──────────────────────────────
def gap_search(oc):
    reg = json.load(open("registry_national.json", encoding="utf-8"))["registry"]
    all_govs = {(r["sido"], r["gov"]) for r in reg}
    has_rule = {(r["sido"], r["gov"]) for r in reg if r["reg_type"] == "행정기구설치규칙"}
    gaps = sorted(all_govs - has_rule)
    print(f"[A] 레지스트리 사각: {len(gaps)}곳")
    found = []
    for sido, gov in gaps:
        best = None
        for q in (f"{gov} 행정기구", f"{gov} 직제"):
            try:
                d = api(oc, "lawSearch.do", target="ordin", query=q, display=30)["OrdinSearch"]
            except Exception as e:
                print(f"  [ERR search] {gov}: {e}"); continue
            rows = d.get("law") or []
            if isinstance(rows, dict): rows = [rows]
            for it in rows:
                org = (it.get("지자체기관명") or "").strip()
                name = it.get("자치법규명") or ""
                if not org.endswith(gov) or sido.split()[0][:2] not in org: continue
                if re.search(r"의회|교육", name): continue
                if not re.search(r"(행정기구|직제).*(규칙)", name): continue
                if best is None or it.get("공포일자", "") > best["공포일자"]: best = it
            time.sleep(0.4)
        if not best:
            print(f"  [미발견] {sido} {gov}"); continue
        mst = best["자치법규일련번호"]
        dest = RAWN / f"{sido}_{gov}_{mst}.json"
        if not dest.exists():
            try:
                dest.write_text(json.dumps(api(oc, "lawService.do", target="ordin", MST=mst),
                                           ensure_ascii=False), encoding="utf-8")
                time.sleep(0.6)
            except Exception as e:
                print(f"  [ERR fetch] {gov}: {e}"); continue
        found.append({"sido": sido, "gov": gov, "mst": mst, "name": best["자치법규명"],
                      "promulgated": best["공포일자"], "effective": best["시행일자"]})
        print(f"  [수집] {sido} {gov}: {best['자치법규명']} ({best['공포일자']})")
    return found

# ── B) 캐시 별표 심층 재스캔 ──────────────────────────────
def sheet_tasks_deep(rows):
    """1) 연번 모드(ax.rows_to_tasks) → 2) 내장번호 모드(서울형: 셀 안 'N. …')
       → 3) 열 모드: '분장사무/업무' 헤더 열의 값 나열"""
    tasks = ax.rows_to_tasks(rows)
    if len(tasks) >= 3: return tasks
    # 내장번호 모드: (단위업무 | 세부사항) 셀에 "N. 사무명" — 행에서 가장 오른쪽 매칭 채택
    emb, n = [], 0
    for cells in rows:
        cl = [ax.clean(c) for c in cells[:5]]
        hit = None
        for c in cl:
            m = re.match(r"\d{1,2}\.\s*([^\d].{2,})", c)
            if m: hit = m.group(1).strip()
        if hit:
            n += 1; emb.append((n, hit))
    if len(emb) >= 3: return emb
    hdr_i = col_i = None
    for i, cells in enumerate(rows[:10]):
        for j, c in enumerate(cells):
            if re.search(r"분장\s*사무|사무\s*내용|단위\s*업무|업무\s*내용", ax.clean(c)):
                hdr_i, col_i = i, j; break
        if hdr_i is not None: break
    if hdr_i is None: return tasks
    out, n = [], 0
    for cells in rows[hdr_i+1:]:
        if col_i >= len(cells): continue
        t = ax.clean(cells[col_i])
        if len(t) < 4 or re.fullmatch(r"[○◎●\d.\s]+", t): continue
        n += 1; out.append((n, t))
    return out if len(out) >= 3 else tasks

STATE = pathlib.Path("rescan_state.json")

def hwpx_emd_sections(path):
    """HWPX(application/hwp+zip): Contents/section*.xml의 표에서 읍면동 표 추출"""
    import zipfile, html as ht
    secs = []
    with zipfile.ZipFile(path) as z:
        xml = "".join(z.read(n).decode("utf-8", errors="ignore")
                      for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n))
    for tbl in re.findall(r"<hp:tbl[ >].*?</hp:tbl>", xml, re.S):
        rows = []
        for tr in re.findall(r"<hp:tr[ >].*?</hp:tr>", tbl, re.S):
            cells = []
            for tc in re.findall(r"<hp:tc[ >].*?</hp:tc>", tr, re.S):
                cells.append(ht.unescape(" ".join(re.findall(r"<hp:t[^>]*>([^<]*)</hp:t>", tc))))
            rows.append(cells)
        head = " ".join(c for r in rows[:3] for c in r if len(c) <= 12)
        if not EMD_CELL.search(head): continue
        ts = [ax.mk(n, t) for n, t in sheet_tasks_deep(rows)]
        if len(ts) >= 3:
            secs.append({"article": "별표", "article_title": "읍면동(HWPX 표)", "tasks": ts})
    return secs

def deep_rescan(max_govs=None):
    have = have_set()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    # 캐시 파일을 (sido, gov)로 그룹핑
    groups = {}
    for p in sorted(RAWA.iterdir()):
        m = re.match(r"(?:전결_)?([^_]+)_([^_]+)_(\d+)\.(bin|xlsx)$", p.name)
        if not m: continue
        sido_or_gov = m.group(1)
        # 전결_<gov>_<seq> (전남광주 초기 배치) vs <sido>_<gov>_<i>
        if p.name.startswith("전결_") and not m.group(2).isdigit():
            continue  # 전남광주 초기 파일은 명명이 달라 제외 (이미 처리됨)
        sido, gov = m.group(1), m.group(2)
        if (sido, gov) in have: continue
        groups.setdefault((sido, gov), []).append(p)
    todo = [(k, v) for k, v in sorted(groups.items()) if f"{k[0]}|{k[1]}" not in state]
    print(f"[B] 심층 재스캔 대상: {len(groups)}곳 (미시도 {len(todo)}곳)")
    results = []
    for (sido, gov), files in todo[:max_govs] if max_govs else todo:
        sections = []
        for f in files:
            if f.suffix == ".xlsx" and f.with_suffix(".bin").exists() and f.with_suffix(".bin") in files:
                continue  # bin과 중복
            head = f.read_bytes()[:4]
            try:
                if head[:2] == b"PK" or f.suffix == ".xlsx":
                    import openpyxl
                    tmp = f if f.suffix == ".xlsx" else f.with_suffix(".xlsx")
                    if not tmp.exists(): tmp.write_bytes(f.read_bytes())
                    try:
                        wb = openpyxl.load_workbook(tmp, read_only=True, data_only=True)
                    except Exception:
                        sections.extend(hwpx_emd_sections(f))   # HWPX(hwp+zip)일 수 있음
                        continue
                    names, getrows = wb.sheetnames, (lambda sn: ax.sheet_rows_xlsx(tmp, sn))
                elif head == b"\xd0\xcf\x11\xe0":
                    try:
                        import xlrd
                        wb = xlrd.open_workbook(f)
                        names, getrows = wb.sheet_names(), (lambda sn: ax.sheet_rows_xls(f, sn))
                    except Exception:
                        rows, html = ax.hwp_all_rows(f)
                        names, getrows = None, None
                        for tb in re.findall(r"<table[^>]*>(.*?)</table>", html, re.S):
                            txt = re.sub(r"<[^>]+>", " ", tb)
                            if not EMD_CELL.search(txt[:400]): continue
                            import html as ht
                            trows = [[ht.unescape(re.sub(r"<[^>]+>", "", td_)) for td_ in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
                                     for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S)]
                            ts = [ax.mk(n, t) for n, t in sheet_tasks_deep(trows)]
                            if len(ts) >= 3:
                                sections.append({"article": "별표", "article_title": "읍면동(HWP)", "tasks": ts})
                else:
                    continue
                if names is None: continue
                for sn in names:
                    rows = getrows(sn)
                    # 시트명 매칭 또는 상단의 '짧은 제목 셀'(≤12자)만 인정 —
                    # 본문 사무 문장 속 '읍면동' 언급(광양 감사담당관 오탐)을 배제
                    name_hit = bool(EMD_CELL.search(sn))
                    head_hit = any(len(ax.clean(c)) <= 12 and EMD_CELL.search(ax.clean(c))
                                   for r in rows[:4] for c in r)
                    if not (name_hit or head_hit): continue
                    ts = [ax.mk(n, t) for n, t in sheet_tasks_deep(rows)]
                    if len(ts) >= 3:
                        scope = None
                        if re.fullmatch(r".{1,6}(읍|면|동)", sn.strip()):
                            scope = ("unit_list", json.dumps([sn.strip()], ensure_ascii=False))
                        sec = {"article": "별표", "article_title": sn, "tasks": ts}
                        if scope: sec["scope_cond"] = scope
                        sections.append(sec)
            except Exception as e:
                pass
        n_all = sum(len(s["tasks"]) for s in sections)
        if n_all > 300 or not sections:
            results.append({"sido": sido, "gov": gov, "status": f"미회수({n_all})"})
            state[f"{sido}|{gov}"] = f"미회수({n_all})"
            STATE.write_text(json.dumps(state, ensure_ascii=False, indent=0), encoding="utf-8")
            continue
        # mst: 레지스트리에서 이 gov의 전결규칙(우선) 또는 행정기구규칙
        reg = json.load(open("registry_national.json", encoding="utf-8"))["registry"]
        cand = [r for r in reg if r["sido"] == sido and r["gov"] == gov and not re.search(r"의회|교육", r["name"] or "")]
        cand.sort(key=lambda r: (r["reg_type"] != "사무전결규칙", -int(r["promulgated"] or 0)))
        mst = cand[0]["mst"] if cand else "unknown"
        doc = {"schema_version": "0.1-auto", "sido": sido, "gov": gov, "mst": mst,
               "extracted_by": "rescan_national.py (심층 재스캔 — 검수 전)", "sections": sections}
        (OUT / f"{sido}_{gov}_dong_tasks_auto.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        results.append({"sido": sido, "gov": gov, "status": "회수", "n": n_all})
        state[f"{sido}|{gov}"] = f"회수({n_all})"
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"  [회수] {sido} {gov}: {n_all}건")
    return results

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--oc", required=True)
    p.add_argument("--max", type=int, default=None); p.add_argument("--skip-gap", action="store_true")
    a = p.parse_args(); oc = a.oc
    found = [] if a.skip_gap else gap_search(oc)
    # 신규 수집분을 레지스트리에 반영
    if found:
        reg = json.load(open("registry_national.json", encoding="utf-8"))
        for f in found:
            reg["registry"].append({**f, "reg_type": "행정기구설치규칙", "org": f"{f['sido']} {f['gov']}",
                                    "extraction_status": "대기"})
        pathlib.Path("registry_national.json").write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
        # 조문형 추출 재실행 대상
        for f in found:
            r = xn.process(RAWN / f"{f['sido']}_{f['gov']}_{f['mst']}.json")
            print(f"  [분류] {f['gov']}: {r['class']} {r['n_tasks']}건")
    res = deep_rescan(a.max)
    pathlib.Path("rescan_report.json").write_text(json.dumps(
        {"gap_found": found, "rescan": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [r for r in res if r["status"] == "회수"]
    print(f"\n[B] 회수: {len(ok)}곳 {sum(r.get('n',0) for r in ok)}건")

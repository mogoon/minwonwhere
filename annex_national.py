#!/usr/bin/env python3
"""별표참조형 지자체의 별표 파일 일괄 다운로드 + 읍면동 시트/표 자동 추출
입력: classify_national.json (class='별표참조형')
출력: raw_annex_national/ (원본), extracted_national/<sido>_<gov>_dong_tasks_auto.json,
      annex_national_report.json (수율 보고)

추출 휴리스틱:
  XLSX/구XLS — 시트명이 읍면동성(읍면|읍·면|동 등) → (연번, 사무[, 비고]) 행 추출
  HWP5      — hwp5html 표에서 숫자 연번 행 추출
"""
import json, pathlib, re, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, ".")
from extract_jo import tag_cf, split_condition

RAW = pathlib.Path("raw_annex_national"); RAW.mkdir(exist_ok=True)
OUT = pathlib.Path("extracted_national"); OUT.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (personal research; low-rate)"}

EMD_SHEET = re.compile(r"읍\s*[ㆍ·]?\s*면|읍면|(^|[ \d.()\[\]-])(읍|면|동)(장|사무소|주민센터|행정복지)?\s*([)\]]|$)|출장소|행정동")

def clean(s):
    if s is None: return ""
    if isinstance(s, float) and s.is_integer(): s = int(s)   # xlrd/openpyxl 연번 1.0 → 1
    return re.sub(r"\s+", " ", str(s)).strip()

def mk(no, task, cond=None):
    task, c2 = split_condition(task)
    cond = cond or c2
    cf, unc = tag_cf(task)
    rec = {"no": no, "task": task, "citizen_facing": cf}
    if cond: rec["condition"] = cond
    if unc: rec["cf_uncertain"] = True
    return rec

def rows_to_tasks(rows):
    """행 리스트 → (연번, 사무) 추출: 숫자 셀 다음의 첫 비어있지 않은 텍스트 셀"""
    tasks = []
    for cells in rows:
        cells = [clean(c) for c in cells]
        num_i = next((i for i, c in enumerate(cells) if re.fullmatch(r"\d{1,3}", c)), None)
        if num_i is None: continue
        text = next((c for c in cells[num_i+1:] if c and not re.fullmatch(r"[○◎●기안전결\s]*", c)), "")
        if len(text) < 3: continue
        tasks.append((int(cells[num_i]), text))
    # 연번이 1부터 시작하는 시퀀스인지 대략 검증 (표 머리글 오탐 방지)
    return tasks if tasks and tasks[0][0] <= 2 else tasks

def sheet_rows_xlsx(path, sheet):
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)[sheet]
    return [list(r) for r in ws.iter_rows(values_only=True)]

def sheet_rows_xls(path, sheet):
    import xlrd
    wb = xlrd.open_workbook(path)
    s = wb.sheet_by_name(sheet)
    return [[s.cell_value(r, c) for c in range(s.ncols)] for r in range(s.nrows)]

def hwp_all_rows(path):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([".venv/bin/hwp5html", "--output", td + "/o", str(path)],
                       check=True, capture_output=True, timeout=120)
        html = pathlib.Path(td, "o", "index.xhtml").read_text(encoding="utf-8")
    import html as ht
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        rows.append([ht.unescape(re.sub(r"<[^>]+>", "", td_)).replace("\r", " ")
                     for td_ in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)])
    return rows, html

def process_gov(rec):
    sido, gov = rec["sido"], rec["gov"]
    report = {"sido": sido, "gov": gov, "files": [], "n_tasks": 0, "status": "미추출"}
    sections = []
    for i, af in enumerate(rec.get("annex_files") or []):
        url = af.get("url")
        if not url: continue
        dest = RAW / f"{sido}_{gov}_{i}.bin"
        if not dest.exists():
            try:
                req = urllib.request.Request(url.replace("http://", "https://"), headers=UA)
                dest.write_bytes(urllib.request.urlopen(req, timeout=60).read())
                time.sleep(0.8)
            except Exception as e:
                report["files"].append({"title": af.get("title"), "err": str(e)[:60]}); continue
        head = dest.read_bytes()[:4]
        fmt = "xlsx" if head[:2] == b"PK" else ("ole" if head == b"\xd0\xcf\x11\xe0" else
              ("hwp5" if b"HWP" in dest.read_bytes()[:64] else "?"))
        # HWP5 시그니처 확인 보정
        if fmt == "ole":
            try:
                import xlrd; xlrd.open_workbook(dest); fmt = "xls"
            except Exception: fmt = "hwp5"
        finfo = {"title": af.get("title"), "fmt": fmt, "sheets_emd": []}
        try:
            if fmt in ("xlsx", "xls"):
                if fmt == "xlsx":
                    import openpyxl
                    tmp = dest.with_suffix(".xlsx"); tmp.write_bytes(dest.read_bytes())
                    names = openpyxl.load_workbook(tmp, read_only=True).sheetnames
                    getrows = lambda sn: sheet_rows_xlsx(tmp, sn)
                else:
                    import xlrd
                    names = xlrd.open_workbook(dest).sheet_names()
                    getrows = lambda sn: sheet_rows_xls(dest, sn)
                emd = [sn for sn in names if EMD_SHEET.search(sn)]
                finfo["sheets_emd"] = emd
                for sn in emd:
                    tasks = [mk(n, t) for n, t in rows_to_tasks(getrows(sn))]
                    if len(tasks) >= 3:
                        scope = None
                        if re.fullmatch(r".{1,6}(읍|면|동)", sn.strip()):
                            scope = ("unit_list", json.dumps([sn.strip()], ensure_ascii=False))
                        sec = {"article": f"별표[{af.get('title','')[:20]}]", "article_title": sn, "tasks": tasks}
                        if scope: sec["scope_cond"] = scope
                        sections.append(sec)
            elif fmt == "hwp5":
                rows, html = hwp_all_rows(dest)
                # 표 단위로 게이트: 읍면동 제목이 표 텍스트에 있는 표만 (전체 전결표 오탐 방지)
                tables = re.findall(r"<table[^>]*>(.*?)</table>", html, re.S)
                for tb in tables:
                    txt = re.sub(r"<[^>]+>", " ", tb)
                    if not re.search(r"읍\s*[ㆍ·]?\s*면|읍면|동장|행정복지센터", txt[:300]): continue
                    trows = []
                    import html as ht
                    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S):
                        trows.append([ht.unescape(re.sub(r"<[^>]+>", "", td_)) for td_ in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)])
                    tasks = [mk(n, t) for n, t in rows_to_tasks(trows)]
                    if len(tasks) >= 3:
                        sections.append({"article": f"별표[{af.get('title','')[:20]}]",
                                         "article_title": "읍면동(HWP 표)", "tasks": tasks})
        except Exception as e:
            finfo["err"] = str(e)[:80]
        report["files"].append(finfo)
    # 품질 게이트: 읍면동 분장은 통상 수십~170건 — 과대 추출은 본청표 오탐으로 간주
    n_all = sum(len(s["tasks"]) for s in sections)
    if n_all > 300:
        report["status"] = f"오탐의심(제외, {n_all}건)"
        sections = []
    if sections:
        n = sum(len(s["tasks"]) for s in sections)
        doc = {"schema_version": "0.1-auto", "sido": sido, "gov": gov, "mst": rec["mst"],
               "reg": {"type": "행정기구설치규칙", "name": None, "promulgated": "", "effective": ""},
               "extracted_by": "annex_national.py (별표 기계추출 — 검수 전)", "sections": sections}
        (OUT / f"{sido}_{gov}_dong_tasks_auto.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        report.update(n_tasks=n, status="추출")
    return report

if __name__ == "__main__":
    recs = [r for r in json.load(open("classify_national.json", encoding="utf-8"))
            if r["class"] == "별표참조형"]
    reports = []
    for r in recs:
        rep = process_gov(r)
        reports.append(rep)
        print(f"[{rep['status']}] {rep['sido']} {rep['gov']}: {rep['n_tasks']}건 "
              f"({[f.get('fmt') for f in rep['files']]}, emd시트 {sum(len(f.get('sheets_emd',[])) for f in rep['files'])})")
    pathlib.Path("annex_national_report.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [r for r in reports if r["status"] == "추출"]
    print(f"\n추출 성공 {len(ok)}/{len(reports)}곳, 합계 {sum(r['n_tasks'] for r in ok)}건")

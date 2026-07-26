#!/usr/bin/env python3
"""별표형 지자체의 별표 파일(raw_annex/) → 구조화 JSON (extracted/)
- XLSX: 연번|분장사무|비고 (진도군 별표7, 화순군 별표7·8 — 개정후 시트 우선)
- HWP: hwp5html 변환 후 표 파싱 (완도군 별표8: 연번|사무, 영암군 별표4: 구분|연번|사무)
citizen_facing 휴리스틱은 extract_jo.py와 동일.

usage: .venv/bin/python extract_annex.py
"""
import json, pathlib, re, subprocess, sys, tempfile
sys.path.insert(0, ".")
from extract_jo import tag_cf, split_condition

OUT = pathlib.Path("extracted"); OUT.mkdir(exist_ok=True)

def finalize(gov, mst, article, title, raw_items, source_file):
    tasks = []
    for no, task, extra_cond in raw_items:
        task = re.sub(r"\s+", " ", task).strip()
        if not task or task in ("분장사무", "세부 분장사무 내역"): continue
        task, cond = split_condition(task)
        cond = cond or extra_cond
        cf, unc = tag_cf(task)
        rec = {"no": no, "task": task, "citizen_facing": cf}
        if cond: rec["condition"] = cond
        if unc: rec["cf_uncertain"] = True
        tasks.append(rec)
    doc = {"schema_version": "0.1-auto", "gov": gov, "mst": mst,
           "extracted_by": f"extract_annex.py ← {source_file} (기계추출 — 검수 전)",
           "sections": [{"article": article, "article_title": title, "tasks": tasks}]}
    dest = OUT / f"{gov}_dong_tasks_auto.json"
    # 이미 있으면 섹션 병합 (화순: 읍 별표7 + 면 별표8)
    if dest.exists():
        prev = json.loads(dest.read_text(encoding="utf-8"))
        prev["sections"].append(doc["sections"][0])
        doc = prev
    dest.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    conds = sum(1 for t in tasks if t.get("condition"))
    print(f"[OK] {gov} {title}: {len(tasks)}개 호 (조건 {conds}) → {dest.name}")

def xlsx_items(path, sheet_pref=None):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[sheet_pref] if sheet_pref and sheet_pref in wb.sheetnames else wb.active
    items, n = [], 0
    for row in ws.iter_rows(values_only=True):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if len(cells) < 2 or cells[1] in ("", "분장사무"): continue
        if cells[0].startswith(("[별표", "(별표", "연번")) or "관련)" in cells[1]: continue
        n += 1
        cond = cells[2] if len(cells) > 2 and cells[2] and cells[2] != "비고" else None
        items.append((n, cells[1], cond))
    return items

def hwp_rows(path):
    """hwp5html → 표의 행별 셀 리스트"""
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([".venv/bin/hwp5html", "--output", td + "/o", str(path)],
                       check=True, capture_output=True)
        html = pathlib.Path(td, "o", "index.xhtml").read_text(encoding="utf-8")
    import html as ht
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cells = [ht.unescape(re.sub(r"<[^>]+>", "", td_)).replace("\r", " ").strip()
                 for td_ in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        cells = [re.sub(r"\s+", " ", c) for c in cells]
        if any(cells): rows.append(cells)
    return rows

def hwp_items_2col(path):
    """완도형: [연번, 사무] (헤더/반복헤더 스킵)"""
    items = []
    for cells in hwp_rows(path):
        if len(cells) < 2 or not re.fullmatch(r"\d+", cells[0]): continue
        items.append((int(cells[0]), cells[1], None))
    return items

def hwp_items_3col(path, all_range_pat):
    """영암형: [구분, 연번, 사무] — 구분이 전체범위 패턴이면 조건 없음"""
    items = []
    for cells in hwp_rows(path):
        if len(cells) < 3 or not re.fullmatch(r"\d+", cells[1]): continue
        scope = cells[0]
        cond = None if re.search(all_range_pat, scope) else (scope + "에 한함" if scope else None)
        items.append((int(cells[1]), cells[2], cond))
    return items

if __name__ == "__main__":
    finalize("진도군", "2134337", "제13조 별표7", "읍·면의 분장사무",
             xlsx_items("raw_annex/진도군_별표7_읍면분장사무.xlsx"), "별표7 XLSX")
    finalize("화순군", "2105857", "제12조 별표7", "화순읍의 분장사무",
             xlsx_items("raw_annex/화순군_별표7_화순읍분장사무.xlsx", "(개정후)"), "별표7 XLSX")
    finalize("화순군", "2105857", "제13조 별표8", "면의 분장사무",
             xlsx_items("raw_annex/화순군_별표8_면분장사무.xlsx"), "별표8 XLSX")
    finalize("완도군", "2125829", "제16조 별표8", "읍ㆍ면장의 분장사무",
             hwp_items_2col("raw_annex/완도군_별표8_읍면장분장사무.bin"), "별표8 HWP")
    finalize("영암군", "2093617", "제3조 별표4", "읍·면 분장사무",
             hwp_items_3col("raw_annex/영암군_별표4_읍면분장사무.bin", r"영암읍\s*~\s*미암면"), "별표4 HWP")

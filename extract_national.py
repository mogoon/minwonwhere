#!/usr/bin/env python3
"""raw_national/*.json (DRF JSON 본문) → 읍면동 분장사무 분류 + 조문형 자동 추출
분류:
  조문형        — 조내용이 "…(읍|면|동)장은 … 분장한다" + 호 목록 → 즉시 추출
  별표참조형    — 읍면동 분장 조문이 별표를 가리킴 → 별표 URL 기록 (2단계 다운로드)
  없음(전결추적) — 본 규칙에 읍면동 사무 부재 → 사무전결규칙 추적 대상

usage: python3 extract_national.py   # → extracted_national/ + classify_national.json
"""
import json, pathlib, re, sys
sys.path.insert(0, ".")
from extract_jo import tag_cf, split_condition, INTRO

RAW = pathlib.Path("raw_national")
OUT = pathlib.Path("extracted_national"); OUT.mkdir(exist_ok=True)

EMD_TITLE = re.compile(r"읍|면(?!허|제)|동(?!물|의회)|하부행정")
BYL_REF = re.compile(r"별표\s*(\d+)?\s*[과와]?\s*같다")

def jo_text(jo):
    c = jo.get("조내용", "")
    if isinstance(c, list): c = "\n".join(str(x) for x in c)
    return str(c)

def extract_ho(text):
    """조내용에서 '1. … 2. …' 호 목록 — DRF JSON은 개행 없이 이어지므로
    순번이 1부터 증가하는 마커만 호 경계로 인정 (제131조/날짜 등 숫자 오탐 방지)"""
    marks, expect = [], 1
    for m in re.finditer(r"(\d{1,3})\.", text):
        n = int(m.group(1))
        if n != expect: continue
        if m.start() > 0 and text[m.start()-1].isdigit(): continue  # "131." 같은 조번호/연도 꼬리 방지
        marks.append((n, m.start(), m.end()))
        expect += 1
    items = []
    for i, (n, s, e) in enumerate(marks):
        end = marks[i+1][1] if i+1 < len(marks) else len(text)
        body = text[e:end]
        body = re.split(r"[①②③④⑤⑥⑦⑧⑨⑩]", body)[0]          # 다음 항부터 잘라냄
        body = re.sub(r"<[^>]*>", "", body)                      # 개정 주석 등
        body = re.sub(r"\s+", " ", body).strip(" .")
        body = re.sub(r"(?:\s*/\s*)?[가-하]\.\s*", " / ", body).strip(" /")  # 가지목 병합
        if body: items.append({"no": n, "task": body})
    return items

def process(path):
    d = json.loads(path.read_text(encoding="utf-8"))["LawService"]
    info = d.get("자치법규기본정보", {})
    jomun = d.get("조문")
    jos = jomun.get("조", []) if isinstance(jomun, dict) else []
    if isinstance(jos, dict): jos = [jos]
    sido, gov, mst = path.stem.split("_")

    sections, byl_refs = [], []
    for jo in jos:
        if jo.get("조문여부") != "Y": continue
        title = str(jo.get("조제목") or "")
        text = jo_text(jo)
        head = text[:200].replace(" ", " ")
        intro_hit = INTRO.search(head) and not re.search(r"부\s*읍|부읍|부면장|부동장", head[:60])
        if not intro_hit:
            # 별표 참조형: "읍·면·동(장)의 분장사무는 별표 N과 같다"
            if EMD_TITLE.search(title) and "분장" in (title + head) and BYL_REF.search(head) and "직급" not in title:
                byl_refs.append({"jo_title": title, "text": head[:120]})
            continue
        items = extract_ho(text)
        if len(items) < 3: continue  # 부읍면장 보좌사무(1~2호) 등 노이즈 배제
        tasks = []
        for it in items:
            task, cond = split_condition(it["task"])
            cf, unc = tag_cf(task)
            rec = {"no": it["no"], "task": task, "citizen_facing": cf}
            if cond: rec["condition"] = cond
            if unc: rec["cf_uncertain"] = True
            tasks.append(rec)
        num = jo.get("조문번호")
        num = num[0] if isinstance(num, list) else num
        art = f"제{int(str(num)[:4] or 0)}조" if str(num).isdigit() else str(num)
        sections.append({"article": art, "article_title": title, "tasks": tasks})

    byldata = d.get("별표")
    annex = byldata.get("별표단위") if isinstance(byldata, dict) else None
    if isinstance(annex, dict): annex = [annex]
    annex_files = [{"title": a.get("별표제목"), "url": a.get("별표첨부파일명"), "fmt": a.get("별표첨부파일구분")}
                   for a in (annex or [])]

    cls = "조문형" if sections else ("별표참조형" if byl_refs or (annex_files and any(
        EMD_TITLE.search(a["title"] or "") and "분장" in (a["title"] or "") for a in annex_files)) else "없음(전결추적)")
    if sections:
        n = sum(len(s["tasks"]) for s in sections)
        doc = {"schema_version": "0.1-auto", "sido": sido, "gov": gov, "mst": mst,
               "reg": {"type": "행정기구설치규칙", "name": info.get("자치법규명"),
                       "promulgated": str(info.get("공포일자", "")), "effective": str(info.get("시행일자", ""))},
               "extracted_by": "extract_national.py (DRF JSON 기계추출 — 검수 전)", "sections": sections}
        (OUT / f"{sido}_{gov}_dong_tasks_auto.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"sido": sido, "gov": gov, "mst": mst, "class": cls,
            "n_tasks": sum(len(s["tasks"]) for s in sections),
            "sections": [s["article"] + " " + s["article_title"] for s in sections],
            "byl_refs": byl_refs, "annex_files": annex_files}

if __name__ == "__main__":
    results = [process(p) for p in sorted(RAW.glob("*.json"))]
    pathlib.Path("classify_national.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    c = Counter(r["class"] for r in results)
    print(c)
    print(f"조문형 추출 합계: {sum(r['n_tasks'] for r in results)}건 / {c['조문형']}곳")
    for r in results:
        if r["class"] == "별표참조형":
            print(f"  [별표] {r['sido']} {r['gov']}: {[b['jo_title'] for b in r['byl_refs']][:2]}")

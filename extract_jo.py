#!/usr/bin/env python3
"""raw_public/*.html에서 읍면동 분장사무 조문을 추출 → 구조화 JSON
판별 규칙: 조문 도입부가 "(읍|면|동)장은/읍ㆍ면ㆍ동장은 ... 분장한다" 형태인 조문.
citizen_facing은 키워드 휴리스틱 (검수 필요 항목은 cf_uncertain=true 표시).

usage: python3 extract_jo.py            # 전체 → extracted/<gov>_dong_tasks.json
"""
import json, pathlib, re, sys
from html.parser import HTMLParser

RAW = pathlib.Path("raw_public")
OUT = pathlib.Path("extracted"); OUT.mkdir(exist_ok=True)

INTRO = re.compile(r"(읍\s*[ㆍ·]?\s*면\s*[ㆍ·]?\s*동장|읍장\s*[ㆍ·]?\s*면장|동장|읍장|면장)\s*(?:등)?[은는].{0,20}(분장|사무를 담당|처리)")

CF_POS = ("발급","신고","신청","접수","증명","열람","교부","등록","민원","확인서",
          "상담","지원금","수당","급여","바우처","임대","분양","투표","선거인명부",
          "과태료","고지","징수","체납","인감","주민등록","가족관계","확정일자",
          "쓰레기","폐기물","주차","도로점용","광고물","위생","재해","구호","보조")
CF_NEG = ("서무","인사","복무","공인관리","문서수발","비밀문서","보안","예산편성",
          "자금배정","출납","결산","회계","청사","차량","시설물 유지","행정감사",
          "지적사항","동향","직원","당직","물품관리","기록물","평가","통계","포상")

def strip_tags(html):
    return re.sub(r"<[^>]+>", "", html)

def find_target_jo(html):
    """(조번호, 조제목, lawcon HTML) — INTRO 패턴에 맞는 분장/사무 조문"""
    results = []
    for m in re.finditer(r'<div class="lawcon">(.*?)</div>', html, re.S):
        block = m.group(1)
        head = re.search(r"제(\d+)조(의\d+)?\(([^)]+)\)", block)
        if not head: continue
        title = head.group(3)
        if "분장" not in title and "사무" not in title: continue
        if "직급" in title: continue
        intro = strip_tags(block)[:300].replace("\xa0", " ")
        if INTRO.search(intro):
            results.append((f"제{head.group(1)}조{head.group(2) or ''}", title, block, intro))
    return results

def extract_items(block):
    """호(1. 2. ...) 목록 추출. 가지목(가.나.)은 상위 호에 병합."""
    items = []
    for p in re.finditer(r'<p class="pty1_de2">(.*?)</p>', block, re.S):
        t = strip_tags(p.group(1)).replace("\xa0", " ").strip()
        t = re.sub(r"\s+", " ", t).strip()
        if not t: continue
        mnum = re.match(r"(\d+)\.\s*(.+)", t)
        if mnum:
            items.append({"no": int(mnum.group(1)), "task": mnum.group(2).strip()})
        elif items and re.match(r"[가-하]\.\s*", t):
            items[-1]["task"] += " / " + re.sub(r"^[가-하]\.\s*", "", t)
    return items

def split_condition(task):
    """항목 끝 괄호 조건 분리: '...(농촌동에 한함)' / '...(농촌동)' / '...(유덕동, 서창동)' → condition"""
    m = re.search(r"[\(（]([^()（）]*(?:한함|한한다|만 해당|에 한정)[^()（）]*)[\)）]\s*$", task)
    if m:
        return task[:m.start()].strip(), m.group(1).strip()
    # '한함' 없는 꼬리 괄호: 내용이 동유형 또는 읍면동명(열거)일 때만 조건으로 인정
    m = re.search(r"[\(（]([^()（）]{1,30})[\)）]\s*$", task)
    if m:
        body = m.group(1).strip()
        if body in ("농촌동", "도시동"):
            return task[:m.start()].strip(), body
        tokens = [t.strip() for t in body.split(",")]
        if tokens and all(re.fullmatch(r"[가-힣0-9]{1,7}[읍면동]", t) for t in tokens):
            return task[:m.start()].strip(), body + "에 한함"
    return task, None

def tag_cf(task):
    pos = any(k in task for k in CF_POS)
    neg = any(k in task for k in CF_NEG)
    if pos and not neg: return 1, False
    if neg and not pos: return 0, False
    return (1, True) if pos else (0, True)   # 애매 → uncertain 표시

def process(path):
    gov = path.name.split("_")[0]
    mst = path.stem.split("_")[1]
    html = path.read_text(encoding="utf-8")
    found = find_target_jo(html)
    if not found:
        return None
    out_all = []
    for article, title, block, intro in found:
        tasks = []
        for it in extract_items(block):
            task, cond = split_condition(it["task"])
            cf, unc = tag_cf(task)
            rec = {"no": it["no"], "task": task, "citizen_facing": cf}
            if cond: rec["condition"] = cond
            if unc: rec["cf_uncertain"] = True
            tasks.append(rec)
        if tasks:
            out_all.append({"article": article, "article_title": title,
                            "intro": intro[:120], "tasks": tasks})
    if not out_all:
        return None
    doc = {"schema_version": "0.1-auto", "gov": gov, "mst": mst,
           "extracted_by": "extract_jo.py (기계추출 — 검수 전)", "sections": out_all}
    dest = OUT / f"{gov}_dong_tasks_auto.json"
    dest.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(s["tasks"]) for s in out_all)
    uncertain = sum(1 for s in out_all for t in s["tasks"] if t.get("cf_uncertain"))
    conds = sum(1 for s in out_all for t in s["tasks"] if t.get("condition"))
    print(f"[OK] {gov}: {[s['article'] for s in out_all]} — {n}개 호 (조건 {conds}, cf애매 {uncertain}) → {dest.name}")
    return doc

if __name__ == "__main__":
    hits, misses = [], []
    for p in sorted(RAW.glob("*.html")):
        (hits if process(p) else misses).append(p.name.split("_")[0])
    print(f"\n조문형 추출 성공: {sorted(set(hits))}")
    print(f"조문 미발견(별표/별도규정 추적 필요): {sorted(set(misses) - set(hits))}")

#!/usr/bin/env python3
"""extracted_national/*.json → 전국 적재 SQL (tasks_national_v0.1.sql)
- gov_code: "{시도약칭}-{시군구명}" (예: 서울-마포구) — 동명 충돌 원천 차단
- 전남광주통합특별시는 기존 코드로 적재돼 있어 제외
- 규정 메타는 registry_national.json에서 (gov, 행정기구설치규칙/사무전결규칙) 최신 공포일 선별
usage: python3 migrate_national.py > tasks_national_v0.1.sql
"""
import json, pathlib, re, sys
sys.path.insert(0, ".")
from migrate_tasks import esc, norm, classify_condition

SIDO_ABBR = {
 "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
 "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기",
 "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
 "전북특별자치도": "전북", "경상북도": "경북", "경상남도": "경남",
 "제주특별자치도": "제주", "전남광주통합특별시": "전남광주",
}
SKIP_SIDO = {"전남광주통합특별시"}  # 기존 적재분
VERIFIED = "2026-07-11"

def dt(s):
    s = str(s or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:]}" if len(s) == 8 else s

def load_reg_index():
    reg = json.load(open("registry_national.json", encoding="utf-8"))["registry"]
    idx, by_mst = {}, {}
    for r in reg:
        by_mst[r["mst"]] = r
        if re.search(r"의회|교육", r.get("name") or ""): continue
        k = (r["sido"], r["gov"], r["reg_type"])
        if k not in idx or r["promulgated"] > idx[k]["promulgated"]: idx[k] = r
    return idx, by_mst

def main():
    ridx, by_mst = load_reg_index()
    print("-- 전국 확장 적재 v0.1 — 기계추출(검수 전, cf 휴리스틱). 원천: law.go.kr DRF JSON, 확인 " + VERIFIED)
    n_gov = n_task = 0
    for p in sorted(pathlib.Path("extracted_national").glob("*_dong_tasks_auto.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        sido, gov = d["sido"], d["gov"]
        if sido in SKIP_SIDO: continue
        abbr = SIDO_ABBR.get(sido)
        if not abbr:
            print(f"-- [SKIP] 시도약칭 미정: {sido} {gov}", file=sys.stderr); continue
        code = f"{abbr}-{gov}"
        gtype = "gu" if gov.endswith("구") else ("gun" if gov.endswith("군") else "si")
        # 규정 메타: MST 직접 매칭 우선 (전결규칙 경유 추출분의 인용 오류 방지)
        reg = d.get("reg") or {}
        rr = by_mst.get(d["mst"])
        rtype = (rr and rr["reg_type"]) or reg.get("type") or "행정기구설치규칙"
        rr = rr or ridx.get((sido, gov, rtype)) or ridx.get((sido, gov, "행정기구설치규칙"))
        name = reg.get("name") or (rr and rr["name"]) or f"{gov} {rtype}"
        prom = dt(reg.get("promulgated")) or (rr and dt(rr["promulgated"])) or VERIFIED
        eff = dt(reg.get("effective")) or (rr and dt(rr["effective"])) or prom
        mst = d["mst"]
        n = sum(len(s["tasks"]) for s in d["sections"])
        n_gov += 1; n_task += n
        print(f"\n-- ── {sido} {gov} ({n}건) ──")
        print(f"INSERT OR IGNORE INTO govs (code,name,gov_type,sido) VALUES ('{code}','{gov}','{gtype}','{sido}');")
        print(f"INSERT OR REPLACE INTO regulations VALUES ('{mst}','{code}','{esc(rtype)}','{esc(name)}','{prom}','{eff}','{VERIFIED}',0);")
        for s in d["sections"]:
            art = s["article"].split(" ")[0]
            if art.startswith("별표"): art = "별표"   # "별표[제목…" 표기 정리 (인용 품질)
            scope = tuple(s["scope_cond"]) if s.get("scope_cond") else None
            for t in s["tasks"]:
                print(f"INSERT INTO tasks (gov_code,mst,article,ho,name,name_norm,category,citizen_facing,std_id) "
                      f"VALUES ('{code}','{mst}','{esc(art)}',{t['no']},'{esc(t['task'])}','{esc(norm(t['task']))}',"
                      f"'{esc(t.get('category','') or '')}',{t.get('citizen_facing',0)},NULL);")
                conds = []
                if t.get("condition"): conds.append(classify_condition(t["condition"]))
                if scope: conds.append(scope)
                for ctype, cval in conds:
                    print(f"INSERT INTO task_conditions VALUES (last_insert_rowid(),'{ctype}','{esc(cval)}');")
    print(f"\n-- 합계: {n_gov}곳 {n_task}건", file=sys.stderr)

if __name__ == "__main__":
    main()

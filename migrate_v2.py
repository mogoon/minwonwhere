#!/usr/bin/env python3
"""extracted/*_dong_tasks_auto.json (sections 형식) → D1 적재 SQL
govs/regulations 신규 행 + tasks/task_conditions 생성.
usage: python3 migrate_v2.py > tasks_expansion_v0.2.sql
"""
import json, pathlib, re, sys

sys.path.insert(0, ".")
from migrate_tasks import esc, norm, classify_condition, STD_MAP

GOV_META = {  # code, 정식명, 규정명/공포/시행 (registry_v0.2.json 기준)
 "남구":  ("namgu",    "전남광주통합특별시 남구 행정기구 설치 조례 시행규칙", "2026-06-30", "2026-07-01"),
 "북구":  ("bukgu",    "전남광주통합특별시 북구 행정기구 설치 조례 시행규칙", "2026-06-30", "2026-07-01"),
 "곡성군": ("gokseong", "곡성군 행정기구 설치 조례 시행규칙", "2025-12-30", "2025-12-30"),
 "영암군": ("yeongam",  "영암군 행정기구 설치 조례 시행규칙", "2025-12-18", "2026-01-01"),
 "완도군": ("wando",    "완도군 행정기구 설치 조례 시행규칙", "2026-04-24", "2026-04-24"),
 "진도군": ("jindo",    "진도군 행정기구 설치 조례 시행규칙", "2026-05-20", "2026-07-01"),
 "화순군": ("hwasun",   "화순군 행정기구 설치조례 시행규칙", "2026-01-05", "2026-01-05"),
 "강진군": ("gangjin",  None, None, None),   # reg 정보는 JSON의 reg 필드 사용 (전결규칙)
 "장성군": ("jangseong", None, None, None),
}
GOV_TYPE = {"남구": "gu", "북구": "gu"}
VERIFIED = "2026-07-11"
SKIP = {"광산구", "서구"}  # 기존 적재분 (tasks_gwangsan/seogu.sql)

# 섹션 단위 적용범위 조건 (조문/별표가 특정 단위에만 적용될 때)
SECTION_SCOPE = {("화순군", "제12조 별표7"): ("unit_list", '["화순읍"]'),
                 ("화순군", "제13조 별표8"): ("free", "면 지역(화순읍 제외)")}

def main():
    print("-- 확장 적재 v0.2 — 기계추출분 7개 시군구 (검수 전: cf_uncertain 항목 존재)")
    print("-- 원천: raw_public/*.html + raw_annex/* (law.go.kr 공개 경로, 확인 " + VERIFIED + ")")
    for p in sorted(pathlib.Path("extracted").glob("*_dong_tasks_auto.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        gov = d["gov"]
        if gov in SKIP: continue
        code, reg_name, prom, eff = GOV_META[gov]
        reg_type = "행정기구설치규칙"
        if d.get("reg"):  # 전결규칙 등 별도 출처
            reg_name, prom, eff = d["reg"]["name"], d["reg"]["promulgated"], d["reg"]["effective"]
            reg_type = d["reg"]["type"]
        gtype = GOV_TYPE.get(gov, "gun" if gov.endswith("군") else "si")
        print(f"\n-- ── {gov} ({sum(len(s['tasks']) for s in d['sections'])}건) ──")
        print(f"INSERT OR IGNORE INTO govs (code,name,gov_type,sido) VALUES ('{code}','{gov}','{gtype}','전남광주통합특별시');")
        print(f"INSERT OR REPLACE INTO regulations VALUES ('{d['mst']}','{code}','{reg_type}','{esc(reg_name)}','{prom}','{eff}','{VERIFIED}',0);")
        for s in d["sections"]:
            art = s["article"].split(" ")[0]  # '제13조 별표7' → 제13조 (별표 출처는 주석)
            annex_note = s["article"][len(art):].strip()
            if annex_note: print(f"-- {gov} {art} → {annex_note} ({s['article_title']})")
            scope = tuple(s["scope_cond"]) if s.get("scope_cond") else SECTION_SCOPE.get((gov, s["article"]))
            for t in s["tasks"]:
                cf = t.get("citizen_facing", 0)
                std = STD_MAP.get((code, t["no"]))
                std_sql = f"'{std}'" if std else "NULL"
                print(f"INSERT INTO tasks (gov_code,mst,article,ho,name,name_norm,category,citizen_facing,std_id) "
                      f"VALUES ('{code}','{d['mst']}','{art}',{t['no']},'{esc(t['task'])}','{esc(norm(t['task']))}',"
                      f"'',{cf},{std_sql});")
                conds = []
                if t.get("condition"):
                    conds.append(classify_condition(t["condition"]))
                if scope:
                    conds.append(scope)
                for ctype, cval in conds:
                    print(f"INSERT INTO task_conditions VALUES (last_insert_rowid(),'{ctype}','{esc(cval)}');")

if __name__ == "__main__":
    main()

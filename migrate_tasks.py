#!/usr/bin/env python3
"""구조화 JSON(gwangsan/seogu_dong_tasks) → D1 INSERT SQL 변환
usage: python migrate_tasks.py gwangsan_dong_tasks_v0.1.json gwangsan 2124277 > tasks_gwangsan.sql
       npx wrangler d1 execute minwon --remote --file=tasks_gwangsan.sql

조건 분류:
  - '농촌동'/'도시동'            → dong_class
  - 동명 열거 ("유덕, 서창동에 한함") → unit_list (동명 정규화: 괄호 주소 제거, '동' 접미 보정)
  - 그 외 서술형 ("농지소재지 동에 한함") → free
"""
import json, re, sys

def norm(s): return re.sub(r"\s+", "", s)

def esc(s): return s.replace("'", "''")

# 표준 민원 매핑 (std_minwon.id) — schema_v0.3 수기 시드 기준. 정부24 API 적재 후 확장.
STD_MAP = {
    ("gwangsan", 9): "man:jumin-deungbon",
    ("gwangsan", 25): "man:nongchwi",
    ("seogu", 26): "man:hwakjeong",
    ("seogu", 37): "man:nongchwi",
}

def classify_condition(cond):
    """(cond_type, cond_value) 반환"""
    if cond in ("농촌동", "도시동"):
        return "dong_class", cond
    body = cond.replace("에 한함", "").strip()
    tokens = [t.strip() for t in body.split(",")]
    # 괄호(주소 등) 제거 후 내부 공백이 남으면 동명 열거가 아닌 서술형 조건
    cleaned = [re.sub(r"\(.*?\)", "", t).strip() for t in tokens]
    if all(c and " " not in c for c in cleaned):
        dongs = [c if c.endswith("동") else c + "동" for c in cleaned]
        return "unit_list", json.dumps(dongs, ensure_ascii=False)
    return "free", cond

def main(path, gov_code, mst):
    data = json.load(open(path, encoding="utf-8"))
    art = data["basis"]["article"]
    for t in data["tasks"]:
        cf = 1 if t.get("citizen_facing") else 0
        std = STD_MAP.get((gov_code, t["no"]))
        std_sql = f"'{std}'" if std else "NULL"
        print(f"INSERT INTO tasks (gov_code,mst,article,ho,name,name_norm,category,citizen_facing,std_id) "
              f"VALUES ('{gov_code}','{mst}','{art}',{t['no']},'{esc(t['task'])}','{esc(norm(t['task']))}',"
              f"'{t.get('category','')}',{cf},{std_sql});")
        cond = t.get("condition")
        if cond:
            ctype, cval = classify_condition(cond)
            print(f"INSERT INTO task_conditions VALUES (last_insert_rowid(),'{ctype}','{esc(cval)}');")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])

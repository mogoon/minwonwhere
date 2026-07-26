#!/bin/bash
# 로컬 test.db 재구축 — DEPLOY.md의 D1 적재 순서와 동일하게 유지할 것
set -e
rm -f test.db
sqlite3 test.db < schema_v0.3.sql
sqlite3 test.db < evidence_seed_v0.1.sql
sqlite3 test.db < units_seed_v0.1.sql
sqlite3 test.db "DELETE FROM task_conditions; DELETE FROM tasks;"   # 스키마 샘플 제거
sqlite3 test.db < tasks_gwangsan.sql
sqlite3 test.db < tasks_seogu.sql
sqlite3 test.db < tasks_expansion_v0.2.sql   # 9개 시군구 확장(기계추출분)
sqlite3 test.db < govs_all_v0.1.sql          # 미보유 16곳 등록(직접확인 안내용)
sqlite3 test.db < tasks_national_v0.1.sql    # 전국 확장 33곳(기계추출분)
sqlite3 test.db < govs_national_v0.1.sql     # 미보유 전국 등록(직접확인 안내)
echo "test.db 구축 완료:"
sqlite3 test.db "SELECT 'tasks='||count(*) FROM tasks; SELECT 'conditions='||count(*) FROM task_conditions; SELECT 'evidence='||count(*) FROM evidence; SELECT 'units='||count(*) FROM units; SELECT 'std='||count(*) FROM std_minwon;"

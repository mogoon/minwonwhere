# 민원어디 v0.2 배포 런북

**상태(2026-07-11)**: 1~3단계 준비 완료 — D1 생성됨(id는 wrangler.toml에 기입됨), 로컬 릴리스 게이트 8/8 통과.
**남은 것은 4단계(원격 적재)와 5단계(deploy) 두 블록뿐.**

## 0. 준비물
- Cloudflare 계정 + wrangler 로그인 ✅
- (선택) 공공데이터포털 인증키 — "행정안전부_대한민국 공공서비스 정보" API 활용신청 → std_minwon 정식 적재용
- (선택) open.law.go.kr OC — crawl.py 전수 수집용

## 1. D1 생성 ✅ 완료
```bash
npx wrangler d1 create minwon    # → database_id는 wrangler.toml에 기입 완료
```

## 2. 로컬 릴리스 게이트 (배포 전 필수) ✅ 통과
```bash
./build_db.sh          # test.db 재구축 (D1 적재와 동일 순서)
node eval_local.mjs    # worker_v2.js 실기동 8케이스 — 전원 PASS여야 함
```
**1번(태극기·founding) 실패 시 릴리스 금지.** 데이터 파일을 고칠 때마다 재실행.

## 3. 데이터 파일 (적재 순서 고정)
1. `schema_v0.3.sql` — 스키마 + 최소 시드
2. `evidence_seed_v0.1.sql` — 실증 12건
3. `units_seed_v0.1.sql` — 광산 21동 + 서구 18동 (dong_class 잠정값)
4. 샘플 제거: `DELETE FROM task_conditions; DELETE FROM tasks;`
5. `tasks_gwangsan.sql` + `tasks_seogu.sql` — 위임사무 142건

## 4. 원격 D1 적재 ← **공개 결정 후 실행** (현재 원격은 142건/구버전 워커 — 검수 전 공개 금지)
```bash
npx wrangler d1 execute minwon --remote --file=tasks_expansion_v0.2.sql -y   # +560건 (7+2개 시군구)
npx wrangler deploy                                                          # 워커 매칭 개선 2건 반영
# 검증:
npx wrangler d1 execute minwon --remote --command="SELECT count(*) FROM tasks" -y   # → 702
```
처음부터 다시 세우는 경우 전체 순서: schema_v0.3 → evidence_seed → units_seed
→ `DELETE FROM task_conditions; DELETE FROM tasks;` → tasks_gwangsan → tasks_seogu → tasks_expansion_v0.2
※ 신규 지자체 추가 시: crawl.py → 구조화 JSON → `migrate_tasks.py <json> <gov_code> <mst>` → 동일 절차

## 5. Worker 배포 ← 배포 결정 후 실행
```bash
npx wrangler deploy    # wrangler.toml: main=worker_v2.js, D1 바인딩 기입 완료
```
→ `https://minwon-eodi.{account}.workers.dev/mcp`

## 6. 커넥터 연결 + 온라인 릴리스 게이트
- claude.ai: 설정 → 커넥터 → URL 직접 입력 / Claude Desktop: mcp-remote 브리지 (충전비교와 동일)
- eval_cases 6문항을 커넥터에서 실행해 expected 충족 확인 (로컬 게이트와 동일 기준)

## 7. 운영 루프
| 주기 | 작업 | 도구 |
|---|---|---|
| 주간 | 공포일 변경 감지 → change_log → stale 마킹 | crawl.py search (cron화 예정) |
| 주간 | 판정불가(fallback) 로그 리뷰 → evidence 후보 발굴 | Worker 로그 |
| 분기 | evidence expires_at 도래분 재확인 | SQL 쿼리 |
| 수시 | dong_class 잠정값 → 구청 공식확인(정보공개)으로 승격 | 수동 |

## 8. 다음 마일스톤
1. 정부24 공공서비스 API → std_minwon 정식 적재 (수기 5건 → 수천 건)
2. 나머지 25개 시군구: crawl.py → classify → 추출 → migrate
3. 웹챗 프런트 (단일 HTML + Worker 프록시 + Claude API)
4. 창구 직원용 정정 제보 폼 → evidence 수집 4번 채널 가동
5. jongno_forms.py — 사이트가 curl/requests에 셸 페이지만 반환(봇 차단 확인 2026-07-11) → 헤드리스 브라우저 필요

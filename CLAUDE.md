# CLAUDE.md

이 파일은 Claude Code가 이 리포에서 작업할 때 참고하는 안내서다.

## Project Overview

민원어디(minwon-eodi)는 읍·면·동 민원사무 가부를 근거 조문과 함께 판정하는 **MCP 서버**다. Cloudflare Workers + D1 위에서 **4단 판정**(법정 → 위임(조문·호 인용 + 동 조건) → 실증 → 판정불가 사유 안내)을 수행. 데이터는 law.go.kr 공개 규정(행정기구설치규칙·사무전결규칙·위임조례)에서 크롤·추출·마이그레이션한 **정적 원장**이며, 전국 228개 시군구 중 **97곳 커버**(위임사무 6,558건, 판정대상 cf=1 4,006건).

**창립 사례(태극기·founding)**: 창구 직원이 태극기 취급 여부를 몰라 민원 실패 → 1차 사용자는 주민 못지않게 창구 직원(신규·순환보직). 규정 밖 롱테일은 실증(evidence) 층 + 대안 창구 안내로 대응. 이 사례는 릴리스 게이트의 1번(`founding` 태그).

## Tech Stack

- Runtime: Cloudflare Workers (`worker_v2.js`, main; `worker.js`는 D1 없는 폴백)
- DB: Cloudflare D1 (SQLite 스키마 `schema_v0.3.sql`) — 로컬 검증용 `test.db`
- Extraction: Python 3 (`crawl_national.py`, `extract_national.py`, `annex_national.py`, `jeongyeol_national.py`, `rescan_national.py`, `migrate_national.py` 등)
- 로컬 릴리스 게이트: Node.js (`eval_local.mjs`) — worker_v2.js를 실기동(D1→SQLite 어댑터)해 검증
- 커버리지 시각화: 정적 HTML (`index.html`, GitHub Pages `https://mogoon.github.io/minwonwhere/`)

## Development Commands

```bash
# 로컬 test.db 재구축 (D1 적재와 동일 순서)
./build_db.sh

# 릴리스 게이트 — 20케이스 실기동 검증 (배포 전 필수, 실패 시 릴리스 금지)
node eval_local.mjs

# 커버리지 원장·지도 재생성 (test.db·rescan_state.json 등 조인)
python3 build_ledger.py

# 원격 D1 적재 (예시 — DEPLOY.md의 순서 준수)
npx wrangler d1 execute minwon --remote --file=tasks_expansion_v0.2.sql -y
npx wrangler d1 execute minwon --remote --command="SELECT count(*) FROM tasks" -y

# Worker 배포
npx wrangler deploy

# D1 생성 (초기 1회, 완료)
npx wrangler d1 create minwon
```

## Project Structure

- `worker_v2.js` — 현행 판정 엔진(D1 필수). 4단 판정, 동명 시군구 해소, 매칭 가드
- `worker.js` — v0.1 폴백(데이터 내장형, D1 없이도 즉시 배포)
- `wrangler.toml` — Workers/D1 바인딩(`main=worker_v2.js`), oauth well-known 라우트
- `schema_v0.3.sql`, `evidence_seed_v0.1.sql`, `units_seed_v0.1.sql`, `tasks_*.sql`, `govs_*.sql` — 스키마·시드·태스크 원장
- `crawl_national.py` / `extract_national.py` / `annex_national.py` / `jeongyeol_national.py` / `rescan_national.py` / `migrate_national.py` — 수집·추출·마이그레이션 파이프라인
- `registry_national.json`, `registry_v0.*.json` — 규정 레지스트리 (557건 규정, 226 시군구 + 세종·제주)
- `커버리지_원장.md`, `index.html` — 커버리지 상태 표·지도

## Key Documents

| 문서 | 담긴 내용 |
|---|---|
| `README.md` | MCP 도구·판정 원칙·전국 커버리지·데이터 소재 4유형·판정 엔진 상태·남은 작업 |
| `DEPLOY.md` | 배포 런북 — D1 적재 순서(schema → evidence → units → tasks_*) · 원격 적재 · 운영 루프 |
| `민원어디_프로젝트_정리.md` | 출발점(창립 사례)·조사 결과·4층 판정 모델·인프라·데이터 확장 파이프라인·산출물 파일 목록 |
| `커버리지_원장.md` | 시도별 전수 표(🟢보유 · 🟠미회수 · 🟡미추출 · ⬛내부훈령 · ⚪대기) — 자동 생성 |
| `delta_report_01_광산_서구.md` | 광산 vs 서구 델타 실사례 (카테고리형 vs 열거형 조건, 용어 정규화) |
| `광산구_동_분장사무_제60조.md` | 광산구 원문 정리 (사람이 읽는 용) |
| `광주전남_민원챗봇_계획.md` | M0-M4 마일스톤 계획서 |

## Domain / Data Model

- **4단 판정 모델**: ①baseline 법정사무(전국 공통, 규정 무관 즉답) → ②tasks 위임사무(조문·호 인용 + 동 조건 판정) → ③evidence 실증(규정 밖 현실) → ④fallback 판정불가(구청·정부24 + 대안 창구).
- **std_minwon**(표준 민원 사전): 정규화 기준축 + 수수료·처리기한·서식 링크. 정부24 공공서비스 API 정식 적재 대기.
- **데이터 소재 4유형**: 조문형(행정기구설치규칙 본문, 26곳) · 별표형(별표 XLSX/HWP, 15곳) · 전결규칙형(사무전결처리규칙 별표, 45곳+) · 내부훈령형(공개 자치법규 부재, 정보공개청구만 가능).
- **동 조건**: 카테고리형(광산구 "농촌동/도시동") vs 열거형(서구 "유덕동에 한함") — 스키마는 `condition` 자유문자 + 파생 `condition_dongs[]` 배열.
- **cf(citizen_facing)**: 판정 대상 플래그. cf=0이면 판정에서 제외(과소응답 방향=안전). Claude 배치 태깅으로 3,944건 애매 → 1,934건 승격(`cf_source=claude-batch`).
- **MCP 도구**: `check_availability(gov, task_query, dong?)` · `search_tasks(gov?, query)` · `get_coverage()`.

## Notes for Claude

- **판정 원칙(변경 금지)**: 근거 조문 없이 "가능" 답변 금지. 규정 부재 ≠ 미수행 — 불명 시 행정복지센터·시군구청·정부24 안내. 모든 답변에 기준 시행일 노출. 정적 판정 원칙(런타임 추론 없음).
- **릴리스 게이트 필수**: 데이터 파일 수정 시 `./build_db.sh && node eval_local.mjs`를 반드시 재실행. 20케이스(특히 founding=태극기) 실패 시 배포 금지.
- **D1 적재 순서 고정**(`DEPLOY.md` §3): schema_v0.3 → evidence_seed → units_seed → `DELETE FROM task_conditions; DELETE FROM tasks;` → tasks_gwangsan → tasks_seogu → tasks_expansion_v0.2. `build_db.sh` 순서를 원격에도 동일 적용.
- **law.go.kr DRF API**: OC 개별 발급, `type=JSON` 필수(JSON 형식만 활용신청됨). 공개 웹 경로(`ordinInfoR.do?ordinSeq=<MST>` + `flDownload.do?flSeq=`)는 인증 불필요 → OC 없어도 수집 가능.
- **명칭 함정**(전수 조사에서 확인): "설치 **규칙**"(울산) vs "행정기구 및 정원 **조례**"(세종), 의회·교육청 동명 규칙, 폐지 구법 혼입 — `migrate_national.py`가 (지자체, 유형)별 최신 공포일 1건으로 선별. **이 규칙을 우회하지 말 것.**
- **`worker_v2.js`가 기본**: D1 없이 급히 올릴 때만 `wrangler.toml`의 `main`을 `worker.js`로 변경.
- **동명 시군구 해소**: govs.sido + "서울 마포구" 공백형 / sido 파라미터 / 모호 시 후보 나열. 매칭 가드(minScore 6, 복합어 동의어 예: "농지대장 등본" ≠ 주민등록 등본).
- **개인정보 없음**: 사용자 발화만 넘어옴, 저장 없음. 로그에도 발화 저장 금지(운영 루프에서 판정불가 로그 리뷰 시).
- **내부훈령 확정**(⬛): 21곳은 공개 자치법규에 읍면동 사무가 실제로 부재. 자동 회수 경로 소진 상태 → 정보공개청구 대상. `커버리지_원장.md` 참조.
- **미보유 govs도 빈손 응답 없음**: 법정사무 즉답 + 오인사무/실증 안내 + "공개 규정 부재 → 행정복지센터·시군구청 직접 확인" 사유 안내(전남광주 16곳 적용).
- **개정 감시**: `watch_amendments.py` 주 1회. OC IP 검증 필요 → 고정 IP에서 실행.
- 관련 프로젝트: fleet (`/Users/mogoon/workspace/fleet`) — 동일한 Cloudflare Workers 스택 참고 대상.

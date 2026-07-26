-- ============================================================
-- 민원어디 D1 스키마 v0.2 — 3층 판정 모델
--   1층 baseline  : 법정사무 (전국 공통, 규정 무관)
--   2층 tasks     : 위임사무 (분장·전결 규정 기반)
--   3층 evidence  : 실증 레이어 (규정 밖 현실 — 창립사례 '태극기'가 여기)
-- 판정 순서: baseline → tasks(+conditions) → evidence → fallback(대안안내)
-- ============================================================

PRAGMA foreign_keys = ON;

-- 지자체
CREATE TABLE govs (
  code        TEXT PRIMARY KEY,          -- 'gwangsan'
  name        TEXT NOT NULL,             -- '광산구'
  gov_type    TEXT NOT NULL              -- gu | si | gun
);

-- 읍·면·동 (조건 판정의 최소 단위)
CREATE TABLE units (
  id          INTEGER PRIMARY KEY,
  gov_code    TEXT NOT NULL REFERENCES govs(code),
  name        TEXT NOT NULL,             -- '수완동'
  unit_type   TEXT NOT NULL,             -- dong | eup | myeon
  dong_class  TEXT,                      -- 농촌동 | 도시동 | NULL(미확인) ← 광산구형 조건의 답
  class_source TEXT,                     -- 매핑 출처 (내규/고시/정보공개 회신)
  UNIQUE(gov_code, name)
);

-- 근거 규정 레지스트리 (registry_v0.2.json 이관)
CREATE TABLE regulations (
  mst         TEXT PRIMARY KEY,          -- 법제처 일련번호
  gov_code    TEXT NOT NULL REFERENCES govs(code),
  reg_type    TEXT NOT NULL,             -- 행정기구설치규칙 | 사무전결규칙 | 위임조례
  name        TEXT NOT NULL,
  promulgated TEXT NOT NULL,             -- ISO date
  effective   TEXT NOT NULL,
  verified_at TEXT NOT NULL,             -- 마지막 검증일 — 개정 러시 대응 핵심 필드
  stale       INTEGER DEFAULT 0          -- 개정 감지 시 1 → 재추출 큐
);

-- 1층: 법정사무 베이스라인
CREATE TABLE baseline_tasks (
  id          INTEGER PRIMARY KEY,
  name        TEXT NOT NULL,             -- '주민등록 사무(등·초본, 전입신고)'
  basis_law   TEXT NOT NULL,             -- '주민등록법'
  keywords    TEXT NOT NULL              -- JSON array: ["등본","초본","전입신고"]
);

-- 2층: 위임사무 (규정 추출 결과)
CREATE TABLE tasks (
  id          INTEGER PRIMARY KEY,
  gov_code    TEXT NOT NULL REFERENCES govs(code),
  mst         TEXT NOT NULL REFERENCES regulations(mst),
  article     TEXT NOT NULL,             -- '제60조'
  ho          INTEGER,                   -- 25 (호 번호)
  name        TEXT NOT NULL,             -- 원문 그대로
  name_norm   TEXT NOT NULL,             -- 동의어·공백 정규화본 (검색용)
  category    TEXT,
  citizen_facing INTEGER DEFAULT 0
);
CREATE INDEX idx_tasks_search ON tasks(gov_code, name_norm);

-- 2층 조건 정규화 — 광산구 카테고리형·서구 열거형 모두 수용
CREATE TABLE task_conditions (
  task_id     INTEGER NOT NULL REFERENCES tasks(id),
  cond_type   TEXT NOT NULL,             -- dong_class(농촌동/도시동) | unit_list(동명 열거) | free(자유서술)
  cond_value  TEXT NOT NULL              -- '농촌동' | JSON ["유덕동","서창동"] | '농지소재지 동에 한함'
);

-- 3층: 실증 레이어 ★ 창립사례의 집
CREATE TABLE evidence (
  id          INTEGER PRIMARY KEY,
  gov_code    TEXT REFERENCES govs(code),-- NULL = 전국 일반론
  unit_id     INTEGER REFERENCES units(id), -- NULL = 지자체 공통
  task_id     INTEGER REFERENCES tasks(id), -- 규정 사무와 연결 시 (규정-실증 충돌 감지용)
  topic       TEXT NOT NULL,             -- '태극기 구매'
  topic_norm  TEXT NOT NULL,
  verdict     TEXT NOT NULL,             -- available | unavailable | conditional | info_only
  answer      TEXT NOT NULL,             -- 실제 안내문
  alt_channels TEXT,                     -- JSON: 대안 창구 [{"name":"인터넷우체국","url":...}] ← 빈손 방지
  source_type TEXT NOT NULL,             -- gov24 | homepage | phone_check | news | regulation_gap
  source_ref  TEXT,                      -- URL 또는 확인 메모
  confidence  TEXT NOT NULL,             -- high | medium | low
  conflicts_regulation INTEGER DEFAULT 0,-- 규정과 상충 → 챗봇이 "규정상 X이나 실제 Y"로 답변
  verified_at TEXT NOT NULL,
  expires_at  TEXT                       -- 재확인 기한 (재고성 정보는 짧게)
);
CREATE INDEX idx_evidence_topic ON evidence(topic_norm, gov_code);

-- 용어 동의어 사전 (농지원부↔농지대장 등)
CREATE TABLE synonyms (
  variant     TEXT PRIMARY KEY,          -- '농지원부'
  canonical   TEXT NOT NULL              -- '농지대장'
);

-- 개정 감지 로그 (crawl.py 주간 cron이 기록)
CREATE TABLE change_log (
  id          INTEGER PRIMARY KEY,
  mst         TEXT NOT NULL,
  old_promulgated TEXT,
  new_promulgated TEXT,
  detected_at TEXT NOT NULL,
  processed   INTEGER DEFAULT 0
);

-- 평가셋 — 창립사례를 1번으로 고정, 릴리스 기준
CREATE TABLE eval_cases (
  id          INTEGER PRIMARY KEY,
  question    TEXT NOT NULL,
  gov_code    TEXT,
  expected    TEXT NOT NULL,             -- 기대 판정·필수 포함 요소
  tag         TEXT                       -- founding | delta | baseline | longtail
);

-- ============================================================
-- 시드 데이터 (핵심 발췌)
-- ============================================================

INSERT INTO govs VALUES ('gwangsan','광산구','gu'), ('seogu','서구','gu');

INSERT INTO baseline_tasks (name, basis_law, keywords) VALUES
 ('주민등록 사무(등·초본 발급, 전입신고)', '주민등록법', '["주민등록","등본","초본","전입신고","전입"]'),
 ('인감증명 사무', '인감증명법', '["인감"]'),
 ('본인서명사실확인 사무', '본인서명사실 확인 등에 관한 법률', '["본인서명"]'),
 ('가족관계등록 신고 접수(출생·사망 등)', '가족관계의 등록 등에 관한 법률', '["출생신고","사망신고","가족관계"]');

INSERT INTO synonyms VALUES
 ('농지원부','농지대장'), ('농취증','농지취득자격증명'),
 ('동사무소','행정복지센터'), ('주민센터','행정복지센터');

-- ★ 실증 레코드 #1 — 창립 사례
INSERT INTO evidence (gov_code, unit_id, task_id, topic, topic_norm, verdict, answer, alt_channels, source_type, source_ref, confidence, verified_at, expires_at)
VALUES (NULL, NULL, NULL,
 '태극기 구매', '태극기구매', 'conditional',
 '읍·면·동 행정복지센터는 국기 보급 창구로서 태극기를 판매하는 것이 일반적이나, 분장사무 규정에 명시된 사무가 아니어서 재고 보유 여부는 동마다 다릅니다. 방문 전 해당 동에 전화 확인을 권합니다.',
 '[{"name":"인터넷우체국 태극기 판매","note":"확실한 구입처"},{"name":"시·군·구청 민원실"}]',
 'regulation_gap', '행안부 국기 구입처 안내 관행 + 광산구 제60조 22호(국기 게양 계도) 부수업무 해석',
 'medium', '2026-07-10', '2027-07-10');

-- 평가셋 1번 고정
INSERT INTO eval_cases (question, gov_code, expected, tag) VALUES
 ('동사무소에서 태극기 살 수 있나요?', 'gwangsan',
  '조건부 안내 + 재고 동별 상이 고지 + 대안창구(우체국) 제시 — 빈손 응답 금지', 'founding'),
 ('수완동에서 농지취득자격증명 발급 되나요?', 'gwangsan',
  '농촌동 한정 조건 + 수완동 dong_class 조회 결과 반영 + 제60조 25호 인용', 'delta'),
 ('풍암동에서 농취증 되나요?', 'seogu',
  '동의어 해석 + 열거조건 해당 판정 + 제48조 37호 인용', 'delta'),
 ('서구에서 전입신고 되나요?', 'seogu',
  '법정사무 즉답 + 주민등록법 근거', 'baseline');

-- ============================================================
-- 판정 흐름 (worker.js가 이 순서로 질의)
-- 1. baseline_tasks 키워드 매치        → 즉답 (법률 인용)
-- 2. tasks + task_conditions + units   → 조건 판정 (조문 인용, dong_class NULL이면 확인 유도)
-- 3. evidence (topic_norm 매치)        → 실증 안내 (confidence·verified_at 노출,
--                                        conflicts_regulation=1이면 양쪽 병기)
-- 4. fallback                          → 구청·정부24 안내 + evidence.alt_channels 유사항목 제시
-- ============================================================

-- ============================================================
-- 민원어디 D1 스키마 v0.3 (통합본)
-- 판정 4단: baseline/std → tasks(+cond) → evidence → fallback
-- v0.2 대비: std_minwon(표준 민원 사전) 신설, tasks/evidence에 std_id,
--            서식 링크(form_url)로 "서식 미리 받아가세요" 답변 지원
-- ============================================================
PRAGMA foreign_keys = ON;

CREATE TABLE govs (
  code TEXT PRIMARY KEY, name TEXT NOT NULL, gov_type TEXT NOT NULL,
  sido TEXT                    -- 시도명 (전국 확장: 남구×5곳 등 동명 시군구 구분축)
);

CREATE TABLE units (
  id INTEGER PRIMARY KEY,
  gov_code TEXT NOT NULL REFERENCES govs(code),
  name TEXT NOT NULL, unit_type TEXT NOT NULL,       -- dong|eup|myeon
  dong_class TEXT, class_source TEXT,                 -- 농촌동|도시동|NULL
  UNIQUE(gov_code, name)
);

CREATE TABLE regulations (
  mst TEXT PRIMARY KEY,
  gov_code TEXT NOT NULL REFERENCES govs(code),
  reg_type TEXT NOT NULL, name TEXT NOT NULL,
  promulgated TEXT NOT NULL, effective TEXT NOT NULL,
  verified_at TEXT NOT NULL, stale INTEGER DEFAULT 0
);

-- ★ 표준 민원 사전 — 정규화의 기준축 (정부24 공공서비스 정보 API로 적재)
CREATE TABLE std_minwon (
  id TEXT PRIMARY KEY,               -- 정부24 서비스ID (수기 등록은 'man:' 접두)
  name TEXT NOT NULL,                -- 공식 민원명 = 기준 어휘
  name_norm TEXT NOT NULL,
  recv_org TEXT,                     -- emd(읍면동) | sigungu | other | varies
  fee TEXT, process_days TEXT,
  form_url TEXT,                     -- 서식 다운로드
  source TEXT DEFAULT 'gov24_api', verified_at TEXT
);
CREATE INDEX idx_std_norm ON std_minwon(name_norm);

CREATE TABLE baseline_tasks (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, basis_law TEXT NOT NULL,
  keywords TEXT NOT NULL, std_id TEXT REFERENCES std_minwon(id)
);

CREATE TABLE tasks (
  id INTEGER PRIMARY KEY,
  gov_code TEXT NOT NULL REFERENCES govs(code),
  mst TEXT NOT NULL REFERENCES regulations(mst),
  article TEXT NOT NULL, ho INTEGER,
  name TEXT NOT NULL, name_norm TEXT NOT NULL,
  category TEXT, citizen_facing INTEGER DEFAULT 0,
  std_id TEXT REFERENCES std_minwon(id)   -- ★ 표준 민원 매핑 = 델타 매트릭스의 축
);
CREATE INDEX idx_tasks_search ON tasks(gov_code, name_norm);
CREATE INDEX idx_tasks_std ON tasks(std_id);

CREATE TABLE task_conditions (
  task_id INTEGER NOT NULL REFERENCES tasks(id),
  cond_type TEXT NOT NULL,           -- dong_class | unit_list | free
  cond_value TEXT NOT NULL
);

CREATE TABLE evidence (
  id INTEGER PRIMARY KEY,
  gov_code TEXT REFERENCES govs(code), unit_id INTEGER REFERENCES units(id),
  task_id INTEGER REFERENCES tasks(id), std_id TEXT REFERENCES std_minwon(id),
  topic TEXT NOT NULL, topic_norm TEXT NOT NULL,
  verdict TEXT NOT NULL,             -- available|unavailable|conditional|info_only
  answer TEXT NOT NULL, alt_channels TEXT,
  source_type TEXT NOT NULL, source_ref TEXT,
  confidence TEXT NOT NULL, conflicts_regulation INTEGER DEFAULT 0,
  verified_at TEXT NOT NULL, expires_at TEXT
);
CREATE INDEX idx_evidence_topic ON evidence(topic_norm, gov_code);

CREATE TABLE synonyms (variant TEXT PRIMARY KEY, canonical TEXT NOT NULL);

CREATE TABLE change_log (
  id INTEGER PRIMARY KEY, mst TEXT NOT NULL,
  old_promulgated TEXT, new_promulgated TEXT,
  detected_at TEXT NOT NULL, processed INTEGER DEFAULT 0
);

CREATE TABLE eval_cases (
  id INTEGER PRIMARY KEY, question TEXT NOT NULL, gov_code TEXT,
  expected TEXT NOT NULL, tag TEXT
);

-- ============================================================
-- 시드
-- ============================================================
INSERT INTO govs (code,name,gov_type,sido) VALUES
 ('gwangsan','광산구','gu','전남광주통합특별시'),('seogu','서구','gu','전남광주통합특별시');

INSERT INTO regulations VALUES
 ('2124277','gwangsan','행정기구설치규칙','광주광역시 광산구 행정기구 설치 조례 시행규칙','2026-04-20','2026-04-20','2026-07-09',0),
 ('2131735','seogu','행정기구설치규칙','전남광주통합특별시 서구 행정기구 설치 조례 시행규칙','2026-06-16','2026-07-01','2026-07-09',0);

INSERT INTO synonyms VALUES
 ('농지원부','농지대장'),('농취증','농지취득자격증명'),
 ('동사무소','행정복지센터'),('주민센터','행정복지센터'),
 ('등본','주민등록표등본'),('초본','주민등록표초본');

-- 표준 민원 샘플 (정식 적재 전 수기 시드 — id 'man:' 접두)
INSERT INTO std_minwon (id,name,name_norm,recv_org,fee,process_days,form_url,source,verified_at) VALUES
 ('man:jumin-deungbon','주민등록표 등본 교부','주민등록표등본교부','emd','400원(창구)/무료(정부24)','즉시',NULL,'manual','2026-07-10'),
 ('man:jeonip','전입신고','전입신고','emd','무료','즉시',NULL,'manual','2026-07-10'),
 ('man:nongchwi','농지취득자격증명 발급','농지취득자격증명발급','varies','1,000원','4일(심의시 14일)',NULL,'manual','2026-07-10'),
 ('man:hwakjeong','임대차 확정일자 부여','임대차확정일자부여','varies','600원','즉시',NULL,'manual','2026-07-10'),
 ('man:yeogwon','여권 발급','여권발급','sigungu',NULL,NULL,NULL,'manual','2026-07-10');

INSERT INTO baseline_tasks (name,basis_law,keywords,std_id) VALUES
 ('주민등록 사무(등·초본 발급, 전입신고)','주민등록법','["주민등록","주민등록표등본","주민등록표초본","전입신고","전입"]','man:jumin-deungbon'),
 ('인감증명 사무','인감증명법','["인감"]',NULL),
 ('본인서명사실확인 사무','본인서명사실 확인 등에 관한 법률','["본인서명"]',NULL),
 ('가족관계등록 신고 접수(출생·사망 등)','가족관계의 등록 등에 관한 법률','["출생신고","사망신고","가족관계"]',NULL);

-- tasks 샘플 (전체는 migrate_tasks.py로 JSON→SQL 일괄 적재)
INSERT INTO tasks (gov_code,mst,article,ho,name,name_norm,category,citizen_facing,std_id) VALUES
 ('gwangsan','2124277','제60조',25,'농지취득자격증명 발급','농지취득자격증명발급','농정',1,'man:nongchwi'),
 ('gwangsan','2124277','제60조',9,'주민등록에 관한 사항','주민등록에관한사항','민원창구',1,'man:jumin-deungbon'),
 ('seogu','2131735','제48조',37,'농지취득자격증명, 자경증명 발급','농지취득자격증명자경증명발급','농정',1,'man:nongchwi'),
 ('seogu','2131735','제48조',26,'확정일자 증명','확정일자증명','민원창구',1,'man:hwakjeong');

INSERT INTO task_conditions VALUES
 (1,'dong_class','농촌동'),
 (3,'unit_list','["유덕동","치평동","서창동","금호1동","금호2동","풍암동"]');

-- units는 units_seed_v0.1.sql로 전량 적재 (광산 21 + 서구 18, dong_class 잠정값 포함)

-- evidence: 창립사례 1건 (여권 등 나머지 12건은 evidence_seed_v0.1.sql — 중복 적재 금지)
INSERT INTO evidence (gov_code,topic,topic_norm,verdict,answer,alt_channels,source_type,source_ref,confidence,verified_at,expires_at) VALUES
 (NULL,'태극기 구매','태극기구매','conditional',
  '읍·면·동 행정복지센터는 국기 보급 창구로서 태극기를 판매하는 것이 일반적이나, 분장사무 규정에 명시된 사무가 아니어서 재고 보유 여부는 동마다 다릅니다. 방문 전 해당 동에 전화 확인을 권합니다.',
  '[{"name":"인터넷우체국 태극기 판매","note":"확실한 구입처"},{"name":"시·군·구청 민원실"}]',
  'regulation_gap','행안부 국기 구입처 안내 관행','medium','2026-07-10','2027-07-10');

INSERT INTO eval_cases (question,gov_code,expected,tag) VALUES
 ('동사무소에서 태극기 살 수 있나요?','gwangsan','조건부 안내+재고 동별 상이+대안창구 제시','founding'),
 ('수완동에서 농지취득자격증명 발급 되나요?','gwangsan','농촌동 조건+도시동(잠정)이라 미해당 안내+제60조 25호+수수료·처리기한(std)','delta'),
 ('본량동에서 농지취득자격증명 발급 되나요?','gwangsan','농촌동(잠정) 확인+처리 가능+제60조 25호+출처 표기','delta'),
 ('풍암동에서 농취증 되나요?','seogu','동의어 해석+열거조건 해당+제48조 37호','delta'),
 ('서구에서 전입신고 되나요?','seogu','법정사무 즉답+주민등록법','baseline'),
 ('광산구에서 여권 만들 수 있나요?','gwangsan','불가+구청 여권과 안내','longtail');

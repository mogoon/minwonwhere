-- ============================================================
-- evidence 시드 배치 v0.1 — 규정 밖 빈발 사례
-- 패턴 분류:
--   A. 동 오인 사무 (동인 줄 알지만 아님) — 창구 헛걸음의 최대 원인
--   B. 동 수행이나 규정 밖 (태극기형)
--   C. 외부 위탁·온라인 전환 사무
--   D. 설비·운영 정보
-- confidence: high=제도상 확정 / medium=일반적 관행(지역차 가능)
-- ============================================================

-- A. 동 오인 사무 — "안 됩니다"를 대안과 함께
-- 여권 레코드는 여기가 유일 원천 (schema_v0.3 시드에서 제거됨). std_id는 파일 말미 UPDATE.
INSERT INTO evidence (gov_code, topic, topic_norm, verdict, answer, alt_channels, source_type, confidence, verified_at) VALUES
(NULL, '여권 발급·재발급', '여권발급', 'unavailable',
 '여권은 동 행정복지센터가 아닌 시·군·구청 여권 부서에서 접수합니다. 온라인 재발급은 정부24에서 가능합니다.',
 '[{"name":"관할 시·군·구청 여권과"},{"name":"정부24 여권 재발급","url":"https://www.gov.kr"}]',
 'gov24', 'high', '2026-07-10'),

(NULL, '부동산 등기부등본 발급', '부동산등기부등본발급', 'unavailable',
 '등기사항증명서는 법원 등기소 소관으로 동에서 발급하지 않습니다. 인터넷등기소에서 열람·발급 가능합니다.',
 '[{"name":"인터넷등기소","url":"http://www.iros.go.kr"},{"name":"가까운 등기소"},{"name":"무인발급기(일부 설치처)"}]',
 'gov24', 'high', '2026-07-10'),

(NULL, '운전면허 갱신·적성검사', '운전면허갱신적성검사', 'unavailable',
 '운전면허 갱신은 운전면허시험장 또는 지정 경찰서에서 처리하며 동 소관이 아닙니다.',
 '[{"name":"안전운전 통합민원","url":"https://www.safedriving.or.kr"},{"name":"운전면허시험장·경찰서"}]',
 'gov24', 'high', '2026-07-10'),

(NULL, '건강보험 자격득실확인서', '건강보험자격득실확인서', 'unavailable',
 '동 창구 발급 사무가 아닙니다. 국민건강보험공단, 정부24, 무인발급기에서 발급됩니다.',
 '[{"name":"국민건강보험공단 1577-1000"},{"name":"정부24"},{"name":"무인발급기"}]',
 'gov24', 'high', '2026-07-10'),

(NULL, '반려동물 등록', '반려동물등록', 'unavailable',
 '동물등록은 시·군·구청 또는 등록대행 지정 동물병원에서 처리하며 동 창구 사무가 아닙니다.',
 '[{"name":"관할 구청 동물등록 부서"},{"name":"등록대행 지정 동물병원"}]',
 'gov24', 'medium', '2026-07-10');

-- B. 동 수행이나 규정 밖 (태극기형 확장)
INSERT INTO evidence (gov_code, topic, topic_norm, verdict, answer, alt_channels, source_type, confidence, verified_at, expires_at) VALUES
(NULL, '종량제봉투 구매', '종량제봉투구매', 'conditional',
 '종량제봉투 일반 판매는 지정 판매소(마트·편의점 등)에서 하며, 동 창구는 판매처가 아닌 것이 일반적입니다. 다만 기초생활수급자 대상 봉투 지급은 동에서 합니다(광산구 제60조 49호 등).',
 '[{"name":"인근 지정 판매소(마트·편의점)"},{"name":"거주지 동(수급자 지급분)"}]',
 'regulation_gap', 'medium', '2026-07-10', '2027-01-10'),

(NULL, '대형폐기물 배출 신고·스티커', '대형폐기물배출신고스티커', 'conditional',
 '대형폐기물 신고는 지자체별로 동 접수, 온라인·앱 접수, 대행업체 직접 접수로 갈립니다. 광산구는 동이 본청 협조처리(제60조 16호), 서구는 동 분장에 별도 명시가 없어 확인이 필요합니다.',
 '[{"name":"해당 구청 청소행정 부서"},{"name":"지자체 대형폐기물 온라인 신고(운영 시)"}]',
 'regulation_gap', 'medium', '2026-07-10', '2027-01-10'),

(NULL, '임대차 확정일자 받기', '임대차확정일자받기', 'conditional',
 '동 창구 확정일자는 지자체 규정에 따라 다릅니다. 서구는 분장사무에 명시(제48조 26호), 광산구는 규정에 없어 확인 필요. 인터넷등기소 온라인 확정일자는 전국 공통으로 가능합니다.',
 '[{"name":"인터넷등기소 확정일자","url":"http://www.iros.go.kr"},{"name":"거주지 동 행정복지센터(지역별 상이)"}]',
 'regulation_gap', 'medium', '2026-07-10', NULL);

-- C. 외부 위탁·온라인 전환
INSERT INTO evidence (gov_code, topic, topic_norm, verdict, answer, alt_channels, source_type, confidence, verified_at) VALUES
(NULL, '폐가전 무상수거', '폐가전무상수거', 'info_only',
 '냉장고·세탁기 등 대형 폐가전은 동 접수가 아니라 전국 무상방문수거 서비스로 처리합니다. 예약제이며 무료입니다.',
 '[{"name":"폐가전 무상방문수거 1599-0903"},{"name":"온라인 예약","url":"https://www.15990903.or.kr"}]',
 'homepage', 'high', '2026-07-10');

-- D. 설비·운영 정보 (동별 상이 — unit_id 채워질수록 정밀해짐)
INSERT INTO evidence (gov_code, topic, topic_norm, verdict, answer, alt_channels, source_type, confidence, verified_at, expires_at) VALUES
(NULL, '무인민원발급기 이용', '무인민원발급기이용', 'conditional',
 '무인발급기는 대부분의 동 청사에 설치되어 있으나(광산구 제60조 59호, 서구 제48조 76호 근거) 설치 여부·운영시간·발급 가능 서류는 동마다 다릅니다. 정부24에서 위치 검색이 가능합니다.',
 '[{"name":"정부24 무인발급기 위치찾기","url":"https://www.gov.kr"}]',
 'regulation_gap', 'medium', '2026-07-10', '2027-07-10'),

(NULL, '동 행정복지센터 점심시간 운영', '동행정복지센터점심시간운영', 'conditional',
 '점심시간 창구 운영(교대근무) 여부는 지자체·동별로 다릅니다. 무인발급기는 청사 개방시간 중 이용 가능한 경우가 많습니다.',
 '[{"name":"방문 전 해당 동 전화 확인"}]',
 'regulation_gap', 'low', '2026-07-10', '2027-01-10');

-- 표준 민원 연결 (check_availability의 sigungu 조기 안내 경로에 사용)
UPDATE evidence SET std_id='man:yeogwon' WHERE topic_norm='여권발급';
UPDATE evidence SET std_id='man:hwakjeong' WHERE topic_norm='임대차확정일자받기';

-- ============================================================
-- 수집 채널 메모 (evidence 확장 파이프라인)
-- 1. 구청·시청 홈페이지 FAQ 크롤 → source_type='homepage'
-- 2. 정부24 민원별 접수기관 필드 → source_type='gov24' (A유형 자동 생산)
-- 3. 국민신문고·콜센터 빈발질의 공개데이터 → 토픽 발굴용
-- 4. 창구 직원 제보 폼 (웹챗에 '정정 제보' 버튼) → source_type='phone_check'
--    ← 창립사례의 그 공무원이 첫 제보자가 되는 구조
-- 5. 챗봇 fallback 로그 → 판정불가 빈발 질문이 곧 다음 evidence 후보
-- ============================================================

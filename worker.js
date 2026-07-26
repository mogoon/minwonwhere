/**
 * 민원어디 MCP — 읍·면·동 민원사무 가부 판정 MCP 서버
 * 전남광주통합특별시 시군구 대상 (현재 데이터: 광산구, 서구)
 *
 * Cloudflare Workers · MCP streamable HTTP (POST /mcp)
 * 판정 3단 원칙: ①법정사무(베이스라인) → ②위임사무(델타, 근거인용) → ③불명(구청 안내)
 */

// ─────────────────────────────────────────────
// 데이터 (추후 R2/D1로 이전, 현재는 내장)
// ─────────────────────────────────────────────

const REGISTRY = {
  광산구: { name: "광주광역시 광산구 행정기구 설치 조례 시행규칙", article: "제60조", mst: "2124277", effective: "2026-04-20", verified: "2026-07-09" },
  서구:   { name: "전남광주통합특별시 서구 행정기구 설치 조례 시행규칙", article: "제48조", mst: "2131735", effective: "2026-07-01", verified: "2026-07-09" },
};

const COVERAGE_NOTE =
  "현재 분장사무 데이터 보유: 광산구(59개 호), 서구(83개 호). " +
  "나머지 25개 시군구는 레지스트리(규정 메타)만 확보 상태. " +
  "통합특별시 출범(2026-07-01) 직후 개정 러시 중이므로 답변의 기준시행일을 반드시 확인할 것.";

// t: 사무명, c: 카테고리, cond: 조건, cf: 주민대면
const TASKS = {
  광산구: [
    {no:9,  t:"주민등록에 관한 사항", c:"민원창구", cf:1},
    {no:10, t:"인감 및 제증명 발급", c:"민원창구", cf:1},
    {no:11, t:"주민등록 과태료 부과 고지", c:"민원창구", cf:1},
    {no:14, t:"학령 아동조사 및 취학사무(유예승인, 통지서 교부)", c:"교육", cf:1},
    {no:15, t:"방역소독", c:"보건환경", cond:"농촌동"},
    {no:16, t:"불법 대형폐기물 처리(본청 협조처리)", c:"환경청소", cf:1},
    {no:18, t:"민방위업무 및 민방위훈련", c:"병무민방위", cf:1},
    {no:19, t:"지역실업자 직업훈련 신청", c:"고용", cf:1},
    {no:23, t:"자경증명 확인신청 및 발급", c:"농정", cond:"농촌동", cf:1},
    {no:24, t:"농지대장 작성 비치 및 등본 열람 교부", c:"농정", cf:1},
    {no:25, t:"농지취득자격증명 발급", c:"농정", cond:"농촌동", cf:1},
    {no:27, t:"농어업 재해발생 신고 및 조사", c:"농정", cond:"농지소재지 동에 한함", cf:1},
    {no:29, t:"농어민 자녀 학자금 지원", c:"농정", cond:"농촌동", cf:1},
    {no:30, t:"공공비축미 매입", c:"농정", cond:"농촌동", cf:1},
    {no:33, t:"거주자 우선 주차제 신청", c:"교통", cond:"도시동", cf:1},
    {no:40, t:"불법광고물 정비 및 주민참여형 수거보상제 운영", c:"환경청소", cf:1},
    {no:41, t:"매·화장 신고", c:"민원창구", cf:1},
    {no:42, t:"통합조사대상자 초기상담, 조사요청", c:"복지", cf:1},
    {no:44, t:"복지대상자 사례관리(상담, 대상선정)", c:"복지", cf:1},
    {no:46, t:"사회복지서비스대상자 신청, 조사, 결정요청", c:"복지", cf:1},
    {no:47, t:"국민기초생활보장수급자 업무(신청 접수, 제증명 발급, 정부양곡신청 등)", c:"복지", cf:1},
    {no:48, t:"차상위계층 업무(신청 접수, 제증명 발급, 정부양곡신청 등)", c:"복지", cf:1},
    {no:49, t:"기초수급자 쓰레기 종량제봉투 지급", c:"복지", cf:1},
    {no:50, t:"여성 및 아동복지 업무", c:"복지", cf:1},
    {no:51, t:"노인 복지 업무(노인일자리·기초연금 접수, 경로당 지원)", c:"복지", cf:1},
    {no:52, t:"장애인 복지 업무(등록·복지카드·자동차표지 발급 등)", c:"복지", cf:1},
    {no:55, t:"지방세 제증명(납세증명서, 세목별과세증명서, 주택가격 확인서) 발급", c:"세무", cf:1},
    {no:56, t:"공립 작은도서관 운영", c:"문화", cf:1},
    {no:59, t:"무인민원발급기 관리", c:"민원창구", cf:1},
  ],
  서구: [
    {no:20, t:"구인구직 신청", c:"고용", cf:1},
    {no:21, t:"고용촉진훈련 신청", c:"고용", cf:1},
    {no:25, t:"주민등록 및 가족관계등록", c:"민원창구", cf:1},
    {no:26, t:"확정일자 증명", c:"민원창구", cf:1},
    {no:27, t:"1주택 수가구거주 전기요금 적용·가구분할 신고", c:"민원창구", cf:1},
    {no:28, t:"취학아동에 관한 사항", c:"교육", cf:1},
    {no:29, t:"인감 및 본인서명(전자서명 포함)", c:"민원창구", cf:1},
    {no:30, t:"팩스 및 우편민원 처리", c:"민원창구", cf:1},
    {no:31, t:"지방세 납세증명서 및 세목별 과세증명서 발급", c:"세무", cf:1},
    {no:33, t:"민방위 업무(과태료 부과 제외)", c:"병무민방위", cf:1},
    {no:36, t:"농지원부(농지대장)등본 열람교부", c:"농정", cf:1},
    {no:37, t:"농지취득자격증명, 자경증명 발급", c:"농정", cond:"유덕동, 치평동, 서창동, 금호1동, 금호2동, 풍암동에 한함", cf:1},
    {no:38, t:"실경작 확인 신청 및 발급", c:"농정", cond:"유덕동, 서창동에 한함", cf:1},
    {no:40, t:"농업재해발생신고", c:"농정", cf:1},
    {no:43, t:"농어민자녀 학자금지원", c:"농정", cond:"서창동에 한함", cf:1},
    {no:44, t:"공공비축미곡 수매", c:"농정", cond:"유덕동, 서창동에 한함", cf:1},
    {no:48, t:"생활보장업무 안내", c:"복지", cf:1},
    {no:49, t:"국민기초생활보장수급자 업무(신청 접수, 제증명 발급, 정부양곡신청 등)", c:"복지", cf:1},
    {no:50, t:"차상위계층 업무(신청 접수, 제증명 발급, 정부양곡신청 등)", c:"복지", cf:1},
    {no:51, t:"자활사업 업무(참여자 관리 등)", c:"복지", cf:1},
    {no:52, t:"노인복지 업무(노인일자리·기초연금 접수, 경로당 지원)", c:"복지", cf:1},
    {no:53, t:"장애인 복지 업무(자립자금 대여신청, 등록·복지카드·자동차표지 발급)", c:"복지", cf:1},
    {no:54, t:"여성 및 아동복지 업무", c:"복지", cf:1},
    {no:55, t:"사회보장급여 신청자 초기상담 및 접수", c:"복지", cf:1},
    {no:56, t:"사회서비스(바우처) 접수 및 전산등록", c:"복지", cf:1},
    {no:57, t:"기초수급자 쓰레기 종량제봉투 지급", c:"복지", cf:1},
    {no:65, t:"자연재난 피해신고 접수 및 처리", c:"안전재난", cf:1},
    {no:70, t:"공립 작은도서관 운영", c:"문화", cond:"양동, 화정4동, 금호2동, 동천동에 한함", cf:1},
    {no:76, t:"무인민원발급기 관리", c:"민원창구", cf:1},
    {no:83, t:"생활문화센터 운영·관리", c:"문화", cond:"치평동, 서창동에 한함", cf:1},
  ],
};

// 법정사무 베이스라인 — 규정 침묵과 무관하게 전국 읍면동 수행
const BASELINE = [
  { kw: ["주민등록", "등본", "초본", "전입신고", "전입"], name: "주민등록 사무(등·초본 발급, 전입신고 등)", basis: "주민등록법" },
  { kw: ["인감"], name: "인감증명 사무", basis: "인감증명법" },
  { kw: ["본인서명"], name: "본인서명사실확인 사무", basis: "본인서명사실 확인 등에 관한 법률" },
  { kw: ["출생신고", "사망신고", "가족관계"], name: "가족관계등록 신고 접수(출생·사망 등)", basis: "가족관계의 등록 등에 관한 법률" },
];

// 동의어 사전 — 지자체 간 용어 드리프트 흡수
const SYNONYM = {
  "농지원부": "농지대장", "농취증": "농지취득자격증명",
  "동사무소": "행정복지센터", "주민센터": "행정복지센터",
  "기초연금": "노인 기초연금", "수급자": "국민기초생활보장수급자",
};

// ─────────────────────────────────────────────
// 검색·판정 로직
// ─────────────────────────────────────────────

const norm = (s) => {
  let x = (s || "").replace(/\s+/g, "");
  for (const [k, v] of Object.entries(SYNONYM)) x = x.replaceAll(k.replace(/\s+/g,""), v.replace(/\s+/g,""));
  return x;
};

function searchTasks(gov, query) {
  const q = norm(query);
  const grams = [];
  for (let n = Math.min(q.length, 6); n >= 2; n--)
    for (let i = 0; i + n <= q.length; i++) grams.push(q.slice(i, i + n));
  const govs = gov ? [gov] : Object.keys(TASKS);
  const hits = [];
  for (const g of govs) {
    for (const task of TASKS[g] || []) {
      const t = norm(task.t + (task.c || ""));
      let score = 0;
      for (const gr of grams) if (t.includes(gr)) score = Math.max(score, gr.length);
      if (t.includes(q)) score = 100;
      if (score >= 2) hits.push({ gov: g, score, ...task });
    }
  }
  return hits.sort((a, b) => b.score - a.score).slice(0, 8);
}

function checkAvailability({ gov, task_query, dong }) {
  const q = norm(task_query);
  const lines = [];

  // ① 법정사무 베이스라인
  const base = BASELINE.find((b) => b.kw.some((k) => q.includes(norm(k))));
  if (base) {
    lines.push(`✅ 가능 (법정사무): ${base.name}`);
    lines.push(`근거: ${base.basis} — 전국 읍·면·동 공통 수행 사무로, 자치법규 기재 여부와 무관하게 처리됩니다.`);
    if (gov && REGISTRY[gov]) lines.push(`(${gov} 분장사무 규정에도 관련 조항 존재 시 함께 인용 가능)`);
    return lines.join("\n");
  }

  if (!gov || !TASKS[gov]) {
    return `해당 지자체(${gov || "미지정"})의 분장사무 데이터가 아직 없습니다. ${COVERAGE_NOTE}`;
  }

  // ② 위임사무 델타
  const hits = searchTasks(gov, task_query);
  const best = hits.find((h) => h.gov === gov);
  const reg = REGISTRY[gov];
  if (best && best.score >= 3) {
    const cite = `${reg.name} ${reg.article} 제${best.no}호 (시행 ${reg.effective}, 확인 ${reg.verified})`;
    if (best.cond) {
      lines.push(`⚠️ 조건부 가능: "${best.t}"`);
      lines.push(`조건: ${best.cond}`);
      if (dong) {
        const dn = norm(dong);
        if (norm(best.cond).includes(dn)) lines.push(`→ ${dong}: 조건에 해당, 처리 가능`);
        else if (/농촌동|도시동/.test(best.cond)) lines.push(`→ ${dong}의 유형(농촌동/도시동) 확인 필요 — 해당 동 또는 구청에 문의`);
        else lines.push(`→ ${dong}: 조건 미해당으로 보임 — 구청 소관 부서 확인 권장`);
      }
      lines.push(`근거: ${cite}`);
    } else {
      lines.push(`✅ 가능: "${best.t}"`);
      lines.push(`근거: ${cite}`);
    }
    return lines.join("\n");
  }

  // ③ 불명
  return [
    `❓ 판정 불가: "${task_query}"는 ${gov} 동 분장사무 규정에서 확인되지 않습니다.`,
    `규정 목록의 부재가 곧 미수행을 뜻하지는 않으나, 근거 없이 가능하다고 안내할 수 없습니다.`,
    `→ ${gov}청 민원실 또는 정부24(gov.kr)에서 해당 민원의 접수기관을 확인하세요.`,
    `검토한 근거: ${reg.name} ${reg.article} (시행 ${reg.effective})`,
  ].join("\n");
}

// ─────────────────────────────────────────────
// MCP 프로토콜 (streamable HTTP, JSON-RPC 2.0)
// ─────────────────────────────────────────────

const TOOL_DEFS = [
  {
    name: "check_availability",
    description: "특정 민원을 해당 시군구의 동(행정복지센터)에서 처리할 수 있는지 판정합니다. 법정사무→위임사무→불명 3단 판정, 근거 조문 인용 포함.",
    inputSchema: { type: "object", properties: {
      gov: { type: "string", description: "시군구명 (예: 광산구, 서구)" },
      task_query: { type: "string", description: "민원 내용 (예: 농지취득자격증명, 전입신고)" },
      dong: { type: "string", description: "동 이름 (선택, 조건부 사무 판정용)" },
    }, required: ["task_query"] },
  },
  {
    name: "search_tasks",
    description: "키워드로 동 분장사무를 검색합니다. gov 미지정 시 데이터 보유 전체 지자체에서 검색.",
    inputSchema: { type: "object", properties: {
      gov: { type: "string" }, query: { type: "string" },
    }, required: ["query"] },
  },
  {
    name: "get_coverage",
    description: "현재 데이터 커버리지와 각 규정의 기준 시행일을 반환합니다.",
    inputSchema: { type: "object", properties: {} },
  },
];

function callTool(name, args) {
  if (name === "check_availability") return checkAvailability(args || {});
  if (name === "search_tasks") {
    const hits = searchTasks(args?.gov, args?.query || "");
    if (!hits.length) return "검색 결과 없음";
    return hits.map((h) => {
      const r = REGISTRY[h.gov];
      return `[${h.gov}] ${h.t}${h.cond ? ` (조건: ${h.cond})` : ""} — ${r.article} 제${h.no}호`;
    }).join("\n");
  }
  if (name === "get_coverage") {
    const rows = Object.entries(REGISTRY).map(([g, r]) =>
      `${g}: ${r.name} ${r.article} · 시행 ${r.effective} · 사무 ${TASKS[g].length}건(주민대면 위주 발췌)`);
    return rows.join("\n") + "\n\n" + COVERAGE_NOTE;
  }
  throw new Error(`unknown tool: ${name}`);
}

function rpc(id, result) { return { jsonrpc: "2.0", id, result }; }
function rpcErr(id, code, message) { return { jsonrpc: "2.0", id, error: { code, message } }; }

async function handleMcp(request) {
  const body = await request.json();
  const msgs = Array.isArray(body) ? body : [body];
  const out = [];
  for (const m of msgs) {
    const { id, method, params } = m;
    if (method === "initialize") {
      out.push(rpc(id, {
        protocolVersion: params?.protocolVersion || "2025-03-26",
        capabilities: { tools: {} },
        serverInfo: { name: "minwon-eodi", version: "0.1.0" },
      }));
    } else if (method === "notifications/initialized") {
      // no response for notifications
    } else if (method === "tools/list") {
      out.push(rpc(id, { tools: TOOL_DEFS }));
    } else if (method === "tools/call") {
      try {
        const text = callTool(params.name, params.arguments);
        out.push(rpc(id, { content: [{ type: "text", text }] }));
      } catch (e) {
        out.push(rpc(id, { content: [{ type: "text", text: `오류: ${e.message}` }], isError: true }));
      }
    } else if (method === "ping") {
      out.push(rpc(id, {}));
    } else if (id !== undefined) {
      out.push(rpcErr(id, -32601, `method not found: ${method}`));
    }
  }
  const payload = out.length === 1 ? out[0] : out;
  if (!out.length) return new Response(null, { status: 202 });
  return new Response(JSON.stringify(payload), {
    headers: { "content-type": "application/json" },
  });
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/mcp" && request.method === "POST") return handleMcp(request);
    if (url.pathname === "/mcp" && request.method === "GET")
      return new Response(null, { status: 405 }); // SSE 스트림 미사용(단발 응답형)
    return new Response(
      "민원어디 MCP — POST /mcp (streamable HTTP)\n" + COVERAGE_NOTE,
      { headers: { "content-type": "text/plain; charset=utf-8" } },
    );
  },
};

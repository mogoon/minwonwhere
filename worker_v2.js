/**
 * 민원어디 MCP v0.2 — D1 기반 4단 판정
 * ① baseline/std(법정·표준민원) → ② tasks+conditions(위임) → ③ evidence(실증) → ④ fallback
 * 바인딩: env.DB (D1)
 */

let SYN = null; // 동의어 캐시 (isolate 수명 동안 유지)

async function getSyn(db) {
  if (!SYN) {
    const { results } = await db.prepare("SELECT variant, canonical FROM synonyms").all();
    SYN = results;
  }
  return SYN;
}

async function norm(db, s) {
  let x = (s || "").replace(/\s+/g, "");
  for (const { variant, canonical } of await getSyn(db)) {
    const v = variant.replace(/\s+/g, ""), c = canonical.replace(/\s+/g, "");
    if (c.includes(v) && x.includes(c)) continue; // 이미 정규형이면 이중 확장 방지 (등본→주민등록표등본)
    // 복합어 가드: 질의가 동의어보다 훨씬 길면 다른 사무의 일부일 수 있어 확장 금지
    // ("농지대장 등본 발급"의 '등본'이 주민등록표등본으로 바뀌어 법정사무 오판되는 문제)
    if (x.length > v.length + 5) continue;
    x = x.replaceAll(v, c);
  }
  return x;
}

function grams(q) {
  const out = [];
  for (let n = Math.min(q.length, 8); n >= 2; n--)
    for (let i = 0; i + n <= q.length; i++) out.push(q.slice(i, i + n));
  return out;
}

// LIKE 후보를 넉넉히 뽑고 JS에서 최장일치 스코어링 (D1 왕복 최소화)
async function bestMatch(db, table, col, extraWhere, params, q, minScore = 3) {
  const kw = q.slice(0, 2); // 최소 2글자 프리필터
  const sql = `SELECT * FROM ${table} WHERE ${col} LIKE ? ${extraWhere}`;
  let { results } = await db.prepare(sql).bind(`%${kw}%`, ...params).all();
  if (!results.length) { // 프리필터 미스 → 전량 스캔 (테이블 소형 전제)
    ({ results } = await db.prepare(`SELECT * FROM ${table} WHERE 1=1 ${extraWhere}`).bind(...params).all());
  }
  let best = null, bestScore = 0;
  for (const r of results) {
    // 괄호 삽입어로 끊긴 매칭 보완: "매장(화장·개장)신고" ↔ "매장신고"
    const variants = [r[col], r[col].replace(/[\(（][^)）]*[\)）]/g, "")];
    let score = 0;
    for (const t of variants) {
      if (t.includes(q) || q.includes(t)) { score = 100; break; }
      for (const g of grams(q)) if (t.includes(g)) { score = Math.max(score, g.length); }
    }
    if (score > bestScore) { bestScore = score; best = r; }
  }
  return bestScore >= minScore ? { row: best, score: bestScore } : null;
}

function stdInfo(std) {
  if (!std) return "";
  const bits = [];
  if (std.fee) bits.push(`수수료 ${std.fee}`);
  if (std.process_days) bits.push(`처리기간 ${std.process_days}`);
  if (std.form_url) bits.push(`서식: ${std.form_url}`);
  return bits.length ? `\nℹ️ ${std.name} — ${bits.join(" · ")}` : "";
}

// gov 해석: "마포구" / "서울 마포구" / "서울특별시 마포구" + 별도 sido 파라미터 지원.
// 동명 시군구(남구×5 등)는 시도 없이 특정 불가 → { ambiguous: [...] } 반환.
async function resolveGov(db, gov, sido) {
  if (!gov) return null;
  let g = gov.trim(), s = (sido || "").trim();
  const parts = g.split(/\s+/);
  if (parts.length >= 2) { if (!s) s = parts.slice(0, -1).join(" "); g = parts[parts.length - 1]; }
  let sql = "SELECT * FROM govs WHERE (name = ? OR code = ?)";
  const binds = [g, g];
  if (s) {
    // "서울"→"서울특별시", "대구"→"대구광역시" 접두 매칭
    sql += " AND sido LIKE ?";
    binds.push(s.replace(/(특별시|광역시|특별자치시|특별자치도|도)$/, "") + "%");
  }
  const { results } = await db.prepare(sql).bind(...binds).all();
  if (results.length === 1) return results[0];
  if (results.length > 1) return { ambiguous: results };
  return null;
}

function ambiguousMsg(list, gov) {
  return [
    `❓ "${gov}"는 여러 시도에 있는 지자체명입니다: ${list.map((r) => `${r.sido} ${r.name}`).join(" / ")}`,
    `→ 시도를 함께 지정해 주세요 (예: gov="${list[0].sido.slice(0, 2)} ${list[0].name}" 또는 sido 파라미터).`,
  ].join("\n");
}

async function checkAvailability(db, { gov, task_query, dong, sido }) {
  const q = await norm(db, task_query);
  const lines = [];

  // 표준 민원 식별 (모든 단계에서 부가정보로 활용)
  // minScore 6: "증명발급" 같은 범용 접미사(4글자)로 엉뚱한 표준민원이 붙는 오매칭 방지
  const stdHit = await bestMatch(db, "std_minwon", "name_norm", "", [], q, 6);
  const std = stdHit?.row;

  // ① 법정사무
  const { results: bases } = await db.prepare("SELECT * FROM baseline_tasks").all();
  const base = bases.find((b) => JSON.parse(b.keywords).some((k) => q.includes(k.replace(/\s+/g, ""))));
  if (base) {
    lines.push(`✅ 가능 (법정사무): ${base.name}`);
    lines.push(`근거: ${base.basis_law} — 전국 읍·면·동 공통 수행`);
    lines.push(stdInfo(std));
    return lines.filter(Boolean).join("\n");
  }

  // 표준민원상 동 소관이 아닌 경우 조기 안내
  if (std && std.recv_org === "sigungu") {
    const ev = await db.prepare("SELECT * FROM evidence WHERE std_id = ?").bind(std.id).first();
    if (ev) return formatEvidence(ev, std);
  }

  // ② 위임사무 (지자체 지정 시)
  const govRes = gov ? await resolveGov(db, gov, sido) : null;
  if (govRes?.ambiguous) return ambiguousMsg(govRes.ambiguous, gov);
  const govRow = govRes;
  if (govRow) {
    const hit = await bestMatch(db, "tasks", "name_norm", "AND gov_code = ? AND citizen_facing = 1", [govRow.code], q);
    if (hit) {
      const t = hit.row;
      const reg = await db.prepare("SELECT * FROM regulations WHERE mst = ?").bind(t.mst).first();
      const cite = `${reg.name} ${t.article}${t.ho ? ` 제${t.ho}호` : ""} (시행 ${reg.effective}, 확인 ${reg.verified_at})`;
      const { results: conds } = await db.prepare("SELECT * FROM task_conditions WHERE task_id = ?").bind(t.id).all();
      if (conds.length) {
        lines.push(`⚠️ 조건부 가능: "${t.name}"`);
        for (const c of conds) {
          if (c.cond_type === "unit_list") {
            const list = JSON.parse(c.cond_value);
            lines.push(`조건: ${list.join(", ")}에 한함`);
            if (dong) lines.push(list.some((d) => d.includes(dong) || dong.includes(d.replace("동","")))
              ? `→ ${dong}: 조건 해당, 처리 가능`
              : `→ ${dong}: 조건 미해당 — 구청 소관 부서 확인 권장`);
          } else if (c.cond_type === "dong_class") {
            lines.push(`조건: ${c.cond_value} 한정`);
            if (dong) {
              const u = await db.prepare("SELECT * FROM units WHERE gov_code = ? AND name = ?").bind(govRow.code, dong).first();
              if (u?.dong_class) lines.push(u.dong_class === c.cond_value
                ? `→ ${dong}: ${u.dong_class} 확인, 처리 가능 (출처: ${u.class_source})`
                : `→ ${dong}: ${u.dong_class}이므로 조건 미해당`);
              else lines.push(`→ ${dong}의 유형(${c.cond_value} 여부) 미확인 — 해당 동 또는 구청에 문의`);
            }
          } else lines.push(`조건: ${c.cond_value}`);
        }
        lines.push(`근거: ${cite}`);
      } else {
        lines.push(`✅ 가능: "${t.name}"`);
        lines.push(`근거: ${cite}`);
      }
      lines.push(stdInfo(std));
      return lines.filter(Boolean).join("\n");
    }
  }

  // ③ 실증 레이어
  const evWhere = govRow ? "AND (gov_code = ? OR gov_code IS NULL)" : "AND gov_code IS NULL";
  const evHit = await bestMatch(db, "evidence", "topic_norm", evWhere, govRow ? [govRow.code] : [], q);
  if (evHit) return formatEvidence(evHit.row, std);

  // ④ fallback — 위임사무 미보유 지자체는 사유(공개 규정 부재)까지 안내
  if (govRow) {
    const nT = (await db.prepare("SELECT count(*) c FROM tasks WHERE gov_code = ?").bind(govRow.code).first()).c;
    if (!nT) return [
      `❓ 판정 불가: "${task_query}" — ${govRow.name}는 읍·면·동 위임사무 데이터 미보유 지역입니다.`,
      `${govRow.name}의 행정기구 설치 규칙·사무전결 규칙에는 읍·면·동 분장사무가 규정되어 있지 않아(공개 자치법규 전수 확인), 위임사무의 가부를 근거를 들어 판정할 수 없습니다.`,
      `법정사무(주민등록 등·초본, 전입신고, 인감, 본인서명, 가족관계 신고 접수)는 전국 읍·면·동 공통으로 처리됩니다.`,
      `→ 그 외 사무는 해당 읍·면·동 행정복지센터 또는 ${govRow.name}청에 전화로 직접 확인하세요. 정부24(gov.kr)에서도 접수기관 확인이 가능합니다.`,
      std ? stdInfo(std) : "",
    ].filter(Boolean).join("\n");
  }
  return [
    `❓ 판정 불가: "${task_query}"는 보유 데이터(규정·실증)에서 확인되지 않습니다.`,
    `규정 목록의 부재가 곧 미수행을 뜻하지는 않으나, 근거 없이 안내할 수 없습니다.`,
    `→ ${govRow ? govRow.name + "청 민원실 또는 " : ""}정부24(gov.kr)에서 접수기관을 확인하세요.`,
    std ? stdInfo(std) : "",
  ].filter(Boolean).join("\n");
}

function formatEvidence(ev, std) {
  const mark = { available: "✅", unavailable: "🚫", conditional: "⚠️", info_only: "ℹ️" }[ev.verdict] || "ℹ️";
  const lines = [`${mark} ${ev.topic}`, ev.answer];
  if (ev.conflicts_regulation) lines.push(`※ 규정과 실제 안내가 다른 사안입니다 — 양쪽을 함께 확인하세요.`);
  if (ev.alt_channels) {
    const alts = JSON.parse(ev.alt_channels);
    lines.push("대안 창구: " + alts.map((a) => a.url ? `${a.name}(${a.url})` : a.name).join(" / "));
  }
  lines.push(`(출처: ${ev.source_type} · 신뢰도 ${ev.confidence} · 확인 ${ev.verified_at}${ev.expires_at ? ` · 재확인기한 ${ev.expires_at}` : ""})`);
  if (std) lines.push(stdInfo(std));
  return lines.filter(Boolean).join("\n");
}

// ── MCP 프로토콜 ──────────────────────────────
const TOOL_DEFS = [
  { name: "check_availability",
    description: "특정 민원을 해당 시군구의 읍·면·동(행정복지센터)에서 처리할 수 있는지 4단 판정합니다(법정→위임→실증→불명). 근거 조문·수수료·서식 링크 포함.",
    inputSchema: { type: "object", properties: {
      gov: { type: "string", description: "시군구명 (예: 광산구, 마포구). 남구·서구처럼 전국에 여럿인 이름은 '대구 남구' 형태 또는 sido와 함께 지정" },
      sido: { type: "string", description: "시도명 (선택, 예: 서울, 대구광역시). 동명 시군구 구분용" },
      task_query: { type: "string", description: "민원 내용" },
      dong: { type: "string", description: "읍·면·동 이름 (선택)" },
    }, required: ["task_query"] } },
  { name: "search_tasks",
    description: "키워드로 읍·면·동 분장사무·실증 레코드를 검색합니다.",
    inputSchema: { type: "object", properties: { gov: { type: "string" }, sido: { type: "string" }, query: { type: "string" } }, required: ["query"] } },
  { name: "get_coverage",
    description: "데이터 커버리지·규정 기준시행일·실증 레코드 수를 반환합니다.",
    inputSchema: { type: "object", properties: {} } },
];

async function callTool(db, name, args) {
  if (name === "check_availability") return checkAvailability(db, args || {});
  if (name === "search_tasks") {
    const q = await norm(db, args?.query || "");
    let sql = "SELECT t.*, r.name reg_name FROM tasks t JOIN regulations r ON t.mst = r.mst WHERE t.name_norm LIKE ?";
    const binds = [`%${q.slice(0, 4)}%`];
    if (args?.gov) {
      const gr = await resolveGov(db, args.gov, args.sido);
      if (gr?.ambiguous) return ambiguousMsg(gr.ambiguous, args.gov);
      if (!gr) return `지자체 "${args.gov}"를 찾을 수 없습니다.`;
      sql += " AND t.gov_code = ?";
      binds.push(gr.code);
    }
    const { results: ts } = await db.prepare(sql).bind(...binds).all();
    const { results: evs } = await db.prepare(
      `SELECT topic, verdict, gov_code FROM evidence WHERE topic_norm LIKE ?`).bind(`%${q.slice(0,4)}%`).all();
    const out = [
      ...ts.map((t) => `[규정] ${t.gov_code} · ${t.name} — ${t.article} 제${t.ho}호`),
      ...evs.map((e) => `[실증] ${e.gov_code || "공통"} · ${e.topic} (${e.verdict})`),
    ];
    return out.length ? out.join("\n") : "검색 결과 없음";
  }
  if (name === "get_coverage") {
    const regs = (await db.prepare("SELECT r.*, g.name gov_name FROM regulations r JOIN govs g ON r.gov_code=g.code").all()).results;
    const nT = (await db.prepare("SELECT count(*) c FROM tasks").first()).c;
    const nE = (await db.prepare("SELECT count(*) c FROM evidence").first()).c;
    const nS = (await db.prepare("SELECT count(*) c FROM std_minwon").first()).c;
    const { results: unc } = await db.prepare(
      "SELECT name FROM govs WHERE code NOT IN (SELECT DISTINCT gov_code FROM tasks) ORDER BY name").all();
    return regs.map((r) => `${r.gov_name}: ${r.name} · 시행 ${r.effective} · 검증 ${r.verified_at}${r.stale ? " ⚠️개정감지" : ""}`).join("\n")
      + `\n\n위임사무 ${nT}건 · 실증 ${nE}건 · 표준민원 ${nS}건. 통합특별시 개편기 — 답변의 기준시행일 확인 필수.`
      + (unc.length ? `\n\n⚠️ 위임사무 데이터 미보유(공개 자치법규에 읍면동 분장 규정 부재 — 법정사무 외에는 해당 행정복지센터·시군구청 직접 확인 필요): ${unc.map((g) => g.name).join(", ")}` : "");
  }
  throw new Error(`unknown tool: ${name}`);
}

const rpc = (id, result) => ({ jsonrpc: "2.0", id, result });
const rpcErr = (id, code, message) => ({ jsonrpc: "2.0", id, error: { code, message } });

async function handleMcp(request, env) {
  const body = await request.json();
  const msgs = Array.isArray(body) ? body : [body];
  const out = [];
  for (const m of msgs) {
    const { id, method, params } = m;
    if (method === "initialize")
      out.push(rpc(id, { protocolVersion: params?.protocolVersion || "2025-03-26",
        capabilities: { tools: {} }, serverInfo: { name: "minwon-eodi", version: "0.2.0" } }));
    else if (method === "notifications/initialized") { /* no-op */ }
    else if (method === "tools/list") out.push(rpc(id, { tools: TOOL_DEFS }));
    else if (method === "tools/call") {
      try { out.push(rpc(id, { content: [{ type: "text", text: await callTool(env.DB, params.name, params.arguments) }] })); }
      catch (e) { out.push(rpc(id, { content: [{ type: "text", text: `오류: ${e.message}` }], isError: true })); }
    }
    else if (method === "ping") out.push(rpc(id, {}));
    else if (id !== undefined) out.push(rpcErr(id, -32601, `method not found: ${method}`));
  }
  if (!out.length) return new Response(null, { status: 202 });
  return new Response(JSON.stringify(out.length === 1 ? out[0] : out),
    { headers: { "content-type": "application/json" } });
}

import { renderIntro, introStats } from "./page.js";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const p = url.pathname;
    // OAuth 탐색 경로는 명시적 404 — 원본(SPA)이 200 HTML을 줘서 claude.ai가
    // OAuth 서버로 오인·등록 시도하다 실패하는 문제 차단 (인증 없는 MCP임을 신호)
    if (p.startsWith("/.well-known/")) return new Response("Not Found", { status: 404 });
    // MCP: workers.dev/mcp 와 YOUR-DOMAIN/minwonwhere/mcp 모두 지원
    if (p.endsWith("/mcp")) {
      if (request.method === "POST") return handleMcp(request, env);
      // 스트리머블 HTTP 스펙: SSE 미지원 서버는 GET에 405
      return new Response("Method Not Allowed", { status: 405, headers: { Allow: "POST" } });
    }
    // 소개 페이지 (커버리지 실시간 렌더) — 정확한 경로만
    if (p === "/" || p === "/minwonwhere" || p === "/minwonwhere/") {
      const html = renderIntro(await introStats(env.DB));
      return new Response(html, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=3600" } });
    }
    return new Response("Not Found", { status: 404 });
  },
};

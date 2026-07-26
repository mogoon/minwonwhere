#!/usr/bin/env node
/**
 * 로컬 릴리스 게이트 — worker_v2.js를 그대로 import, D1을 로컬 SQLite(test.db)로 대체.
 * 배포 전 eval_cases를 실기동으로 확인한다 (sqlite3 CLI 필요).
 *
 * usage:
 *   bash build_db.sh          # test.db 생성 (스키마+시드+142건)
 *   node eval_local.mjs
 */
import { execFileSync } from "node:child_process";
import worker from "./worker_v2.js";

const DB_FILE = "test.db";

function lit(v) {
  if (v === null || v === undefined) return "NULL";
  if (typeof v === "number") return String(v);
  return `'${String(v).replace(/'/g, "''")}'`;
}

function query(sql, params = []) {
  let i = 0;
  const bound = sql.replace(/\?/g, () => lit(params[i++]));
  const out = execFileSync("sqlite3", ["-json", DB_FILE, bound], { encoding: "utf-8" }).trim();
  return out ? JSON.parse(out) : [];
}

// D1 최소 호환 어댑터 (worker는 SELECT만 수행)
const DB = {
  prepare(sql) {
    const stmt = (params = []) => ({
      all: async () => ({ results: query(sql, params) }),
      first: async () => query(sql, params)[0] ?? null,
      bind: (...args) => stmt([...params, ...args]),
    });
    return stmt();
  },
};

async function call(name, args) {
  const req = new Request("http://local/mcp", {
    method: "POST",
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }),
  });
  const res = await worker.fetch(req, { DB });
  const body = await res.json();
  return { text: body.result?.content?.[0]?.text ?? "(no text)", isError: !!body.result?.isError };
}

const CASES = [
  { tag: "founding", name: "check_availability", args: { gov: "광산구", task_query: "태극기 구매" },
    expect: ["태극기", "대안 창구"] },
  { tag: "delta(도시동)", name: "check_availability", args: { gov: "광산구", task_query: "농지취득자격증명 발급", dong: "수완동" },
    expect: ["농촌동", "수완동", "제60조 제25호"] },
  { tag: "delta(농촌동)", name: "check_availability", args: { gov: "광산구", task_query: "농지취득자격증명 발급", dong: "본량동" },
    expect: ["농촌동", "처리 가능", "제60조 제25호"] },
  { tag: "delta(동의어+열거)", name: "check_availability", args: { gov: "서구", sido: "전남광주", task_query: "농취증 발급", dong: "풍암동" },
    expect: ["풍암동", "조건 해당", "제48조 제37호"] },
  { tag: "baseline", name: "check_availability", args: { gov: "서구", task_query: "전입신고" },
    expect: ["법정사무", "주민등록법"] },
  { tag: "longtail(오인사무)", name: "check_availability", args: { gov: "광산구", task_query: "여권 발급" },
    expect: ["여권", "정부24"] },
  { tag: "search+gov필터(버그수정 검증)", name: "search_tasks", args: { gov: "광산구", query: "농지" },
    expect: ["[규정] gwangsan", "농지취득자격증명"] },
  { tag: "coverage", name: "get_coverage", args: {},
    expect: ["광산구", "서구", "화순군", "장성군", "위임사무 6558건"] },
  { tag: "확장(장성 괄호매칭)", name: "check_availability", args: { gov: "장성군", task_query: "매장 신고" },
    expect: ["매장", "별표12"] },
  { tag: "미보유지역 안내(동구)", name: "check_availability", args: { gov: "동구", sido: "전남광주", task_query: "거주자 우선주차 신청" },
    expect: ["미보유", "규정되어 있지 않아", "법정사무", "직접 확인"] },
  { tag: "미보유지역+법정사무(목포)", name: "check_availability", args: { gov: "목포시", task_query: "전입신고" },
    expect: ["법정사무", "주민등록법"] },
  { tag: "미보유지역+실증(동구 여권)", name: "check_availability", args: { gov: "동구", task_query: "여권 발급" },
    expect: ["여권", "정부24"] },
  { tag: "확장(영암 std오매칭 방지)", name: "check_availability", args: { gov: "영암군", task_query: "인감증명 발급" },
    expect: ["법정사무", "인감증명법"] },
  { tag: "동명모호(동구)", name: "check_availability", args: { gov: "동구", task_query: "농지대장 열람" },
    expect: ["여러 시도", "시도를 함께 지정"] },
  { tag: "동명해소(sido)", name: "search_tasks", args: { gov: "동구", sido: "대전", query: "주민등록" },
    expect: ["[규정] 대전-동구", "주민등록에 관한 사항"] },
  { tag: "동명해소(공백형)", name: "check_availability", args: { gov: "서울 마포구", task_query: "전입신고" },
    expect: ["법정사무", "주민등록법"] },
  { tag: "전국(마포 위임)", name: "search_tasks", args: { gov: "마포구", query: "청소" },
    expect: ["[규정] 서울-마포구"] },
  { tag: "복합어 동의어 가드(동작 농지대장)", name: "check_availability", args: { gov: "동작구", task_query: "농지대장 등본 발급" },
    expect: ["농지대장", "동작구"] },
  { tag: "짧은질의 동의어 유지(등본)", name: "check_availability", args: { gov: "서구", sido: "전남광주", task_query: "등본 발급" },
    expect: ["법정사무", "주민등록법"] },
  { tag: "확장(화순 면지역)", name: "check_availability", args: { gov: "화순군", task_query: "가족관계등록 신고" },
    expect: ["가족관계"] },
];

let fail = 0;
for (const c of CASES) {
  const { text, isError } = await call(c.name, c.args);
  const missing = c.expect.filter((e) => !text.includes(e));
  const ok = !isError && missing.length === 0;
  if (!ok) fail++;
  console.log(`\n${ok ? "✅ PASS" : "❌ FAIL"} [${c.tag}] ${c.name}(${JSON.stringify(c.args)})`);
  if (missing.length) console.log(`  누락 기대어: ${missing.join(", ")}`);
  console.log(text.split("\n").map((l) => "  │ " + l).join("\n"));
}
console.log(`\n결과: ${CASES.length - fail}/${CASES.length} 통과`);
process.exit(fail ? 1 : 0);

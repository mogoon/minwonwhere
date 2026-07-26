/**
 * 민원어디 소개 페이지 — {YOUR-DOMAIN}/minwonwhere
 * 커버리지 수치는 D1에서 실시간 집계해 렌더 (문서 갱신 불필요)
 */
export function renderIntro(s) {
  const rows = s.bySido
    .map((r) => `<tr><td>${r.sido}</td><td class="num">${r.have}</td><td class="num">${r.tasks.toLocaleString()}</td></tr>`)
    .join("");
  return `<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>민원어디 — 읍·면·동 민원사무 판정 MCP</title>
<style>
:root { --bg:#fff; --fg:#1a1a1a; --muted:#666; --line:#e5e5e5; --accent:#2563eb; --card:#f8f9fa; --warn-bg:#fff7ed; --warn-line:#fdba74; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#111418; --fg:#e8eaed; --muted:#9aa0a6; --line:#2d333b; --accent:#7aa2f7; --card:#1a1f26; --warn-bg:#2b2015; --warn-line:#92642e; }
}
* { box-sizing:border-box }
body { margin:0; font-family:'Apple SD Gothic Neo','Pretendard','Noto Sans KR',system-ui,sans-serif; background:var(--bg); color:var(--fg); line-height:1.65 }
.wrap { max-width:760px; margin:0 auto; padding:48px 20px 80px }
h1 { font-size:1.9rem; margin:0 0 4px } h1 .badge { font-size:.75rem; vertical-align:middle; background:var(--accent); color:#fff; border-radius:6px; padding:2px 8px; margin-left:8px }
.sub { color:var(--muted); margin:0 0 32px }
h2 { font-size:1.2rem; margin:40px 0 12px; padding-top:16px; border-top:1px solid var(--line) }
code, pre { font-family:ui-monospace,'SF Mono',Menlo,monospace; font-size:.88em; background:var(--card); border-radius:6px }
code { padding:2px 6px } pre { padding:14px 16px; overflow-x:auto }
.stats { display:flex; gap:12px; flex-wrap:wrap; margin:20px 0 }
.stat { flex:1 1 150px; background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px }
.stat b { display:block; font-size:1.5rem } .stat span { color:var(--muted); font-size:.85rem }
table { border-collapse:collapse; width:100%; font-size:.92rem }
th, td { text-align:left; padding:7px 10px; border-bottom:1px solid var(--line) }
td.num, th.num { text-align:right; font-variant-numeric:tabular-nums }
.warn { background:var(--warn-bg); border:1px solid var(--warn-line); border-radius:10px; padding:14px 18px; margin:16px 0 }
.qa { background:var(--card); border-left:3px solid var(--accent); border-radius:0 8px 8px 0; padding:10px 16px; margin:10px 0 }
.qa .q { font-weight:600 } .qa .a { color:var(--muted); font-size:.92rem }
ol li, ul li { margin:6px 0 }
footer { margin-top:48px; color:var(--muted); font-size:.82rem; border-top:1px solid var(--line); padding-top:16px }
a { color:var(--accent) }
.scroll { overflow-x:auto }
</style></head><body><div class="wrap">

<h1>민원어디 <span class="badge">MCP</span></h1>
<p class="sub">"이 민원, 우리 동에서 되나요?" — 읍·면·동 행정복지센터 민원사무 가부를 <b>근거 조문과 함께</b> 판정하는 AI 도구</p>

<div class="stats">
<div class="stat"><b>${s.govs}</b><span>정밀 판정 시군구</span></div>
<div class="stat"><b>${s.tasks.toLocaleString()}</b><span>위임사무 데이터</span></div>
<div class="stat"><b>${s.cf.toLocaleString()}</b><span>주민 대면 사무(판정 대상)</span></div>
<div class="stat"><b>전국</b><span>법정사무·안내는 모든 지역</span></div>
</div>

<h2>무엇을 하나요</h2>
<p>같은 민원이라도 <b>동네마다 되는 곳과 안 되는 곳이 다릅니다.</b> 농지취득자격증명은 광산구에선 농촌동만, 서구에선 지정된 6개 동만 처리합니다. 민원어디는 각 지자체의 행정기구 설치 규칙·사무전결 규칙을 수집·구조화해 4단계로 판정합니다:</p>
<ol>
<li><b>법정사무</b> — 주민등록·인감 등 전국 공통은 즉답</li>
<li><b>위임사무</b> — 조례·규칙의 조문과 호를 인용하고, 동 단위 조건(농촌동 한정 등)까지 판정</li>
<li><b>실증 정보</b> — 규정에 없는 현실(태극기 판매, 여권은 구청 등)을 출처·신뢰도와 함께</li>
<li><b>판정 불가</b> — 모르면 모른다고 말하되, 반드시 대안 창구를 안내</li>
</ol>

<h2>사용 방법</h2>
<p><b>claude.ai</b>: 설정 → 커넥터 → 사용자 지정 커넥터 추가 → 아래 URL 입력</p>
<pre>https://minwon-eodi.YOUR-SUBDOMAIN.workers.dev/mcp</pre>
<p><b>Claude Desktop</b>: <code>mcp-remote</code> 브리지로 같은 URL을 연결합니다.</p>
<p>연결 후 이렇게 물어보세요:</p>
<div class="qa"><div class="q">"수완동에서 농지취득자격증명 발급 되나요?"</div><div class="a">→ 농촌동 한정 사무, 수완동은 도시동이라 미해당 — 제60조 25호 근거 제시</div></div>
<div class="qa"><div class="q">"마포구에서 확정일자 받을 수 있어?"</div><div class="a">→ 가능, 마포구 규칙 제55조 61호 인용 + 수수료 600원</div></div>
<div class="qa"><div class="q">"동사무소에서 태극기 살 수 있나요?"</div><div class="a">→ 규정 밖 사무: 동별 재고 상이 안내 + 인터넷우체국 등 대안</div></div>
<div class="qa"><div class="q">"남구에서 전입신고 되나요?"</div><div class="a">→ 남구는 전국에 여러 곳: "대구 남구"처럼 시도와 함께 물으면 정확합니다</div></div>

<h2>데이터 커버리지와 제약</h2>
<p>읍·면·동 위임사무가 <b>공개 자치법규에 규정된 지자체만</b> 정밀 판정이 가능합니다. 상당수 지자체는 이를 내부 지침으로만 관리해 공개 데이터가 없으며, 이 경우에도 빈손으로 보내지 않습니다 — 법정사무 즉답과 함께 "왜 판정할 수 없는지"를 설명하고 해당 행정복지센터·시군구청 확인을 안내합니다.</p>
<div class="scroll"><table>
<tr><th>시도</th><th class="num">정밀 판정 시군구</th><th class="num">위임사무 건수</th></tr>
${rows}
</table></div>

<div class="warn"><b>⚠️ 이용 시 유의사항</b>
<ul>
<li>본 서비스는 <b>참고용</b>입니다. 모든 답변에 근거 규정과 기준 시행일이 표시되며, 방문 전 해당 기관 확인을 권합니다.</li>
<li>통합·개편기에는 규정 개정이 잦습니다. 답변의 <b>시행일·확인일</b>을 확인하세요 (주간 개정 감시 운영).</li>
<li>대부분의 데이터는 자치법규 원문에서 기계 추출 후 AI 검수를 거쳤으나, 오류 가능성이 있습니다. 잘못된 정보를 발견하시면 제보해 주세요.</li>
<li>일부 조건 정보(예: 광산구 농촌동/도시동 구분)는 잠정값이며 답변에 그 출처가 명시됩니다.</li>
</ul></div>

<h2>데이터 출처</h2>
<ul>
<li>국가법령정보센터(law.go.kr) 자치법규 — 행정기구 설치 조례 시행규칙, 사무전결처리 규칙, 위임 조례</li>
<li>주민등록법 등 법정사무 근거 법령 / 정부24 민원 안내</li>
<li>수집 규정 ${s.regs}건 · 최종 갱신 ${s.updated}</li>
</ul>

<footer>민원어디 (minwon-eodi) · MCP 엔드포인트: <code>https://minwon-eodi.YOUR-SUBDOMAIN.workers.dev/mcp</code><br>
판정 원칙: 근거 없이 "가능"이라 답하지 않는다 · 모든 답변에 기준 시행일 · 빈손 응답 금지</footer>
</div></body></html>`;
}

export async function introStats(db) {
  const one = async (q) => (await db.prepare(q).first());
  const govs = (await one("SELECT count(DISTINCT gov_code) c FROM tasks")).c;
  const tasks = (await one("SELECT count(*) c FROM tasks")).c;
  const cf = (await one("SELECT count(*) c FROM tasks WHERE citizen_facing=1")).c;
  const regs = (await one("SELECT count(*) c FROM regulations")).c;
  const updated = (await one("SELECT max(verified_at) v FROM regulations")).v;
  const { results: bySido } = await db.prepare(
    `SELECT g.sido, count(DISTINCT g.code) have, count(t.id) tasks
     FROM govs g JOIN tasks t ON t.gov_code = g.code
     GROUP BY g.sido ORDER BY have DESC, tasks DESC`).all();
  return { govs, tasks, cf, regs, updated, bySido };
}

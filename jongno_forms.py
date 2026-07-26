#!/usr/bin/env python3
"""
종로구 동 민원서식 게시판 크롤러+분석기 (로컬 실행용)
usage:
  pip install requests beautifulsoup4
  python jongno_forms.py crawl --dong 04 --pages 90        # → forms_dong04.json
  python jongno_forms.py crawl --dong 01 --pages 90        # 비교용 다른 동
  python jongno_forms.py analyze forms_dong04.json [forms_dong01.json]

분석 목적:
  1. 라이브러리 가설 검증 — 담당부서 분포로 '구 공통 서식장'인지 '동 큐레이션'인지 판별
     (두 동의 목록이 사실상 동일하면 공통 라이브러리 확정)
  2. std_minwon 후보 추출 — 서식명을 표준 어휘로, 담당부서로 recv_org 추정
  3. 서식 첨부 URL 수집 → std_minwon.form_url 채우기

※ 수동 확인용 저속 수집입니다. 요청 간 지연(기본 1.2초)을 유지하고
   필요한 범위만 수집하세요. 공공저작물이지만 서버 부담은 우리 몫이 아닙니다.
"""
import argparse, json, re, sys, time
import requests
from bs4 import BeautifulSoup

BASE = "https://www.jongno.go.kr/dong/bbs/selectBoardList.do"
PARAMS = {"bbsId": "BBSMSTR_000000000341", "menuId": "248215", "menuNo": "248215"}
HEADERS = {"User-Agent": "Mozilla/5.0 (personal research; low-rate)"}
DELAY = 1.2

# 담당부서 → 소관 레벨 추정 (분석기에서 사용)
EMD_DEPT_HINTS = ("동", "행정복지센터", "주민센터")
SIGUNGU_HINT_WORDS = ("과", "국", "소", "센터", "사업소")

def crawl(dong: str, pages: int, out: str):
    rows, session = [], requests.Session()
    for p in range(1, pages + 1):
        r = session.get(BASE, params={**PARAMS, "dong": dong, "pageIndex": p},
                        headers=HEADERS, timeout=20)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        table = soup.select_one("table")           # 게시판 목록 테이블
        if not table:
            print(f"[p{p}] 테이블 없음 — 구조 변경 또는 차단. HTML 저장 후 확인 필요")
            open(f"debug_p{p}.html", "w", encoding="utf-8").write(r.text)
            break
        trs = table.select("tbody tr")
        if not trs:
            print(f"[p{p}] 행 없음 → 마지막 페이지로 판단, 종료"); break
        for tr in trs:
            tds = [td.get_text(strip=True) for td in tr.select("td")]
            a = tr.select_one("a")
            files = [f.get("href") for f in tr.select("a[href*='FileDown'], a[href*='fileDown']")]
            rows.append({
                "cols": tds,                        # [번호, 제목, 부서, 날짜, ...] 구조 미상 → 원본 보존
                "title": a.get_text(strip=True) if a else (tds[1] if len(tds) > 1 else ""),
                "detail_href": a.get("href") if a else None,
                "file_hrefs": files, "page": p,
            })
        print(f"[p{p}] 누적 {len(rows)}건")
        time.sleep(DELAY)
    json.dump({"dong": dong, "count": len(rows), "rows": rows},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"저장: {out} ({len(rows)}건)")

def norm(s): return re.sub(r"\s+", "", s or "")

def guess_dept(row):
    """cols에서 부서명으로 보이는 셀 추출 (제목·날짜·번호 제외 휴리스틱)"""
    for c in row["cols"]:
        if re.fullmatch(r"\d{4}[-./]\d{2}[-./]\d{2}", c) or c.isdigit(): continue
        if c == row["title"]: continue
        if any(w in c for w in SIGUNGU_HINT_WORDS + EMD_DEPT_HINTS): return c
    return None

def analyze(paths):
    sets, datas = [], []
    for p in paths:
        d = json.load(open(p, encoding="utf-8")); datas.append(d)
        sets.append({norm(r["title"]) for r in d["rows"]})
        print(f"{p}: dong={d['dong']}, {d['count']}건")

    # 1) 라이브러리 가설 검증
    if len(sets) >= 2:
        inter = sets[0] & sets[1]
        j = len(inter) / max(1, len(sets[0] | sets[1]))
        print(f"\n[가설검증] 두 동 서식명 자카드 유사도: {j:.2%}")
        print(" → 0.95↑: 구 공통 라이브러리 확정 (동별 큐레이션 아님, 판정 근거로 사용 금지)")
        print(" → 0.7↓ : 동별 큐레이션 존재 — 실증 레이어 고급 신호로 승격 검토")
        only_a = list(sets[0] - sets[1])[:10]
        if only_a: print(f" dong{datas[0]['dong']} 고유(샘플): {only_a}")

    # 2) 담당부서 분포 → 소관 추정
    d = datas[0]
    dept_count = {}
    for r in d["rows"]:
        dept = guess_dept(r) or "(부서식별불가)"
        dept_count[dept] = dept_count.get(dept, 0) + 1
    print(f"\n[부서 분포 상위 15] (동 소관 서식 비율이 곧 '동 큐레이션 순도')")
    emd_n = 0
    for dept, n in sorted(dept_count.items(), key=lambda x: -x[1])[:15]:
        is_emd = any(h in dept for h in EMD_DEPT_HINTS)
        emd_n += n if is_emd else 0
        print(f"  {dept}: {n}건 {'← 읍면동' if is_emd else ''}")
    print(f"읍면동 소관 추정: {emd_n}/{d['count']}건 ({emd_n/max(1,d['count']):.1%})")

    # 3) std_minwon 후보 SQL
    out = open("std_candidates.sql", "w", encoding="utf-8")
    seen = set()
    for r in d["rows"]:
        t = re.sub(r"(신청서|신고서|교부신청|발급신청|서식)$", "", r["title"]).strip() or r["title"]
        key = norm(t)
        if key in seen or len(key) < 2: continue
        seen.add(key)
        dept = guess_dept(r) or ""
        recv = "emd" if any(h in dept for h in EMD_DEPT_HINTS) else "varies"
        url = ("https://www.jongno.go.kr" + r["file_hrefs"][0]) if r["file_hrefs"] else ""
        out.write(
          "INSERT OR IGNORE INTO std_minwon (id,name,name_norm,recv_org,form_url,source,verified_at) "
          f"VALUES ('jongno:{key[:40]}','{t.replace(chr(39),chr(39)*2)}','{key.replace(chr(39),chr(39)*2)}',"
          f"'{recv}','{url}','jongno_board','{time.strftime('%Y-%m-%d')}');\n")
    out.close()
    print(f"\nstd_minwon 후보 {len(seen)}건 → std_candidates.sql (recv_org는 추정치 — 검수 후 적재)")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crawl"); c.add_argument("--dong", default="04"); c.add_argument("--pages", type=int, default=90)
    a = sub.add_parser("analyze"); a.add_argument("files", nargs="+")
    args = ap.parse_args()
    if args.cmd == "crawl": crawl(args.dong, args.pages, f"forms_dong{args.dong}.json")
    else: analyze(args.files)

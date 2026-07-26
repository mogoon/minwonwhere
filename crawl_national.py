#!/usr/bin/env python3
"""전국 자치법규 레지스트리 수집기 (law.go.kr DRF, JSON — OC 활용신청: JSON 형식)
지자체명 목록 없이 규정명 패턴 3종을 전국 페이징 검색 → registry_national.json

usage:
  python3 crawl_national.py --oc YOUR_OC search
  python3 crawl_national.py --oc YOUR_OC fetch      # 시군구 행정기구설치규칙 본문(JSON) 다운로드
"""
import argparse, json, pathlib, re, time, urllib.parse, urllib.request

BASE = "https://www.law.go.kr/DRF"
RAW = pathlib.Path("raw_national"); RAW.mkdir(exist_ok=True)
QUERIES = [
    ("행정기구설치규칙", "행정기구 설치 조례 시행규칙"),
    ("사무전결규칙", "사무전결처리 규칙"),
    ("위임조례", "읍면동 위임 조례"),
]
# 시군구 아닌 기관 제외 (시도 본청, 교육청, 의회 등)
EXCLUDE = re.compile(r"교육청|의회|본청")

def api(path, oc, **params):
    qs = urllib.parse.urlencode({"OC": oc, "type": "JSON", **params})
    req = urllib.request.Request(f"{BASE}/{path}?{qs}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def is_sigungu(org: str) -> bool:
    """'경기도 가평군' 같은 시도+시군구 2단 구조만 채택"""
    if EXCLUDE.search(org): return False
    parts = org.split()
    return len(parts) >= 2 and parts[-1][-1] in "시군구"

def cmd_search(oc):
    items, seen = [], set()
    for reg_type, q in QUERIES:
        page, total = 1, None
        while True:
            d = api("lawSearch.do", oc, target="ordin", query=q, display=100, page=page)["OrdinSearch"]
            total = int(d.get("totalCnt", 0))
            rows = d.get("law") or []
            if isinstance(rows, dict): rows = [rows]
            for it in rows:
                mst = it.get("자치법규일련번호")
                org = (it.get("지자체기관명") or "").strip()
                if not mst or mst in seen or not is_sigungu(org): continue
                seen.add(mst)
                items.append({
                    "sido": org.split()[0], "gov": org.split()[-1], "org": org,
                    "reg_type": reg_type, "name": it.get("자치법규명"),
                    "mst": mst, "promulgated": it.get("공포일자"),
                    "effective": it.get("시행일자"), "extraction_status": "대기",
                })
            print(f"[{reg_type}] p{page}: 누적 {len(items)}건 (전체 {total})")
            if page * 100 >= total: break
            page += 1
            time.sleep(0.5)
    govs = {(i["sido"], i["gov"]) for i in items}
    out = {"schema_version": "national-0.1", "generated_at": time.strftime("%Y-%m-%d"),
           "source": "law.go.kr DRF JSON (OC 발급 경로)", "govs_covered": len(govs),
           "regs_total": len(items), "registry": items}
    pathlib.Path("registry_national.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nregistry_national.json 저장: 규정 {len(items)}건 / 시군구 {len(govs)}곳")
    from collections import Counter
    print(Counter(i["reg_type"] for i in items))

def cmd_fetch(oc):
    reg = json.loads(pathlib.Path("registry_national.json").read_text(encoding="utf-8"))["registry"]
    targets = [r for r in reg if r["reg_type"] == "행정기구설치규칙"]
    for r in targets:
        dest = RAW / f"{r['sido']}_{r['gov']}_{r['mst']}.json"
        if dest.exists(): continue
        try:
            d = api("lawService.do", oc, target="ordin", MST=r["mst"])
            dest.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            print(f"[OK] {r['org']} {r['name'][:30]}")
        except Exception as e:
            print(f"[ERR] {r['org']} {r['mst']}: {e}")
        time.sleep(0.7)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--oc", required=True)
    p.add_argument("cmd", choices=["search", "fetch"])
    a = p.parse_args()
    {"search": cmd_search, "fetch": cmd_fetch}[a.cmd](a.oc)

#!/usr/bin/env python3
"""
광주전남 시군구 읍면동 사무 규정 전수 수집기
law.go.kr Open API (DRF) — 사전에 open.law.go.kr에서 OC(이메일 ID) 발급 필요

usage:
  python crawl.py --oc YOUR_OC search      # 규정 검색 → registry.json 갱신
  python crawl.py --oc YOUR_OC fetch       # 본문/별표 다운로드 → raw/ 저장
"""
import argparse, json, time, pathlib, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

BASE = "https://www.law.go.kr/DRF"
RAW = pathlib.Path("raw"); RAW.mkdir(exist_ok=True)

GOVS = [
    "동구", "서구", "남구", "북구", "광산구",
    "목포시", "여수시", "순천시", "나주시", "광양시",
    "담양군", "곡성군", "구례군", "고흥군", "보성군", "화순군", "장흥군",
    "강진군", "해남군", "영암군", "무안군", "함평군", "영광군", "장성군",
    "완도군", "진도군", "신안군",
]
# 대상 규정 유형 — 여수시 사례처럼 개별 위임조례가 따로 있는 경우가 있어 3종 검색
REG_QUERIES = [
    "{gov} 행정기구 설치 조례 시행규칙",
    "{gov} 사무전결처리",
    "{gov} 읍면동 위임",
]

def api(path: str, **params) -> bytes:
    qs = urllib.parse.urlencode(params)
    with urllib.request.urlopen(f"{BASE}/{path}?{qs}", timeout=30) as r:
        return r.read()

def search_ordin(oc: str, query: str) -> list[dict]:
    xml = api("lawSearch.do", OC=oc, target="ordin", type="XML",
              query=query, display=20)
    out = []
    for law in ET.fromstring(xml).iter("law"):
        g = lambda k: (law.findtext(k) or "").strip()
        out.append({
            "name": g("자치법규명"), "mst": g("자치법규일련번호"),
            "gov_full": g("지자체기관명"), "promulgated": g("공포일자"),
            "effective": g("시행일자"), "reg_kind": g("자치법규종류"),
        })
    return out

def fetch_body(oc: str, mst: str) -> bytes:
    return api("lawService.do", OC=oc, target="ordin", MST=mst, type="XML")

def cmd_search(oc: str):
    registry = []
    for gov in GOVS:
        for q in REG_QUERIES:
            query = q.format(gov=gov)
            try:
                hits = search_ordin(oc, query)
            except Exception as e:
                print(f"[ERR] {query}: {e}"); continue
            # 해당 지자체 결과만 필터 (동명 지자체 오염 방지: '동구'는 전국에 6곳)
            hits = [h for h in hits if gov in h["gov_full"]]
            for h in hits: h["gov"] = gov; h["query"] = query
            registry += hits
            print(f"[OK] {query}: {len(hits)}건")
            time.sleep(0.5)
    # mst 기준 dedupe
    seen, deduped = set(), []
    for h in registry:
        if h["mst"] not in seen:
            seen.add(h["mst"]); deduped.append(h)
    pathlib.Path("registry.json").write_text(
        json.dumps({"generated": time.strftime("%Y-%m-%d"), "items": deduped},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"registry.json 저장: {len(deduped)}건")

def cmd_fetch(oc: str):
    reg = json.loads(pathlib.Path("registry.json").read_text(encoding="utf-8"))
    for item in reg["items"]:
        mst = item["mst"]
        dest = RAW / f"{mst}_{item['promulgated']}.xml"
        if dest.exists():  # 공포일 동일하면 스킵 → 개정 감지가 곧 증분 수집
            continue
        try:
            dest.write_bytes(fetch_body(oc, mst))
            print(f"[OK] {item['name']} → {dest.name}")
        except Exception as e:
            print(f"[ERR] {item['name']}: {e}")
        time.sleep(0.5)
    # TODO: XLSX → 파서 / HWP·PDF → Claude 배치 API 구조화 추출 (extract.py 분리 예정)

# ── ②단계: 분장사무 위치 자동판별 ──────────────────────────────
UNIT_KW = ("읍", "면", "동장", "읍ㆍ면ㆍ동", "읍·면·동")

def classify_one(xml_path: pathlib.Path) -> dict:
    """조문형 / 별표형 / 별도규정형 판별.
    - 조문형: 조문 제목에 '분장사무'가 있고 같은 조문 or 인접 제목에 읍면동 키워드
    - 별표형: 별표명에 사무분장·분장사무 + 읍면동 키워드
    - 별도규정형: 본 규정 안에 읍면동 분장 근거가 없음 → 전결규칙/위임조례 추적 필요
    """
    root = ET.fromstring(xml_path.read_bytes())
    titles = [ (e.findtext("조문제목") or "").strip() for e in root.iter("조문단위") ]
    annex_names = [ (e.findtext("별표명") or "").strip() for e in root.iter("별표단위") ]

    jo_hit = [t for t in titles if "분장사무" in t or "분장" in t]
    emd_in_titles = any(any(k in t for k in UNIT_KW) for t in titles)
    annex_hit = [a for a in annex_names
                 if ("분장" in a or "사무" in a) and any(k in a for k in UNIT_KW)]

    if annex_hit:
        loc = "별표형"
    elif jo_hit and emd_in_titles:
        loc = "조문형"
    elif jo_hit:
        loc = "조문형(읍면동 확인필요)"   # 광산구처럼 마지막 조가 동 분장인 케이스
    else:
        loc = "별도규정형(추적필요)"       # 여수시 케이스
    return {"file": xml_path.name, "location_type": loc,
            "jo_candidates": jo_hit[:5], "annex_candidates": annex_hit[:5]}

def cmd_classify(oc: str):
    results = [classify_one(p) for p in sorted(RAW.glob("*.xml"))]
    pathlib.Path("classify.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    from collections import Counter
    print(Counter(r["location_type"] for r in results))
    print("classify.json 저장 — '별도규정형'은 사무전결규칙·위임조례 수집 필요")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--oc", required=True, help="open.law.go.kr 발급 OC")
    p.add_argument("cmd", choices=["search", "fetch", "classify"])
    a = p.parse_args()
    {"search": cmd_search, "fetch": cmd_fetch, "classify": cmd_classify}[a.cmd](a.oc)

#!/usr/bin/env python3
"""law.go.kr 공개 웹 경로 전수 수집기 (OC 불필요)
ordinInfoR.do?ordinSeq=<MST> 가 자치법규 본문 HTML을 반환하는 것을 이용.
registry_v0.2.json의 29건을 raw_public/에 저장 + 읍면동 분장 위치 자동판별.

usage:
  .venv/bin/python fetch_public.py fetch      # → raw_public/<gov>_<mst>.html
  .venv/bin/python fetch_public.py classify   # → classify_public.json
"""
import json, pathlib, re, sys, time
import urllib.request

RAW = pathlib.Path("raw_public"); RAW.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (personal research; low-rate)"}
DELAY = 1.0

def fetch_body(mst: str) -> str:
    req = urllib.request.Request(
        f"https://www.law.go.kr/ordinInfoR.do?ordinSeq={mst}&chrClsCd=010202", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="ignore")

def cmd_fetch():
    reg = json.load(open("registry_v0.2.json", encoding="utf-8"))["registry"]
    for item in reg:
        dest = RAW / f"{item['gov']}_{item['mst']}.html"
        if dest.exists():
            continue
        try:
            html = fetch_body(item["mst"])
            dest.write_text(html, encoding="utf-8")
            print(f"[OK] {item['gov']} {item['name']} → {dest.name} ({len(html)//1024}KB)")
        except Exception as e:
            print(f"[ERR] {item['gov']} {item['mst']}: {e}")
        time.sleep(DELAY)

EMD_KW = ("읍", "면", "동장", "읍ㆍ면ㆍ동", "읍·면·동", "행정복지센터")

def jo_titles(html: str):
    """본문에서 (조번호, 제목) 목록 — 부칙 중복 제거 위해 첫 등장만"""
    seen, out = set(), []
    for m in re.finditer(r"제(\d+)조(의\d+)?\(([^)]+)\)", html):
        key = (m.group(1), m.group(2) or "")
        if key in seen: continue
        seen.add(key)
        out.append((f"제{m.group(1)}조{m.group(2) or ''}", m.group(3)))
    return out

def classify_one(path: pathlib.Path) -> dict:
    html = path.read_text(encoding="utf-8")
    titles = jo_titles(html)
    # 동/읍면 분장사무 조문: 제목에 분장 키워드 + 읍면동 키워드
    emd_jo = [(n, t) for n, t in titles
              if ("분장" in t or "사무" in t) and any(k in t for k in EMD_KW)
              and "직급" not in t]
    annex_files = re.findall(r"flDownload\.do\?[^\"']*flNm=([^\"'&]+)", html)
    annex_emd = [a for a in annex_files if any(k in urlunq(a) for k in EMD_KW) and "분장" in urlunq(a)]
    if emd_jo:
        loc = "조문형"
    elif annex_emd:
        loc = "별표형"
    else:
        loc = "별도규정형(추적필요)"
    return {"file": path.name, "location_type": loc,
            "emd_jo": emd_jo, "annex_files": [urlunq(a) for a in annex_files],
            "n_jo": len(titles), "last_jo": titles[-1] if titles else None}

def urlunq(s):
    import urllib.parse
    return urllib.parse.unquote_plus(s)

def cmd_classify():
    results = [classify_one(p) for p in sorted(RAW.glob("*.html"))]
    pathlib.Path("classify_public.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print(Counter(r["location_type"] for r in results))
    for r in results:
        print(f"  {r['file']:40s} {r['location_type']:16s} {r['emd_jo'] or r['annex_files'][:2]}")

if __name__ == "__main__":
    {"fetch": cmd_fetch, "classify": cmd_classify}[sys.argv[1]]()

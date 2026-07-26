#!/usr/bin/env python3
"""주간 개정 감시 — 전국 재검색 결과와 registry_national.json 대조
변경 감지 시: 콘솔 보고 + amendments_<날짜>.json 저장 (규정 재추출 대상 목록)

usage: python3 watch_amendments.py --oc YOUR_OC
운영: 주 1회 실행 (cron/Claude Code 스케줄). 감지된 지자체는
      fetch → extract → migrate → 게이트 → 적재 절차로 갱신.
"""
import argparse, json, pathlib, re, time, urllib.parse, urllib.request

QUERIES = [("행정기구설치규칙", "행정기구 설치 조례 시행규칙"),
           ("행정기구설치규칙", "행정기구 설치 규칙"),
           ("사무전결규칙", "사무전결처리 규칙")]

def api(oc, q, page):
    qs = urllib.parse.urlencode({"OC": oc, "type": "JSON", "target": "ordin",
                                 "query": q, "display": 100, "page": page})
    with urllib.request.urlopen(f"https://www.law.go.kr/DRF/lawSearch.do?{qs}", timeout=60) as r:
        return json.load(r)["OrdinSearch"]

def main(oc):
    reg = json.load(open("registry_national.json", encoding="utf-8"))["registry"]
    known = {}  # (org, reg_type-유사) 최신 공포일 비교는 자치법규명 기준으로 단순화
    for r in reg:
        known[r["name"]] = r["promulgated"].replace("-", "")
    changes = []
    for reg_type, q in QUERIES:
        page = 1
        while True:
            d = api(oc, q, page)
            total = int(d.get("totalCnt", 0))
            rows = d.get("law") or []
            if isinstance(rows, dict): rows = [rows]
            for it in rows:
                name, mst = it.get("자치법규명"), it.get("자치법규일련번호")
                prom = str(it.get("공포일자") or "")
                org = (it.get("지자체기관명") or "").strip()
                if re.search(r"의회|교육", name or ""): continue
                # 시군구 레벨만 감시 (시도 본청은 레지스트리 제외 대상 — 세종·제주는 별도 관리)
                parts = org.split()
                if not (len(parts) >= 2 and parts[-1][-1] in "시군구"): continue
                old = known.get(name)
                if old is None:
                    changes.append({"kind": "신규", "org": org, "name": name, "mst": mst, "promulgated": prom})
                elif prom > old:
                    changes.append({"kind": "개정", "org": org, "name": name, "mst": mst,
                                    "promulgated": prom, "old_promulgated": old})
            if page * 100 >= total: break
            page += 1
            time.sleep(0.5)
    stamp = time.strftime("%Y%m%d")
    if changes:
        out = pathlib.Path(f"amendments_{stamp}.json")
        out.write_text(json.dumps(changes, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"⚠️ 변경 {len(changes)}건 감지 → {out}")
        for c in changes[:20]:
            print(f"  [{c['kind']}] {c['org']} {c['name'][:36]} ({c.get('old_promulgated','-')}→{c['promulgated']})")
    else:
        print("변경 없음")

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--oc", required=True)
    main(p.parse_args().oc)

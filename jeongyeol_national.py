#!/usr/bin/env python3
"""전결추적 대상(없음 분류) 시군구의 사무전결규칙 → 별표에서 읍면동 사무 추출
1) classify_national.json에서 class='없음(전결추적)' 시군구 목록
2) registry_national.json의 사무전결규칙 중 (의회 제외, 최신 공포일) 선별 → 본문 JSON fetch
3) 별표 URL 수집 → annex_national의 추출 로직 재사용

usage: .venv/bin/python jeongyeol_national.py --oc YOUR_OC
"""
import argparse, json, pathlib, re, time, urllib.parse, urllib.request
import sys; sys.path.insert(0, ".")
import annex_national as ax

RAWJ = pathlib.Path("raw_jeongyeol_national"); RAWJ.mkdir(exist_ok=True)

def api(oc, mst):
    qs = urllib.parse.urlencode({"OC": oc, "type": "JSON", "target": "ordin", "MST": mst})
    with urllib.request.urlopen(f"https://www.law.go.kr/DRF/lawService.do?{qs}", timeout=60) as r:
        return json.load(r)

def main(oc):
    targets = {(r["sido"], r["gov"]) for r in json.load(open("classify_national.json", encoding="utf-8"))
               if r["class"] == "없음(전결추적)"}
    reg = json.load(open("registry_national.json", encoding="utf-8"))["registry"]
    # (sido, gov)별 사무전결규칙 최신 1건 (의회·교육 제외)
    best = {}
    for r in reg:
        if r["reg_type"] != "사무전결규칙": continue
        if re.search(r"의회|교육", r["name"] or ""): continue
        k = (r["sido"], r["gov"])
        if k not in targets: continue
        if k not in best or r["promulgated"] > best[k]["promulgated"]: best[k] = r
    print(f"대상 {len(targets)}곳 중 전결규칙 확보 {len(best)}곳")

    reports = []
    for (sido, gov), r in sorted(best.items()):
        dest = RAWJ / f"{sido}_{gov}_{r['mst']}.json"
        if not dest.exists():
            try:
                dest.write_text(json.dumps(api(oc, r["mst"]), ensure_ascii=False), encoding="utf-8")
                time.sleep(0.7)
            except Exception as e:
                print(f"[ERR fetch] {sido} {gov}: {e}"); continue
        d = json.loads(dest.read_text(encoding="utf-8")).get("LawService", {})
        byl = d.get("별표")
        annex = byl.get("별표단위") if isinstance(byl, dict) else None
        if isinstance(annex, dict): annex = [annex]
        annex_files = [{"title": a.get("별표제목"), "url": a.get("별표첨부파일명"), "fmt": a.get("별표첨부파일구분")}
                       for a in (annex or [])]
        rec = {"sido": sido, "gov": gov, "mst": r["mst"], "annex_files": annex_files,
               "reg_name": r["name"], "promulgated": r["promulgated"], "effective": r["effective"]}
        rep = ax.process_gov(rec)   # 다운로드 + 읍면동 시트/표 추출 (품질 게이트 포함)
        rep["src"] = "사무전결규칙"
        reports.append(rep)
        print(f"[{rep['status']}] {sido} {gov}: {rep['n_tasks']}건")
    pathlib.Path("jeongyeol_national_report.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [x for x in reports if x["status"] == "추출"]
    print(f"\n전결 경유 추출: {len(ok)}/{len(reports)}곳, {sum(x['n_tasks'] for x in ok)}건")

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--oc", required=True)
    main(p.parse_args().oc)

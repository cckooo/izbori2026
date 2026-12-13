#!/usr/bin/env python3
"""
Poredi biračka mesta za 27. 12. 2026. (biracka_mesta_pred.csv) sa parlamentarnim izborima 25. 10. 2026.

Za svaku opštinu se mesta iz odluke uparuju sa oktobarskim po nazivu (rapidfuzz, pohlepno, najbolji parovi prvi),
a ne po broju, jer se numeracija pomera kad se mesto ukine. Rezultat:
  isto      - isti naziv (sličnost >= 80)
  izmenjeno - upareno sa slabijom sličnošću (preimenovano, preseljeno)
  novo      - u odluci, nema ga u oktobru
  ukinuto   - u oktobru, nema ga u odluci
Opština je „pouzdana“ samo ako je pročitan broj mesta koji odluka sama navodi (izvestaj_pred.txt);
za ostale se promene ne prikazuju kao tvrdnje.

Pokretanje:  python pred_poredjenje.py 11_04_46_26.10.2026.csv  ->  pred_promene.json, pred_promene.txt
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from rapidfuzz import fuzz

import parse_odluke as po

HERE = Path(__file__).resolve().parent


def pouzdane():
    """{opština: (pročitano, navedeno)} iz izvestaj_pred.txt."""
    out = {}
    for l in (HERE / "izvestaj_pred.txt").read_text(encoding="utf-8").splitlines():
        p = [x.strip() for x in l.split(" | ")]
        if len(p) == 5 and p[1].isdigit():
            nav = p[4].split()[0]
            out[p[0]] = (int(p[1]), int(nav) if nav.isdigit() else None, int(p[2]))
    return out


def main():
    stari = po.load_results(sys.argv[1])
    novi = defaultdict(list)
    for r in csv.DictReader(open(HERE / "biracka_mesta_pred.csv", encoding="utf-8-sig", newline="")):
        novi[r["opstina"]].append(r)
    st = pouzdane()
    res, ukupno = {}, defaultdict(int)
    for op in sorted(set(stari) | set(novi)):
        nv, sv = novi.get(op, []), stari.get(op, {"bm": {}})["bm"]
        n, nav, old = st.get(op, (len(nv), None, len(sv)))
        pouz = nav is not None and n == nav
        if nav is None and n == old and n > 0:
            pouz = True          # odluka ne navodi broj, a poklapa se sa oktobrom
        cand = []
        for r in nv:
            for k, nm in sv.items():
                s = max(po.name_sim(r["naziv"], nm), po.name_sim(r["naziv"] + " " + r["adresa"], nm))
                cand.append((s, int(r["bm_broj"]), k))
        cand.sort(reverse=True)
        uz_n, uz_s, par = set(), set(), []
        for s, a, b in cand:
            if s < 45 or a in uz_n or b in uz_s:
                continue
            uz_n.add(a)
            uz_s.add(b)
            par.append((a, b, round(s)))
        isto = [p for p in par if p[2] >= 80]
        izm = [p for p in par if p[2] < 80]
        nova = sorted(int(r["bm_broj"]) for r in nv if int(r["bm_broj"]) not in uz_n)
        ukin = sorted(k for k in sv if k not in uz_s)
        res[op] = {"pouzdano": pouz, "u_odluci": n, "navedeno": nav, "u_oktobru": old, "isto": len(isto),
                   "izmenjeno": [{"novi": a, "stari": b, "sl": s, "naziv": next(x["naziv"] for x in nv if int(x["bm_broj"]) == a),
                                  "bio": sv[b]} for a, b, s in izm],
                   "novo": [{"novi": a, "naziv": next(x["naziv"] for x in nv if int(x["bm_broj"]) == a)} for a in nova],
                   "ukinuto": [{"stari": k, "naziv": sv[k]} for k in ukin]}
        ukupno["opstina"] += 1
        if pouz:
            ukupno["pouzdano"] += 1
            ukupno["mesta_pouzdano"] += n
            ukupno["isto"] += len(isto)
            ukupno["izmenjeno"] += len(izm)
            ukupno["novo"] += len(nova)
            ukupno["ukinuto"] += len(ukin)
    (HERE / "pred_promene.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    L = [f"{k}: {v}" for k, v in ukupno.items()]
    L.append("")
    for op, r in sorted(res.items(), key=lambda x: -(len(x[1]["ukinuto"]) + len(x[1]["novo"]))):
        if r["pouzdano"] and (r["ukinuto"] or r["novo"]):
            L.append(f"{op}: oktobar {r['u_oktobru']} -> {r['u_odluci']}; ukinuto {len(r['ukinuto'])}, novo {len(r['novo'])}, "
                     f"izmenjeno {len(r['izmenjeno'])}")
    (HERE / "pred_promene.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:45]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

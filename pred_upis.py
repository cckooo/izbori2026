#!/usr/bin/env python3
"""
Upisuje `const PRED={...};` u izbori2026.html: podaci za karticu „Predsednički 27. 12.“.

Za svaku opštinu: broj biračkih mesta u oktobru, broj mesta koji sama odluka OIK navodi za 27. 12. (null ako ga
nismo uspeli da pročitamo ili odluke nema) i putanje odluka na RIK-u (osnovna, pa izmene).

Ulaz: izvestaj_pred.txt (parse_pred.py), pred_dokumenti.json (pred_preuzmi.py), oktobarski CSV (argument).
Pokretanje:  python pred_upis.py 11_04_46_26.10.2026.csv [--dry-run]
"""
import json
import re
import sys
from pathlib import Path

import parse_odluke as po

HERE = Path(__file__).resolve().parent
HTML = HERE / "izbori2026.html"
PREFIX = "/extfile/sr/files/additionalDocuments/"

# prema vesti RIK-a od 13. 12. 2026. (štampanje listića); broj birača sa konferencije RIK-a 27. 12. (na dan 11. 12. bilo ih je 6.448.062)
OSNOVNO = {"birac": 6448150, "bm": 8307, "zemlja": 8226, "ino": 81, "drzave": 39, "zavodi": 29, "kim": 55,
           "jezika": 29, "kandidata": 3, "datum": "2026-12-27", "stanje": "2026-12-13"}


# Odluke koje u uvodu navode pogrešan broj, pa ih je OIK ispravio posebnim rešenjem (proverano ručno 14. 12.):
# Kuršumlija: osnovna odluka kaže 42, „Одлука о исправци“ od 08. 12. menja na 38 (u tabeli ih je 38).
ISPRAVKE = {"Куршумлија": 38}


def main():
    html = HTML.read_bytes().decode("utf-8")
    data = json.loads(re.search(r"^const DATA=(.*);(?=\r?$)", html, re.M).group(1))
    idx = {name: i for i, (name, _) in enumerate(data["opstine"])}
    ops = po.load_results(sys.argv[1])
    docs = json.loads((HERE / "pred_dokumenti.json").read_text(encoding="utf-8"))

    navedeno = {}
    for l in (HERE / "izvestaj_pred.txt").read_text(encoding="utf-8").splitlines():
        p = [x.strip() for x in l.split(" | ")]
        if len(p) == 5 and p[1].isdigit() and p[4].split()[0].isdigit():
            navedeno[p[0]] = int(p[4].split()[0])

    navedeno.update(ISPRAVKE)
    pdfs = {}                                   # opština -> [(izmena, vreme, putanja)]
    for d in docs:
        for link in d["linkovi"]:
            if PREFIX not in link:
                continue
            fajl = Path(d["fajlovi"][d["linkovi"].index(link)]) if d["fajlovi"] else Path("_")
            for t in po.doc_targets(fajl.parent.name, fajl.stem, d["naziv"], "", ops):
                izm = "ИЗМЕН" in d["naziv"].upper()
                pdfs.setdefault(t, []).append((izm, d["vreme"], link.split(PREFIX, 1)[1]))

    out, sa_odlukom = [], 0
    for op, info in sorted(ops.items(), key=lambda kv: idx.get(kv[0], 0)):
        if op not in idx:
            raise SystemExit(f"Opština {op} nije u DATA")
        lst = [p for _, _, p in sorted(pdfs.get(op, []))]
        sa_odlukom += bool(lst)
        out.append([idx[op], len(info["bm"]), navedeno.get(op), lst])
    pred = {**OSNOVNO, "o": out}
    n = sum(1 for o in out if o[2] is not None)
    raz = sum(o[2] - o[1] for o in out if o[2] is not None and o[2] != o[1])
    print(f"Opština: {len(out)}, sa odlukom: {sa_odlukom}, sa pročitanim brojem mesta: {n}, razlika zbirno: {raz:+d}")
    if "--dry-run" in sys.argv:
        return
    line = "const PRED=" + json.dumps(pred, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
    html, k = re.subn(r"^const PRED=.*;(?=\r?$)", lambda _: line, html, count=1, flags=re.M)
    if k != 1:
        html, k = re.subn(r"^(const PONOVLJENO=.*;)(\r?\n)", lambda m: m.group(1) + m.group(2) + line + m.group(2), html,
                          count=1, flags=re.M)
        if k != 1:
            raise SystemExit("Nema linije `const PONOVLJENO=...;` u HTML-u")
    tmp = HTML.with_suffix(".html.tmp")
    tmp.write_bytes(html.encode("utf-8"))
    tmp.replace(HTML)
    print("PRED upisano u", HTML.name, f"({len(line) / 1e3:.1f} kB)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

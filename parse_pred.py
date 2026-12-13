#!/usr/bin/env python3
"""
Spisak biračkih mesta za predsedničke izbore 27. 12. 2026. iz odluka OIK (pred_ocr/*.json).

Koristi iste funkcije kao parse_odluke.py (tabela -> zapisi), ali bez spajanja sa rezultatima:
oktobarski CSV služi samo da se odluka veže za opštinu (imena opština) i za proveru broja mesta.

Pokretanje:  python parse_pred.py 11_04_46_26.10.2026.csv
Izlaz:       biracka_mesta_pred.csv (opstina, bm_broj, naziv, adresa, naselja, dokument)
             izvestaj_pred.txt (po opštini: koliko mesta u odluci, koliko je bilo u oktobru)

Izmene odluke („ОДЛУКА О ИЗМЕНИ…“) nadjačavaju zapise iste opštine sa istim brojem, redom po vremenu objave.
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import parse_odluke as po

HERE = Path(__file__).resolve().parent
OCR = HERE / "pred_ocr"
DOCS = HERE / "pred_dokumenti.json"


def fallback_records(doc):
    """Zamensko čitanje kad parser ne nađe brojeve: tok redova tabele ('r') i tekstualnih linija ('t').
    Red tabele = jedno mesto (broj iz ćelije, inače prethodni + 1; red bez naziva nastavlja područje).
    Tekstualna linija koja počinje sledećim brojem i ima tekst iza njega (npr. „20 ПОЖЕШКА БР. 168“ na kraju
    strane, gde tabeli fali donja linija) otvara novo mesto; ostale linije posle mesta su njegovo područje."""
    out, last = [], 0
    for pi, pg in enumerate(doc["strane"]):
        for e in pg["elementi"]:
            if e[1] == "t":
                tx = po.clean(str(e[2]))
                m = re.match(r"^(\d{1,3})\s*[.\-:)]?\s+(\S.{2,})$", tx)
                if m and last and int(m.group(1)) == last + 1:
                    last += 1
                    out.append({"br": last, "naziv": m.group(2), "adresa": "", "naselja": "", "cilj": None,
                                "i": len(out), "izveden": True})
                elif out and pi == out[-1].get("_str", pi) and len(tx) > 3 and not tx.isdigit():
                    out[-1]["naselja"] = (out[-1]["naselja"] + " " + tx).strip()
                if out and "_str" not in out[-1]:
                    out[-1]["_str"] = pi
                continue
            if e[1] != "r":
                continue
            c = [po.clean(x) if isinstance(x, str) else "" for x in e[2]]
            if len(c) < 4:
                continue
            if re.search(r"НАЗИВ БИРАЧКОГ|АДРЕСА БИРАЧКОГ|ПОДРУЧЈЕ КОЈЕ|ПОДРУЧЈЕ БИРАЧКОГ|НАЗИВ БМ",
                         " ".join(c).upper()):
                continue                                        # zaglavlje tabele (ponavlja se na svakoj strani)
            jezgro = [x for x in c[1:] if x]
            if len(jezgro) <= 1 and out:                       # nastavak područja sa prethodne strane/reda
                out[-1]["naselja"] = (out[-1]["naselja"] + " " + " ".join(jezgro)).strip()
                continue
            broj = None
            for x in c[:3]:
                t = x.strip(" .:-_")
                if t.isdigit() and 1 <= int(t) <= 400:
                    broj = int(t)
                    break
            if broj is None or broj <= last - 1 or broj > last + 6:
                broj = last + 1                                 # broj nije pročitan ili je pogrešan
            last = broj
            tekst = [x for x in c if x and not x.strip(" .:-_").isdigit()]
            nazivi = [x for x in tekst if " - " not in x or len(x) > 20]
            area = tekst[-1] if tekst else ""
            out.append({"br": broj, "naziv": nazivi[0] if nazivi else "", "adresa": nazivi[1] if len(nazivi) > 2 else "",
                        "naselja": area, "cilj": None, "i": len(out), "izveden": True, "_str": pi})
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    ops = po.load_results(sys.argv[1])
    meta = {}
    for d in json.loads(DOCS.read_text(encoding="utf-8")):
        for f in d.get("fajlovi", []):
            meta[Path(f).name] = d
    by_op = defaultdict(list)       # opština -> [(vreme, izmena, dokument, zapis)]
    nepoznato, doc_rep, navedeno = [], [], {}
    for jf in sorted(OCR.glob("*.json")):
        doc = json.loads(jf.read_text(encoding="utf-8"))
        src = Path(doc["izvor"])
        m = meta.get(src.name, {})
        text = " ".join(str(e[2]) for p in doc["strane"][:2] for e in p["elementi"] if e[1] == "t")
        # fascikla je ime opštine iz RIK-a; po.doc_targets koristi iste nazive kao oktobarski CSV
        targets = po.doc_targets(src.parent.name, src.stem, m.get("naziv", ""), text, ops)
        recs = po.extract_records(doc, targets) if targets else []
        # parser je pročitao malo mesta, a tabela ima mnogo redova: zamensko čitanje po redosledu
        nredova = sum(1 for p in doc["strane"] for e in p["elementi"] if e[1] == "r")
        ocekivano = sum(len(ops[t]["bm"]) for t in targets) if targets else 0
        broj_prvi = len({r["br"] for r in recs if r["br"] is not None})
        if len(targets) == 1 and ocekivano and broj_prvi < ocekivano - 2:
            fb = fallback_records(doc)
            broj_fb = len({r["br"] for r in fb})
            if broj_fb > broj_prvi and broj_fb <= ocekivano + 5:
                recs = fb
        if not targets:
            nepoznato.append(src.parent.name)
        mm = re.search(r"одређује\s+се\s+(\d{1,3})\s+бирачк", text, re.I) or \
            re.search(r"(\d{1,3})\s+\(?[а-яa-z]*\)?\s*бирачк\w*\s+места\s+на\s+територији", text, re.I)
        if mm and not "ИЗМЕН" in (m.get("naziv", "") + src.stem).upper():
            navedeno[targets[0] if len(targets) == 1 else src.parent.name] = int(mm.group(1))
        izmena = "ИЗМЕН" in (m.get("naziv", "") + src.stem).upper()
        doc_rep.append((src.parent.name, src.name, doc["nacin"], targets, len(recs), izmena))
        for r in recs:
            tgt = r["cilj"] or (targets[0] if len(targets) == 1 else None)
            for t in ([tgt] if tgt else targets):
                by_op[t].append((m.get("vreme", 0), izmena, src.name, r))

    rows, rep = [], []
    for op in sorted(set(ops) | set(by_op)):
        cands = by_op.get(op, [])
        cur = {}
        # osnovna odluka pre izmena; unutar iste grupe novija nadjačava
        for vreme, izmena, dok, r in sorted(cands, key=lambda c: (c[1], c[0])):
            if r["br"] is None:
                continue
            if r["br"] not in cur or izmena or r["naselja"] or not cur[r["br"]][1]["naselja"]:
                cur[r["br"]] = (dok, r)
        old = len(ops.get(op, {"bm": {}})["bm"])
        rep.append((op, len(cur), old, navedeno.get(op)))
        for br, (dok, r) in sorted(cur.items()):
            rows.append([op, br, r["naziv"], r["adresa"], r["naselja"], dok])

    with open(HERE / "biracka_mesta_pred.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["opstina", "bm_broj", "naziv", "adresa", "naselja", "dokument"])
        w.writerows(rows)

    L = [f"Dokumenata obrađeno: {len(doc_rep)}, zapisa: {len(rows)}",
         f"Opština bez prepoznatog cilja: {sorted(set(nepoznato))}", "",
         "opština | pročitano | u oktobru | razlika | odluka navodi"]
    for op, n, old, nav in sorted(rep, key=lambda x: (x[1] - x[2], x[0])):
        greska = n == 0 or (nav is not None and nav != n) or (nav is None and abs(n - old) > 3)
        L.append(f"{op} | {n} | {old} | {n - old:+d} | {nav if nav is not None else '?'}" + ("   <-- proveri" if greska else ""))
    (HERE / "izvestaj_pred.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:4]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

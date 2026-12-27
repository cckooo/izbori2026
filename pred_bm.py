#!/usr/bin/env python3
"""
Predsednički rezultati po biračkim mestima (27. 12. 2026) -> rezultati_bm.json.

Izvor: CSV koji RIK nudi na stranici rezultata (/export-results/824732/2, otvoren u izbornoj noći). Naziv mesta sajt uzima iz BM27,
pa ovde stoji samo broj. Upisuju se obrađena mesta i mesta za koja je već objavljen zapisnik:

    {"vreme": poslednji unos, "bm": [obrađeno, ukupno],
     "o": {indeks opštine u DATA: [[broj mesta, upisani, glasali, važeći, nevažeći, Karić, Dačić, Saičić, putanja zapisnika], ...]}}

Neobrađeno mesto sa zapisnikom ima null umesto brojeva; dodatno 1 na kraju znači da se brojevi u unosu RIK-a ne slažu. Kandidati su po redosledu sa listića (kao PRED_REZ.kand).

    python pred_bm.py [--fajl sačuvan.csv] [--probno]

Pokreće se posle pred_rezultati.py. Izlazni kod: 0 = upisano ili nema promena; 1 = RIK nedostupan; 2 = podaci ne prolaze proveru
(rezultati_bm.json tada ostaje kakav je bio). Koristi samo standardnu biblioteku Pythona.
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from pred_rezultati import IZBORI, OBJAVA_OD, RIK, Provera, ime

OVDE = Path(__file__).resolve().parent
HTML, IZLAZ = OVDE / "izbori2026.html", OVDE / "rezultati_bm.json"
ZAP = "https://rik.parlament.gov.rs/extfile/sr/election_results/"  # isti početak kao RIK_BASE na sajtu
BR = ("upisani_biraci", "glasali_biraci", "vazeci_glasovi", "nevazeci_listici", "lista_1", "lista_2", "lista_3")


def preuzmi() -> str:
    for i in range(3):
        try:
            z = urllib.request.Request(f"{RIK}/export-results/{IZBORI}/2", headers={"User-Agent": "Mozilla/5.0 (izbori2026 pred_bm.py)"})
            with urllib.request.urlopen(z, timeout=60) as r:
                return r.read().decode("utf-8-sig")
        except Exception as e:  # noqa: mreža
            print(f"Pokušaj {i + 1}: {e}", file=sys.stderr)
            if i == 2:
                raise
            time.sleep(4 * (i + 1))


def procitaj(t: str, nazivi: list, rez) -> dict:
    ind = {ime(n): i for i, n in enumerate(nazivi)}
    try:
        redovi = list(csv.DictReader(t.splitlines()))
        if not 8000 <= len(redovi) <= 8700:
            raise Provera(f"redova u CSV-u: {len(redovi)}")
        o, obr, vreme, zb, vidjeno = {}, 0, "", [0, 0, 0, 0], set()
        for r in redovi:
            n = ime(r["opstina"])
            if n not in ind:
                raise Provera(f"opština koje nema na sajtu: {n}")
            i, bm, v = ind[n], int(r["bm_broj"]), [int(r[k] or 0) for k in BR]
            if (i, bm) in vidjeno:
                raise Provera(f"mesto dva puta: {n} {bm}")
            vidjeno.add((i, bm))
            if any(int(r[f"lista_{k}"] or 0) for k in range(4, 31)):
                raise Provera(f"glasovi za više od tri kandidata: {n} {bm}")
            z = (r["zapisnik_link"] or "").split("|")[-1].strip()
            z = z[len(ZAP):] if z.startswith(ZAP) else ""
            if v[1] == 0 and r["vreme_unosa_rezultata"].strip() in ("", "-"):
                if z:
                    o.setdefault(i, []).append([bm] + [None] * 7 + [z])
                continue
            # greška u unosu jednog mesta ne zaustavlja ostala, ali se takvo mesto ne prikazuje dok RIK ne ispravi
            if sum(v[4:]) != v[2] or v[1] > v[0] > 0 or abs(v[2] + v[3] - v[1]) > max(10, 0.05 * v[1]):
                print(f"Upozorenje: {n} {bm} preskočeno: {v}", file=sys.stderr)
                o.setdefault(i, []).append([bm] + [None] * 7 + [z, 1])
                continue
            obr += 1
            vreme = max(vreme, r["vreme_unosa_rezultata"].strip())
            zb = [a + b for a, b in zip(zb, [v[2] + v[3], *v[4:]])]
            o.setdefault(i, []).append([bm, *v, z])
    except (KeyError, ValueError, TypeError) as e:
        raise Provera(f"drugačiji oblik CSV-a: {type(e).__name__}: {e}")
    # kolone lista_1..3 moraju biti isti kandidati kao u zbiru za celu zemlju: udeli se porede kad ima dovoljno mesta
    if rez and obr >= 300 and rez["bm"][0] >= 300:
        uk = rez["va"] + rez["nv"]
        for (k, g, _), x in zip(rez["kand"], zb[1:]):
            if abs(g / uk - x / zb[0]) > 0.03:
                raise Provera(f"{k}: po mestima {x / zb[0]:.1%}, ukupno {g / uk:.1%}")
    return {"vreme": vreme, "bm": [obr, len(redovi)], "o": {str(i): sorted(o[i], key=lambda x: x[0]) for i in sorted(o)}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fajl", help="sačuvan CSV umesto preuzimanja")
    ap.add_argument("--izlaz", default=str(IZLAZ))
    ap.add_argument("--probno", action="store_true")
    a = ap.parse_args()
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    if not (a.fajl or a.probno) and datetime.now(timezone.utc) < OBJAVA_OD:
        print("Izborna tišina: rezultati se ne upisuju pre 27. 12. u 20:00.")
        return 0
    try:
        t = Path(a.fajl).read_text(encoding="utf-8-sig") if a.fajl else preuzmi()
    except Exception as e:  # noqa
        print("RIK nedostupan:", e, file=sys.stderr)
        return 1
    html = HTML.read_text(encoding="utf-8")
    nazivi = [x[0] for x in json.loads(re.search(r"^const DATA=(.*);\r?$", html, re.M).group(1))["opstine"]]
    rez = json.loads(re.search(r"^let PRED_REZ=(.*);\r?$", html, re.M).group(1))
    izlaz = Path(a.izlaz)
    staro = json.loads(izlaz.read_text(encoding="utf-8")) if izlaz.exists() else None
    try:
        novo = procitaj(t, nazivi, rez)
        if staro and novo["bm"][0] < 0.95 * staro["bm"][0]:
            raise Provera(f"obrađenih mesta naglo manje: {staro['bm'][0]} -> {novo['bm'][0]}")
    except Provera as e:
        print("PROVERA NIJE PROŠLA, ostaju prethodni podaci po mestima:", e, file=sys.stderr)
        return 2
    print(f"Po biračkim mestima: {novo['bm'][0]} od {novo['bm'][1]}, poslednji unos {novo['vreme']}", "(nema promena)" if novo == staro else "")
    if novo != staro and novo["bm"][0] and not a.probno:
        # jedna opština po redu: manja razlika u istoriji repozitorijuma
        j = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
        izlaz.write_text('{"vreme":%s,"bm":%s,"o":{\n%s\n}}\n' % (j(novo["vreme"]), j(novo["bm"]), ",\n".join(f'"{k}":{j(v)}' for k, v in novo["o"].items())),
                         encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

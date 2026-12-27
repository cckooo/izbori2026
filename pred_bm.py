#!/usr/bin/env python3
"""
Predsednički rezultati (27. 12. 2026) po biračkim mestima -> rezultati_bm.json, i njihov zbir po opštinama i za zemlju -> PRED_REZ u
izbori2026.html. Sve je iz istog fajla, pa se mesta, opštine i ukupno na sajtu uvek slažu.

Izvor: CSV koji RIK nudi na stranici rezultata (/export-results/824732/2, otvoren u izbornoj noći). Naziv mesta sajt uzima iz BM27,
pa ovde stoji samo broj. Upisuju se obrađena mesta i mesta za koja je već objavljen zapisnik:

    {"vreme": poslednji unos, "bm": [obrađeno, ukupno],
     "o": {indeks opštine u DATA: [[broj mesta, upisani, glasali, važeći, nevažeći, Karić, Dačić, Saičić, putanja zapisnika], ...]}}

Neobrađeno mesto sa zapisnikom ima null umesto brojeva; dodatno 1 na kraju znači da se brojevi u unosu RIK-a ne slažu
(uz upisane brojeve: samo broj glasalih se ne slaže sa listićima). Kandidati su po redosledu sa listića (kao PRED_REZ.kand).

    python pred_bm.py [--fajl sačuvan.csv] [--probno]

CSV kasni nekoliko minuta za stranicom rezultata RIK-a. Ako ne radi, ne prođe proveru ili kasni više od 20 minuta, osvezi.yml poziva
pred_rezultati.py (API: ukupno i opštine). Izlazni kod: 0 = upisano ili nema promena; 1 = RIK nedostupan; 2 = podaci ne prolaze proveru;
3 = CSV zaostaje (kad nije 0, ništa nije upisano). Koristi samo standardnu biblioteku Pythona.
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pred_rezultati import IZBORI, KAND, LINIJA, OBJAVA_OD, RIK, Provera, ime, kljuc
from pred_rezultati import preuzmi as api, procitaj as procitaj_api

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


def procitaj(t: str, nazivi: list, rez):
    """(sadržaj rezultati_bm.json, zbir u obliku PRED_REZ bez broja upisanih u zemlji)"""
    ind = {kljuc(n): i for i, n in enumerate(nazivi)}
    try:
        redovi = list(csv.DictReader(t.splitlines()))
        if not 8000 <= len(redovi) <= 8700:
            raise Provera(f"redova u CSV-u: {len(redovi)}")
        o, zbir, vreme, vidjeno = {}, {}, "", set()  # zbir: [obrađeno, mesta, upisani, glasali, važeći, nevažeći, glasovi…] kao PRED_REZ.o
        for r in redovi:
            n = ime(r["opstina"])
            if kljuc(n) not in ind:
                raise Provera(f"opština koje nema na sajtu: {n}")
            i, bm, v = ind[kljuc(n)], int(r["bm_broj"]), [int(r[k] or 0) for k in BR]
            if (i, bm) in vidjeno:
                raise Provera(f"mesto dva puta: {n} {bm}")
            vidjeno.add((i, bm))
            if any(int(r[f"lista_{k}"] or 0) for k in range(4, 31)):
                raise Provera(f"glasovi za više od tri kandidata: {n} {bm}")
            s = zbir.setdefault(i, [0] * 9)
            s[1] += 1
            z = (r["zapisnik_link"] or "").split("|")[-1].strip()
            z = z[len(ZAP):] if z.startswith(ZAP) else ""
            if v[1] == 0 and r["vreme_unosa_rezultata"].strip() in ("", "-"):
                if z:
                    o.setdefault(i, []).append([bm] + [None] * 7 + [z])
                continue
            s[0] += 1
            for k, x in enumerate(v):
                s[2 + k] += x
            vreme = max(vreme, r["vreme_unosa_rezultata"].strip())
            # zbir kandidata se ne slaže: mesto se ne prikazuje dok RIK ne ispravi (ostala idu dalje)
            if sum(v[4:]) != v[2]:
                print(f"Upozorenje: {n} {bm} preskočeno: {v}", file=sys.stderr)
                o.setdefault(i, []).append([bm] + [None] * 7 + [z, 1])
                continue
            # broj glasalih se ne slaže sa listićima (npr. upisan broj mesta): glasovi su ispravni, a sajt uz mesto piše napomenu i ne računa izlaznost
            los = v[1] > v[0] > 0 or abs(v[2] + v[3] - v[1]) > max(5, 0.02 * v[1])
            o.setdefault(i, []).append([bm, *v, z] + [1] * los)
    except (KeyError, ValueError, TypeError) as e:
        raise Provera(f"drugačiji oblik CSV-a: {type(e).__name__}: {e}")
    # kolone lista_1..3 moraju biti isti kandidati kao u zbiru za celu zemlju: udeli se porede kad ima dovoljno mesta
    uk = [sum(s[k] for s in zbir.values()) for k in range(9)]
    if rez and uk[0] >= 300 and rez["bm"][0] >= 300:
        d = rez["va"] + rez["nv"]
        for (k, g, _), x in zip(rez["kand"], uk[6:]):
            if abs(g / d - x / (uk[4] + uk[5])) > 0.03:
                raise Provera(f"{k}: po mestima {x / (uk[4] + uk[5]):.1%}, ukupno {g / d:.1%}")
    return ({"vreme": vreme, "bm": uk[:2], "o": {str(i): sorted(o[i], key=lambda x: x[0]) for i in sorted(o)}},
            {"kand": [[k[1], g, k[2]] for k, g in zip(KAND, uk[6:])], "gl": uk[3], "va": uk[4], "nv": uk[5], "bm": uk[:2], "vreme": vreme,
             "o": {str(i): zbir[i] for i in sorted(zbir) if zbir[i][0]}})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fajl", help="sačuvan CSV umesto preuzimanja")
    ap.add_argument("--izlaz", default=str(IZLAZ))
    ap.add_argument("--html", default=str(HTML))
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
    html = Path(a.html).read_bytes().decode("utf-8")
    nazivi = [x[0] for x in json.loads(re.search(r"^const DATA=(.*);\r?$", html, re.M).group(1))["opstine"]]
    rez = json.loads(LINIJA.findall(html)[0])
    izlaz = Path(a.izlaz)
    staro = json.loads(izlaz.read_text(encoding="utf-8")) if izlaz.exists() else None
    try:
        novo, zb = procitaj(t, nazivi, rez)
        if staro and novo["bm"][0] < 0.95 * staro["bm"][0]:
            raise Provera(f"obrađenih mesta naglo manje: {staro['bm'][0]} -> {novo['bm'][0]}")
        # API daje broj upisanih u celoj zemlji i pokazuje koliko CSV kasni
        try:
            uz = None if a.fajl else procitaj_api(api())
        except Exception as e:  # noqa: bez API-ja ostaje poznat broj upisanih
            print("Upozorenje: API:", e, file=sys.stderr)
            uz = None
        if uz and datetime.fromisoformat(uz["vreme"]) - datetime.fromisoformat(novo["vreme"]) > timedelta(minutes=20) and uz["bm"][0] > novo["bm"][0]:
            print(f"CSV zaostaje: {novo['vreme']} prema {uz['vreme']}", file=sys.stderr)
            return 3
        if not uz and not rez:
            raise Provera("nepoznat ukupan broj upisanih birača")
    except Provera as e:
        print("PROVERA NIJE PROŠLA, ostaju prethodni podaci:", e, file=sys.stderr)
        return 2
    zb = {"kand": zb.pop("kand"), "up": (uz or rez)["up"], **zb}
    print(f"CSV: {novo['bm'][0]} od {novo['bm'][1]} mesta, poslednji unos {novo['vreme']}", "(nema promena)" if novo == staro and zb == rez else "")
    if a.probno or not novo["bm"][0]:
        return 0
    j = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    if novo != staro:  # jedna opština po redu: manja razlika u istoriji repozitorijuma
        izlaz.write_text('{"vreme":%s,"bm":%s,"o":{\n%s\n}}\n' % (j(novo["vreme"]), j(novo["bm"]), ",\n".join(f'"{k}":{j(v)}' for k, v in novo["o"].items())),
                         encoding="utf-8", newline="\n")
    if zb != rez:
        red = "let PRED_REZ=" + j(zb).replace("<", "\\u003c") + ";"
        Path(a.html).write_bytes(LINIJA.sub(lambda _: red, html, count=1).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

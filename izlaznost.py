#!/usr/bin/env python3
"""Izlaznost tokom izbornog dana 27. 12. 2026. -> `const IZLAZNOST=[[sat, procenat, adresa vesti RIK-a], ...];` u izbori2026.html.

    python izlaznost.py 10 5,01 https://www.rik.parlament.gov.rs/vest/...   # dodaj ili ispravi presek
    python izlaznost.py --brisi 10

Broj se prepisuje iz vesti RIK-a (ručno pročitane; dok je nema, sa N1 koji prenosi konferenciju RIK-a), a skripta proverava da vest postoji i da se u njoj taj procenat pominje.
Prikaz (izlBlock u aplikaciji, izl_html u stranice_opstina.py) nestaje čim stignu prvi rezultati (PRED_REZ).
"""
import html as H
import json
import re
import sys
import urllib.request
from pathlib import Path

HTML = Path(__file__).resolve().parent / "izbori2026.html"
LINIJA = re.compile(r"^const IZLAZNOST=(.*);(?=\r?$)", re.M)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    h = HTML.read_bytes().decode("utf-8")
    m = LINIJA.findall(h)
    if len(m) != 1:
        sys.exit(f"`const IZLAZNOST=...;` u HTML-u: {len(m)} puta")
    p = {x[0]: x for x in json.loads(m[0])}
    if sys.argv[1] == "--brisi":
        p.pop(int(sys.argv[2]))
    else:
        sat, proc, url = int(sys.argv[1]), float(sys.argv[2].replace(",", ".")), sys.argv[3]
        if not (7 < sat <= 20 and 0 < proc < 100 and url.startswith(("https://www.rik.parlament.gov.rs/vest/", "https://n1info.rs/vesti/"))):
            sys.exit("Neispravan sat, procenat ili adresa")
        z = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        t = " ".join(H.unescape(re.sub(r"<[^>]+>", " ", urllib.request.urlopen(z, timeout=60).read().decode("utf-8", "replace"))).split())
        br = f"{proc:.2f}".replace(".", ",")
        nadjeno = re.search(r"(?<![\d,])" + re.escape(br.rstrip("0").rstrip(",")) + r"0*(?![\d,]\d)", t)
        if not nadjeno:
            sys.exit(f"U vesti nema broja {br}")
        print("Vest:", t[max(0, nadjeno.start() - 150):nadjeno.end() + 80])
        p[sat] = [sat, proc, url]
    niz = [p[k] for k in sorted(p)]
    if any(a[1] > b[1] for a, b in zip(niz, niz[1:])):
        sys.exit(f"Izlaznost opada: {niz}")
    red = "const IZLAZNOST=" + json.dumps(niz, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
    HTML.write_bytes(LINIJA.sub(lambda _: red, h, count=1).encode("utf-8"))
    print("Upisano:", niz)


if __name__ == "__main__":
    main()

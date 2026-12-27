#!/usr/bin/env python3
"""
Rezultati predsedničkih izbora 27. 12. 2026. (RIK, izbori 824732) -> `let PRED_REZ=...;` u izbori2026.html.

Izvor je isti API koji puni stranicu rezultata RIK-a (POST /get_results/): zbir za celu zemlju i svaka od 191 opštine
(spisak daje /get-municipalities/ po regionima; provereno na oktobarskim izborima, poklapa se u glas). Već od 26. 12. vraća
tri kandidata sa nulama. CSV (/export-results/824732/2) RIK uključuje kasnije (`allowed_download`), pa nije potreban.

    python pred_rezultati.py                   # preuzmi i upiši
    python pred_rezultati.py --probno          # samo proveri, ne upisuj
    python pred_rezultati.py --fajl odg.json   # sačuvan odgovor umesto preuzimanja (probe), uz --opstine {naziv: odgovor}

Upisuje samo ako se naziv izbora, kandidati i zbirovi slažu; inače HTML ostaje netaknut. Opština koja ne prođe proveru ili
ne stigne ne zaustavlja ostale: za nju ostaje prethodni podatak.
Izlazni kod: 0 = upisano, nema promena ili rezultata još nema; 1 = RIK nedostupan; 2 = podaci ne prolaze proveru.
Koristi samo standardnu biblioteku Pythona.
"""
import argparse
import html as H
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

RIK = "https://www.rik.parlament.gov.rs"
REGIONI = (1, 2, 3, 4, 5, 100, 101)  # 100 = zavodi, 101 = inostranstvo
IZBORI, VRSTA, NAZIV = 824732, 1, "Председнички 2026"
# redosled sa listića: (ime kod RIK-a, ime na sajtu, indeks liste u LISTS zbog boje)
KAND = [("Богољуб Карић", "Bogoljub Karić", 10), ("Ивица Дачић", "Ivica Dačić", 1), ("Радомир Саичић", "Radomir Saičić", 2)]
OBJAVA_OD = datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc)  # 20:00 u Srbiji: do tada traje izborna tišina, pa se rezultati (npr. iz inostranstva) ne objavljuju
HTML = Path(__file__).resolve().parent / "izbori2026.html"
LINIJA = re.compile(r"^let PRED_REZ=(.*);(?=\r?$)", re.M)


class Provera(Exception):
    """Podaci su stigli, ali ne prolaze proveru."""


def post(putanja: str, pokusaja: int = 3, **polja) -> str:
    telo = urllib.parse.urlencode(polja).encode()
    for i in range(pokusaja):
        try:
            z = urllib.request.Request(RIK + putanja, data=telo, headers={
                "User-Agent": "Mozilla/5.0 (izbori2026 pred_rezultati.py)", "X-Requested-With": "XMLHttpRequest",
                "Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(z, timeout=30) as r:
                return r.read().decode("utf-8")
        except Exception as e:  # noqa: mreža
            print(f"Pokušaj {i + 1}: {e}", file=sys.stderr)
            if i == pokusaja - 1:
                raise
            time.sleep(5 * (i + 1))


def preuzmi(region: int = 0, opstina: int = 0, pokusaja: int = 3) -> str:
    return post("/get_results/", pokusaja, should_update_pies=1, type=VRSTA, election_round=IZBORI,
                region=region, municipality=opstina, election_station=0)


ime = lambda s: " ".join(H.unescape(s).split())
LAT = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш", "a b v g d đ e ž z i j k l lj m n nj o p r s t ć u f h c č dž š".split()))
kljuc = lambda s: "".join(LAT.get(c, c) for c in ime(s).lower())  # poređenje naziva opština: RIK neke (zavodi) povremeno piše latinicom


def preuzmi_opstine() -> dict:
    """{naziv opštine: odgovor}; opštine koje ne stignu izostaju."""
    spisak = []
    for g in REGIONI:
        t = post("/get-municipalities/", election_type=VRSTA, election_round=IZBORI, election_region=g)
        spisak += [(g, int(v), ime(n)) for v, n in re.findall(r'<option[^>]*value="(\d+)"[^>]*>([^<]*)<', t) if v != "0"]

    def jedna(x):
        try:
            return x[2], preuzmi(x[0], x[1], 2)
        except Exception:  # noqa: mreža
            return x[2], None
    with ThreadPoolExecutor(6) as ex:
        return {n: t for n, t in ex.map(jedna, spisak) if t}


def broj(x) -> int:
    """„1.731.323“ -> 1731323"""
    s = str(x if x is not None else "").strip()
    if not re.fullmatch(r"\d+|\d{1,3}(\.\d{3})+", s):
        raise Provera(f"nije broj: {x!r}")
    return int(s.replace(".", ""))


def odgovor(t: str) -> dict:
    """Odgovor su jedan ili dva JSON objekta jedan za drugim (prvi je prazan šablon); vraća onaj sa nazivom izbora."""
    dek, i, svi = json.JSONDecoder(), 0, []
    while i < len(t):
        if t[i].isspace():
            i += 1
            continue
        try:
            d, i = dek.raw_decode(t, i)
        except ValueError:
            raise Provera(f"odgovor nije JSON: {t[i:i + 120]!r}")
        svi.append(d)
    for d in reversed(svi):
        if isinstance(d, dict) and d.get("stat_sum_numbers", {}).get("election_title") == NAZIV:
            return d
    raise Provera(f"u odgovoru nema izbora „{NAZIV}“")


def procitaj(t: str, opstina: bool = False):
    """Rezultat u obliku PRED_REZ ili None ako nijedno mesto još nije obrađeno."""
    d = odgovor(t)
    try:
        s = d["stat_sum_numbers"]
        imena = [" ".join(str(x["list_name"]).split()) for x in d["table_data"]]
        if imena != [k[0] for k in KAND]:
            raise Provera(f"drugačiji kandidati ili redosled: {imena}")
        obr, uk = broj(s["processed_stations"]), broj(s["number_of_stations"])
        if obr == 0:
            return None
        up, gl = broj(s["total_voters"]), broj(s["available"])
        glasovi = [broj(x["won_number"]) for x in d["table_data"]]
        va, nv = (broj(x) for x in d["sum_config"]["data"]["datasets"][0]["data"])
        v = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})\.? (\d\d:\d\d:\d\d)", str(s["datetime"]).strip())
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise Provera(f"drugačiji oblik odgovora: {type(e).__name__}: {e}")
    if not v:
        raise Provera(f"vreme: {s['datetime']!r}")
    if not (obr <= uk and (opstina or 8000 <= uk <= 8700)):
        raise Provera(f"broj mesta: {obr} od {uk}")
    if not ((0 <= gl if opstina else 0 < gl) and gl <= up <= 7_500_000):
        raise Provera(f"glasalo {gl} od {up}")
    # jedno pogrešno uneto mesto ne sme da zaustavi sajt celu noć: do 0,1% je upozorenje, preko toga greška
    zbir = sum(glasovi)
    if zbir != va:
        por = f"zbir kandidata {zbir} ≠ važećih {va}"
        if abs(zbir - va) > max(0.001 * va, 5):
            raise Provera(por)
        print("Upozorenje:", por, file=sys.stderr)
    if va + nv == 0 and not opstina or abs(va + nv - gl) > max(0.01 * gl, 20):
        por = f"listića u kutiji {va + nv}, a glasalo {gl}"
        if not opstina:
            raise Provera(por)
        # pogrešno unet broj glasalih na jednom mestu ne sme da zaustavi celu opštinu: udeli se računaju iz listića, koji su ispravni
        print("Upozorenje:", por, file=sys.stderr)
    return {"kand": [[k[1], g, k[2]] for k, g in zip(KAND, glasovi)], "up": up, "gl": gl, "va": va, "nv": nv,
            "bm": [obr, uk], "vreme": f"{v[3]}-{v[2]}-{v[1]} {v[4]}"}


def po_opstinama(odgovori: dict, nazivi: list, staro: dict) -> dict:
    """{indeks opštine u DATA: [obrađeno, mesta, upisani, glasali, važeći, nevažeći, glasovi po redosledu sa listića]}"""
    out, ind = dict(staro), {kljuc(n): str(i) for i, n in enumerate(nazivi)}
    nepoznate = [n for n in odgovori if kljuc(n) not in ind]
    if nepoznate:
        print("Upozorenje: opštine kojih nema na sajtu:", nepoznate, file=sys.stderr)
    for n, t in odgovori.items():
        k0 = kljuc(n)
        if k0 not in ind:
            continue
        try:
            r = procitaj(t, True)
        except Provera as e:
            print(f"Upozorenje: {n}: {e}", file=sys.stderr)
            continue
        if r is None:
            out.pop(ind[k0], None)
        else:
            out[ind[k0]] = [*r["bm"], r["up"], r["gl"], r["va"], r["nv"], *(k[1] for k in r["kand"])]
    return dict(sorted(out.items(), key=lambda x: int(x[0])))


def uporedi(novo: dict, staro):
    if not staro:
        return
    if novo["vreme"] < staro["vreme"]:
        raise Provera(f"stariji presek ({novo['vreme']}) od postojećeg ({staro['vreme']})")
    if novo["bm"][0] < 0.95 * staro["bm"][0]:
        raise Provera(f"obrađenih mesta naglo manje: {staro['bm'][0]} -> {novo['bm'][0]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fajl", help="sačuvan odgovor umesto preuzimanja")
    ap.add_argument("--opstine", help="uz --fajl: JSON {naziv opštine: odgovor}")
    ap.add_argument("--rano", action="store_true", help="upiši i pre 27. 12. u 20:00 (samo kad autor potvrdi)")
    ap.add_argument("--html", default=str(HTML))
    ap.add_argument("--probno", action="store_true")
    a = ap.parse_args()
    # pre preuzimanja: repo je javan, pa su i ispisi u GitHub Actions javni
    if not (a.fajl or a.probno or a.rano) and datetime.now(timezone.utc) < OBJAVA_OD:
        print("Izborna tišina: rezultati se ne upisuju pre 27. 12. u 20:00.")
        return 0
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    try:
        t = Path(a.fajl).read_text(encoding="utf-8") if a.fajl else preuzmi()
    except Exception as e:  # noqa
        print("RIK nedostupan:", e, file=sys.stderr)
        return 1
    try:
        novo = procitaj(t)
        if novo is None:
            print("Rezultata još nema (nijedno mesto nije obrađeno).")
            return 0
        p = Path(a.html)
        html = p.read_bytes().decode("utf-8")
        m = LINIJA.findall(html)
        if len(m) != 1:
            raise Provera(f"`let PRED_REZ=...;` u HTML-u: {len(m)} puta")
        staro = json.loads(m[0])
        uporedi(novo, staro)
        try:
            odg = json.loads(Path(a.opstine).read_text(encoding="utf-8")) if a.opstine else {} if a.fajl else preuzmi_opstine()
        except Exception as e:  # noqa: zbir se objavljuje i bez opština
            print("Upozorenje: opštine nisu preuzete:", e, file=sys.stderr)
            odg = {}
        d = re.search(r"^const DATA=(.*);(?=\r?$)", html, re.M)
        nazivi = [o[0] for o in json.loads(d.group(1))["opstine"]] if d else []
        novo["o"] = po_opstinama(odg, nazivi, (staro or {}).get("o", {}))
        zb = sum(x[0] for x in novo["o"].values())
        if zb != novo["bm"][0]:  # RIK unosi mesta i dok preuzimamo, pa mala razlika nije greška
            print(f"Upozorenje: po opštinama {zb} obrađenih mesta, ukupno {novo['bm'][0]}", file=sys.stderr)
    except Provera as e:
        print("PROVERA NIJE PROŠLA, sajt ostaje na prethodnim podacima:", e, file=sys.stderr)
        return 2
    opis = f"{novo['vreme']}, obrađeno {novo['bm'][0]} od {novo['bm'][1]} mesta"
    if novo == staro:
        print("Nema promena:", opis)
        return 0
    print("Novi rezultati:", opis, "·", ", ".join(f"{k[0]} {k[1]}" for k in novo["kand"]), "· opština:", len(novo["o"]))
    if a.probno:
        return 0
    red = "let PRED_REZ=" + json.dumps(novo, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(LINIJA.sub(lambda _: red, html, count=1).encode("utf-8"))
    tmp.replace(p)
    print("Upisano:", p.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Spisak biračkih mesta za predsedničke izbore 27. 12. 2026. (broj i naziv) iz API-ja RIK-a → const BM27 u izbori2026.html.

Upisuje samo razliku u odnosu na 25. 10. (DATA.rows): BM27.o[indeks opštine] = {x, c, d}
  c: [[broj, naziv, 1 ako pod istim brojem postoji i oktobarsko mesto (RIK ponekad ponovi broj)], ...] mesta kojih u oktobru nije bilo pod tim brojem i nazivom; d: brojevi kojih više nema
  x: 1 = brojevi mesta nisu isti kao u oktobru ili je manje od 70% naziva isto, pa se ulice iz oktobra ne vezuju za broj mesta
Opština koje nema u BM27.o ima ista mesta. Pokretanje: python bm27_upis.py [--probno]
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from pred_rezultati import IZBORI, REGIONI, VRSTA, H, ime, post

HTML = Path(__file__).parent / "izbori2026.html"
norm = lambda s: re.sub(r"[^\w]+", " ", s.upper()).strip()


def spisak():
    ops = []
    for g in REGIONI:
        t = post("/get-municipalities/", election_type=VRSTA, election_round=IZBORI, election_region=g)
        ops += [(g, v, ime(n)) for v, n in re.findall(r'<option[^>]*value="(\d+)"[^>]*>([^<]*)<', t) if v != "0"]

    def mesta(o):
        t = post("/get-election-stations/", election_type=VRSTA, election_round=IZBORI, election_region=o[0], election_municipality=o[1])
        out = []
        for s in json.loads(t)["election_stations"].values():
            m = re.match(r"\s*(\d+)\s*-\s*(.*?)\s*$", H.unescape(s), re.S)
            if not m:
                sys.exit(f"Neočekivan oblik naziva: {o[2]}: {s!r}")
            out.append((int(m[1]), " ".join(m[2].split())))
        return o[2], list(dict.fromkeys(out))  # RIK ume da isto mesto upiše dvaput (Brus 11)
    with ThreadPoolExecutor(5) as ex:
        return dict(ex.map(mesta, ops))


def main():
    html = HTML.read_bytes().decode("utf-8")
    d = json.loads(re.search(r"^const DATA=(.*);(?=\r?$)", html, re.M)[1])
    ind = {ime(o[0]): i for i, o in enumerate(d["opstine"])}
    okt = {}
    for r in d["rows"]:
        okt.setdefault(r[1], {})[r[2]] = r[3]
    novo = spisak()
    if set(novo) != set(ind):
        sys.exit(f"Opštine se ne slažu: {set(novo) ^ set(ind)}")
    uk = sum(map(len, novo.values()))
    if not 8000 <= uk <= 8700 or not all(novo.values()):
        sys.exit(f"Neočekivan broj mesta: {uk}")
    o, isto = {}, 0
    for n, m in novo.items():
        i = ind[n]
        st = okt[i]
        ostalo = {b for b, s in m if norm(st.get(b, "#")) == norm(s)}
        c = [[b, s] + [1] * (b in ostalo) for b, s in m if norm(st.get(b, "#")) != norm(s)]
        de = sorted(set(st) - {b for b, _ in m})
        isto += len(m) - len(c)
        if c or de:
            o[str(i)] = {"x": int({b for b, _ in m} != set(st) or len(c) > .3 * len(m)), "c": c, "d": de}
    val = {"vreme": datetime.now().strftime("%Y-%m-%d %H:%M"), "uk": uk, "o": dict(sorted(o.items(), key=lambda x: int(x[0])))}
    print(f"mesta {uk}, isti broj i naziv {isto}, opština sa razlikom {len(o)}, od toga sa promenjenim brojevima {sum(x['x'] for x in o.values())}")
    if "--probno" in sys.argv:
        return
    red = "const BM27=" + json.dumps(val, ensure_ascii=False, separators=(",", ":")) + ";"
    if re.search(r"^const BM27=.*;(?=\r?$)", html, re.M):
        html = re.sub(r"^const BM27=.*;(?=\r?$)", lambda _: red, html, count=1, flags=re.M)
    else:
        nl = "\r\n" if "\r\n" in html else "\n"
        m = re.search(r"^let PRED_REZ=", html, re.M)
        html = html[:m.start()] + "// biračka mesta za 27. 12: razlika u odnosu na 25. 10. (bm27_upis.py)" + nl + red + nl + html[m.start():]
    HTML.write_bytes(html.encode("utf-8"))
    print(f"Upisano ({len(red.encode()) // 1024} kB)")


if __name__ == "__main__":
    main()

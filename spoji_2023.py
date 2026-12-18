#!/usr/bin/env python3
"""
Spaja rezultate izbora 2023. (rezultati_2023.csv, iz prethodni_2023.py) sa biračkim mestima 2026.
i upisuje u izbori2026.html `const PRETHODNI={m, o, liste, fp};`:
- m: {"opština":{"broj BM":[upisani, glasali, važeći, Vučić, Dačić, nevažeći]}} za spojena biračka mesta;
- o: {"opština":[upisani, glasali, važeći, glasovi listi-naslednika redom kao `liste`, nevažeći]} za sva mesta iz 2023;
  udeli listi se na sajtu računaju od listića u kutiji (važeći + nevažeći), kao na sajtu RIK-a;
- liste: indeksi listi 2026 (od 0) koje imaju naslednika iz 2023 (NASLEDNICI ispod);
- fp: otisak prsta 2023, {"first" | indeks liste: [[polje, broj mesta], ...]}, polje = y*50 + x;
- fpx: isto bez inostranstva, zatvora i Kosova i Metohije.

Mesto 2026. se spaja 1:1 sa mestom iz 2023. u istoj opštini po nazivu i broju upisanih (pravila uz funkciju spajanja ispod),
ne više samo po istom broju mesta (13. 12.: 7.829 od 8.392 spojeno, ranije 7.110).
Na obe liste Vučićeva lista je pod brojem 1 („Србија не сме да стане“ 2023, „Уједињена Србија“ 2026); njoj se 2023. dodaju i glasovi SRS (lista 3),
koja je 2023. izašla samostalno, a 2026. je na listi Ujedinjena Srbija (`SNS_2023` ispod: [1, 3]).

    python spoji_2023.py [--dry-run] [--html putanja]   (podrazumevano izbori2026.html u ovom folderu)
"""
import csv
import difflib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HTML = Path(sys.argv[sys.argv.index("--html") + 1]) if "--html" in sys.argv else HERE / "izbori2026.html"
SRC = HERE / "rezultati_2023.csv"
SNS_2023 = [1, 3]  # liste 2023 koje se sabiraju u listu Vučić – Ujedinjena Srbija (1 = SNS, 3 = SRS)
norm = lambda s: re.sub(r"[^0-9А-Яа-яЂђЈјЉљЊњЋћЏџA-Za-z]", "", s.upper())

html = HTML.read_bytes().decode("utf-8")
data = json.loads(re.search(r"^const DATA=(.*);(?=\r?$)", html, re.M).group(1))
old = {(r["opstina"].strip(), r["bm_broj"].strip()): r for r in csv.DictReader(open(SRC, encoding="utf-8-sig"))}
old_op = {}
for (o_, n_), r_ in old.items():
    old_op.setdefault(o_, []).append(r_)

def norm_bm(s):  # naziv mesta za poređenje: bez sufiksa „ - 2“, skraćenice ujednačene
    s = re.sub(r"\s*[-–]\s*\d+\s*$", "", s.upper()).replace("ОСНОВНА ШКОЛА", "ОШ").replace("МЕСНА ЗАЈЕДНИЦА", "МЗ")
    return norm(s)

# Spajanje 1:1 u okviru opštine (izmenjeno 13. 12.: ranije samo po istom broju mesta, što je pogrešno spajalo mesta kojima se promenila
# numeracija ili naziv). Parovi (mesto 2026, mesto 2023) se prihvataju ako je: naziv isti/skoro isti, a broj upisanih se menja najviše 40 %;
# ili naziv sličan (>= 0,6) i promena do 25 %; ili naziv donekle sličan (>= 0,35) i promena do 6 %; ili isti broj mesta i promena do 6 %
# (preseljeno biračko mesto). Zatim se uzimaju najbolji parovi redom (cena: sličnost naziva, promena upisanih, isti broj), svako mesto najviše jednom.
sim_cache = {}
def sim(x, y):
    if (x, y) not in sim_cache:
        sim_cache[(x, y)] = difflib.SequenceMatcher(None, x, y).ratio()
    return sim_cache[(x, y)]

by26 = {}
for r in data["rows"]:
    if r[8]:
        by26.setdefault(data["opstine"][r[1]][0].strip(), []).append(r)
out, n_spojeno, miss = {}, 0, 0
for op, L in by26.items():
    C = old_op.get(op, [])
    cand = []
    for i, r in enumerate(L):
        for j, b in enumerate(C):
            up0 = int(b["upisani_biraci"])
            if not up0:
                continue
            du = abs(r[4] - up0) / up0
            ns = sim(norm_bm(r[3]), norm_bm(b["bm_naziv"]))
            same = str(r[2]) == b["bm_broj"].strip()
            if (ns >= .9 and du <= .4) or (ns >= .6 and du <= .25) or (ns >= .35 and du <= .06) or (same and du <= .06):
                cand.append(((1 - ns) + 2 * du + (0 if same else .15), i, j, ns, du))
    cand.sort()
    ui, uj = set(), set()
    for _, i, j, ns, du in cand:
        if i in ui or j in uj:
            continue
        ui.add(i); uj.add(j)
        a = C[j]
        up0 = int(a["upisani_biraci"])
        n_spojeno += 1
        out.setdefault(op, {})[str(L[i][2])] = [up0, int(a["glasali_biraci"]), int(a["vazeci_glasovi"]),
                                                sum(int(a[f"lista_{k}"]) for k in SNS_2023), int(a["lista_2"]), int(a["nevazeci_listici"])]
    miss += len(L) - len(ui)

print("Spojeno:", n_spojeno, "| nije spojeno:", miss)

# Zbirovi po opštini (sva mesta iz 2023, bez spajanja po BM) za liste koje imaju naslednika 2026.
# Ključ: indeks liste 2026 (od 0); vrednost: brojevi listi 2023 koje se sabiraju.
# SRS (lista 3 2023) je 2023. izašla samostalno, a 2026. je na listi Ujedinjena Srbija: njen rezultat ide u listu 0.
NASLEDNICI = {0: SNS_2023, 1: [2], 4: [6], 5: [8], 9: [9], 16: [13, 18], 6: [16]}
SPOJENE_OPSTINE = {"Градска општина Врањска Бања": "Град Врање"}  # 2026. nema posebnih rezultata
ops26 = {o[0] for o in data["opstine"]}
opagg = {}
FP_N = 50
fp = {"first": {}, **{str(k): {} for k in NASLEDNICI}}
fpx = {k: {} for k in fp}  # isto, bez inostranstva, zatvora i KiM (prekidač na sajtu)
BEZ = ("Иностранство", "Заводи", "Косово")
for a in old.values():
    op = SPOJENE_OPSTINE.get(a["opstina"].strip(), a["opstina"].strip())
    if op not in ops26:
        raise SystemExit(f"Opština iz 2023. ne postoji 2026: {op}")
    up, gl, va = int(a["upisani_biraci"]), int(a["glasali_biraci"]), int(a["vazeci_glasovi"])
    nv = int(a["nevazeci_listici"])
    votes = {i: int(a.get(f"lista_{i}") or 0) for i in range(1, 31) if f"lista_{i}" in a}
    lv = [sum(votes[i] for i in NASLEDNICI[k]) for k in NASLEDNICI]
    s = opagg.setdefault(op, [0] * (4 + len(lv)))
    for j, x in enumerate([up, gl, va, *lv, nv]):
        s[j] += x
    if up > 0 and va > 0:  # otisak prsta 2023: isto polje 2 × 2 p.p. kao na sajtu (udeo od listića u kutiji)
        x = min(FP_N - 1, int(min(1, gl / up) * FP_N))
        cell = lambda v: min(FP_N - 1, int(v / (va + nv) * FP_N)) * FP_N + x
        grids = [fp] if any(b in a["region"] for b in BEZ) else [fp, fpx]
        for grid in grids:
            c = cell(max(lv[0], *(v for i, v in votes.items() if i not in SNS_2023)))
            grid["first"][c] = grid["first"].get(c, 0) + 1
            for k, v in zip(NASLEDNICI, lv):
                c = cell(v)
                grid[str(k)][c] = grid[str(k)].get(c, 0) + 1
fp = {k: [[c, n] for c, n in sorted(v.items())] for k, v in fp.items()}
fpx = {k: [[c, n] for c, n in sorted(v.items())] for k, v in fpx.items()}
print("Opština 2023:", len(opagg), "| liste sa naslednikom (indeks 2026 <- broj 2023):", NASLEDNICI)

if "--dry-run" in sys.argv:
    sys.exit(0)
prev = {"m": out, "o": opagg, "liste": list(NASLEDNICI), "fp": fp, "fpx": fpx}
line = "const PRETHODNI=" + json.dumps(prev, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"  # `<` u podacima ne sme da zatvori <script>
html, k = re.subn(r"^const PRETHODNI=.*;(?=\r?$)", lambda _: line, html, count=1, flags=re.M)
if k != 1:  # prvi put: nova linija odmah posle STANOVNICI
    html, k = re.subn(r"^(const STANOVNICI=.*;)(\r?\n)", lambda m: m.group(1) + m.group(2) + line + m.group(2), html, count=1, flags=re.M)
    if k != 1:
        raise SystemExit("Nema linije `const STANOVNICI=...;` u HTML-u")
# ukupno za celu Srbiju 2023 (mala konstanta koja ostaje u stranici; za zbirni tekst na Pregledu)
tot = {k: sum(int(a[c]) for a in old.values()) for k, c in
       (("up", "upisani_biraci"), ("gl", "glasali_biraci"), ("va", "vazeci_glasovi"), ("nv", "nevazeci_listici"), ("v2", "lista_2"))}
tot["v1"] = sum(int(a[f"lista_{i}"]) for a in old.values() for i in SNS_2023)
line2 = "const PRETHODNI_UKUPNO=" + json.dumps(tot, separators=(",", ":")) + ";"
html, k = re.subn(r"^const PRETHODNI_UKUPNO=.*;(?=\r?$)", lambda _: line2, html, count=1, flags=re.M)
if k != 1:
    html = re.sub(r"^(const PRETHODNI=.*;)(\r?\n)", lambda m: m.group(1) + m.group(2) + line2 + m.group(2), html, count=1, flags=re.M)
HTML.write_bytes(html.encode("utf-8"))
print("PRETHODNI upisani u", HTML.name, f"({len(line) / 1e3:.0f} kB)")

#!/usr/bin/env python3
"""
Upisuje `const PRED2022BM=...;` (rezultati predsedničkih izbora 3. 4. 2022. po biračkim mestima) u izbori2026.html, odmah posle `const PRED2022`.
Izvor: pred22_tabela_sve.csv (druga sesija: ručno/mrežom pročitani zapisnici RG-2, provera zbira po opštini prema Zavodu/RZS).
Format: {"k":[8 imena],"o":{indeks opštine:{"z":1 ako se zbir opštine poklapa sa Zavodom, "m":[[bm,glasali,nevažeći,važeći,v1..v8,st,naziv,naselje,napomena?]]}}}
st: 0 pročitano, 1 jedna cifra izračunata iz zbira, 2 nije pročitano (brojevi null). Piše se u privremeni fajl i proverava pre zamene.
"""
import csv, json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
src = (HERE / "pred22_upis.py").read_text(encoding="utf-8").split("h = (HERE")[0].replace("HERE = Path(__file__).resolve().parent", "")
exec(src)  # lat, kljuc, C
HTML = HERE / "izbori2026.html"
h = HTML.read_text(encoding="utf-8")
m = re.search(r"const DATA=(\{.*?\});\n", h, re.S)
ops = [o[0] for o in json.loads(m.group(1))["opstine"]]
K = {}
for i, o in enumerate(ops):
    K[kljuc(o)] = i
K["zavodizaizvršenjezavodskihsankcija"] = K[kljuc("Заводи за извршење кривичних санкција")]
K["vranjskabanja"] = K["vranje"]
NASQ = json.loads(re.search(r"^const NASELJA=(.*);$", h, re.M).group(1))  # naselja po opštini i mestu 2026
ROWS26 = {(r[1], str(r[2])): r for r in json.loads(m.group(1))["rows"]}
nrm = lambda t: re.sub(r"[^а-яђјљњћџшa-z0-9]", "", t.lower())
def naselje(i, bm, naz, glasali):
    """Naselje iz mesta 2026. sa ISTIM brojem i ISTIM nazivom u istoj opštini; odbaci ako broj upisanih 2026. nije u verovatnom odnosu prema glasalima 2022. (0,3–1,0)."""
    r = ROWS26.get((i, str(bm)))
    if not r or nrm(r[3]) != nrm(naz): return ""
    v = NASQ.get(ops[i], {}).get(str(bm))
    if not v or not v[0]: return ""
    if glasali and r[4] and not (0.3 <= glasali / r[4] <= 1.0): return ""
    return v[0]
from collections import Counter
CN26 = Counter((r[1], nrm(r[3])) for r in ROWS26.values())
BYN26 = {(r[1], nrm(r[3])): r for r in ROWS26.values()}
def naselje2(i, naz, glasali, cnt22):
    """Drugi prolaz: isti naziv, jedinstven u opštini i 2022. i 2026. (broj mesta se razlikuje); isti uslov za broj upisanih."""
    k = (i, nrm(naz))
    if not nrm(naz) or CN26[k] != 1 or cnt22[k] != 1: return ""
    r = BYN26[k]
    v = NASQ.get(ops[i], {}).get(str(r[2]))
    if not v or not v[0] or not glasali or not r[4] or not (0.45 <= glasali / r[4] <= 1.0): return ""
    return v[0]
NAZ = {x["n"]: x["naziv"].strip().strip('"').strip() for x in json.load(open(HERE / "pred22_indeks.json", encoding="utf-8"))}  # naziv biračkog mesta iz RIK-a (ćirilica)
ST = {"procitano": 0, "izracunato": 1, "nije procitano": 2}
_R = list(csv.DictReader(open(HERE / "pred22_tabela_sve.csv", encoding="utf-8-sig"), delimiter=";"))
CN22 = Counter((K.get(r["opstina"]), nrm(NAZ.get(int(r["n"]), ""))) for r in _R)
out, brm, miss, stat = {}, 0, [], [0, 0]
for r in csv.DictReader(open(HERE / "pred22_tabela_sve.csv", encoding="utf-8-sig"), delimiter=";"):
    i = K.get(r["opstina"])
    if i is None:
        miss.append(r["opstina"]); continue
    o = out.setdefault(str(i), {"z": 1 if r["status_opstine"] == "potvrdjena" else 0, "m": []})
    o["z"] &= 1 if r["status_opstine"] == "potvrdjena" else 0
    bm = r["bm"] if r["opstina"] != "vranjskabanja" else "Vranjska Banja " + r["bm"]
    bm = int(bm) if str(bm).isdigit() else bm
    cols = ["glasali", "nevazeci", "vazeci", "Vacic", "Stojkovic", "Stamenkovic", "Ponos", "Djurdjevic Stamenkovski", "Vucic", "Jovanovic", "Obradovic"]
    v = [int(r[c]) if r[c] != "" else None for c in cols]
    st = ST[r["status_mesta"]]
    nap = r["napomena"]
    nap = re.sub(r"zbir kandidata (\d+) != vazeci (\d+) \(greska u zapisniku, upisano kako pise\)", r"zbir kandidata \1 ≠ važeći \2 (greška u zapisniku, upisano kako piše)", nap)
    nap = {"jedna cifra izracunata iz zbira (nije pouzdana)": "jedna cifra je izračunata iz zbira (nije pouzdana)", "dokument nedostaje ili je necitljiv": "dokument nedostaje ili se ne može pročitati"}.get(nap, nap)
    if v[2] is not None and (v[0] is None or v[0] < v[2]):  # „glasalo“ nula ili manje od važećih: ne prikazuje se, uz napomenu
        nap = nap or ("u zapisniku nije upisan broj glasalih" if not v[0] else f"u zapisniku je upisano {v[0]} glasalih, manje od važećih glasova")
        v[0] = None
    naz = NAZ.get(int(r["n"]), "")
    nas = naselje(i, r["bm"], naz, v[0] if v[0] else v[2]) if isinstance(bm, int) else ""
    if not nas and isinstance(bm, int): nas = naselje2(i, naz, v[0] if v[0] else v[2], CN22)
    row = [bm] + v + [st, naz, nas]
    stat[0] += 1; stat[1] += bool(nas)
    if nap and st == 0: row.append(nap)
    o["m"].append(row); brm += 1
assert not miss, miss
for o in out.values():
    o["m"].sort(key=lambda x: (isinstance(x[0], str), str(x[0]) if isinstance(x[0], str) else x[0]))
# opština sa mešanim redom (Vranje + Vranjska Banja) mora imati ceo spisak; z je loše ako je bilo koji deo loš
obj = {"k": ["Miša Vacić", "Biljana Stojković", "Branka Stamenković", "Zdravko Ponoš", "Milica Đurđević Stamenkovski",
             "Aleksandar Vučić", "Miloš Jovanović", "Boško Obradović"], "o": out}
line = "const PRED2022BM=" + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
if re.search(r"^const PRED2022BM=.*;$", h, re.M):
    h2 = re.sub(r"^const PRED2022BM=.*;$", lambda _: line, h, count=1, flags=re.M)
else:
    mm = re.search(r"^const PRED2022=.*;$", h, re.M)
    assert mm
    h2 = h[:mm.end()] + "\n" + line + h[mm.end():]
tmp = HTML.with_suffix(".tmp")
tmp.write_text(h2, encoding="utf-8")
assert tmp.read_text(encoding="utf-8") == h2
tmp.replace(HTML)
print("naselje upisano za", stat[1], "od", stat[0])
print("opština", len(out), "mesta", brm, "KB", len(line) // 1024, "potvrđenih opština", sum(o["z"] for o in out.values()))

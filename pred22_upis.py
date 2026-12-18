#!/usr/bin/env python3
"""
Pravi pred22_const.txt: jedna linija `const PRED2022={...};` sa rezultatima predsedničkih izbora 3. 4. 2022. po opštinama
(Republički zavod za statistiku, tabela 070113, pred_2022_zavod.csv), ključ je indeks opštine u DATA.opstine.
izbori2026.html se samo ČITA (spajanje po nazivu); upis u HTML radi glavna sesija sajta.
Redosled kandidata (kolone) je redosled na listiću 2022: Vacić, Stojković, Stamenković, Ponoš, Đurđević Stamenkovski, Vučić, Jovanović, Obradović.
"""
import csv, json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
C = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџшАБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШ",
             "a b v g d đ e ž z i j k l lj m n nj o p r s t ć u f h c č dž š A B V G D Đ E Ž Z I J K L Lj M N Nj O P R S T Ć U F H C Č Dž Š".split()))
lat = lambda s: "".join(C.get(c, c) for c in s)
def kljuc(s):
    s = re.sub(r"^(gradska opština|opština|grad)\s+", "", lat(s).strip(), flags=re.I)
    return re.sub(r"[^a-zšđčćž]", "", s.lower())
h = (HERE / "izbori2026.html").read_text(encoding="utf-8")
m = re.search(r"const DATA=(\{.*?\});\n", h, re.S)
ops = [o[0] for o in json.loads(m.group(1))["opstine"]]
rows = list(csv.reader(open(HERE / "pred_2022_zavod.csv", encoding="utf-8"), delimiter=";"))[1:]
Z = {}
for r in rows:
    Z.setdefault(kljuc(r[0]), {})[r[0]] = [int(x) for x in r[1:]]
ALIAS = {"zavodizaizvršenjekrivičnihsankcija": "zavodizaizvršenjezavodskihsankcija"}
# naša podela: Grad Vranje obuhvata Vranjsku Banju; Grad Užice i Požarevac bez gradskih opština (Sevojno, Kostolac su posebne)
def uzmi(o):
    k = ALIAS.get(kljuc(o), kljuc(o))
    d = Z.get(k)
    if not d: return None
    if k == "vranje": return d.get("Grad Vranje")
    if k in ("užice", "požarevac"): return next(v for n, v in d.items() if not n.startswith("Grad "))
    if k == "niš": return None
    return next(iter(d.values()))
out, miss = {}, []
for i, o in enumerate(ops):
    v = uzmi(o)
    if v is None: miss.append(o)
    else: out[str(i)] = v
tot = [int(x) for x in rows[0][1:]]
obj = {"k": ["Miša Vacić", "Biljana Stojković", "Branka Stamenković", "Zdravko Ponoš", "Milica Đurđević Stamenkovski",
             "Aleksandar Vučić", "Miloš Jovanović", "Boško Obradović"],
       "izvor": "Republički zavod za statistiku, tabela 070113 (rezultati po opštinama)", "ukupno": tot, "o": out}
s = "const PRED2022=" + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
(HERE / "pred22_const.txt").write_text(s + "\n", encoding="utf-8")
zb = [sum(v[i] for v in out.values()) for i in range(8)]
print("opština upisano", len(out), "od", len(ops), "bez para:", miss)
print("zbir po opštinama", zb, "republika", tot, "razlika", [a - b for a, b in zip(zb, tot)])

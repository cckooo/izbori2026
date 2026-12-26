#!/usr/bin/env python3
"""Provera pred_rezultati.py na lažnim odgovorima u obliku koji vraća RIK (snimljen 26. 12. 2026). Bez mreže, ispod sekunde."""
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
t = lambda n: f"{n:,}".replace(",", ".")


def odg(obr, up, gl, g, va, nv, vreme="27.12.2026 21:15:00", uk=8308):
    d = {"processed_config": {}, "sum_config": {"data": {"datasets": [{"data": [va, nv]}]}},
         "stat_sum_numbers": {"available": t(gl), "number_of_stations": t(uk), "datetime": vreme, "election_title": "Председнички 2026",
                              "allowed_download": False, "total_voters": t(up), "processed_stations": t(obr)},
         "table_data": [{"count_number": i + 1, "list_name": n, "won_number": t(x), "won_percent": 0}
                        for i, (n, x) in enumerate(zip(["Богољуб Карић", "Ивица Дачић", "Радомир Саичић"], g))]}
    prazan = {"stat_sum_numbers": {"election_title": "", "available": 0}, "table_data": []}
    return [prazan, d]


def tekst(o):
    return "".join(json.dumps(x, ensure_ascii=True) for x in o)


def main():
    lose = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        html, f = td / "p.html", td / "o.json"

        def proba(naziv, telo, izlaz, upis, staro="null"):
            nonlocal lose
            html.write_bytes(f"a\r\nlet PRED_REZ={staro};\r\nb".encode())
            f.write_text(telo, encoding="utf-8")
            r = subprocess.run([sys.executable, str(HERE / "pred_rezultati.py"), "--fajl", str(f), "--html", str(html)], capture_output=True)
            posle = html.read_bytes().decode("utf-8")
            menjano = posle != f"a\r\nlet PRED_REZ={staro};\r\nb"
            ok = r.returncode == izlaz and menjano == upis and posle.startswith("a\r\nlet PRED_REZ=") and posle.endswith(";\r\nb")
            lose += not ok
            print("ok  " if ok else "LOŠE", naziv, "" if ok else (r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")))
            return posle.split("PRED_REZ=")[1].split(";\r\n")[0]

        dobar = odg(2000, 1500000, 900000, (10000, 290000, 588000), 888000, 12000)
        s = proba("delimični rezultati", tekst(dobar), 0, True)
        d = json.loads(s)
        if d != {"kand": [["Bogoljub Karić", 10000, 10], ["Ivica Dačić", 290000, 1], ["Radomir Saičić", 588000, 2]], "up": 1500000, "gl": 900000,
                 "va": 888000, "nv": 12000, "bm": [2000, 8308], "vreme": "2026-12-27 21:15:00", "o": {}}:
            lose += 1
            print("LOŠE sadržaj", s)
        proba("isti podaci ponovo", tekst(dobar), 0, False, s)
        proba("noviji presek", tekst(odg(4000, 3000000, 1800000, (20000, 580000, 1176000), 1776000, 24000, "27.12.2026 22:15:00")), 0, True, s)
        proba("sva mesta", tekst(odg(8308, 6448062, 4000000, (40000, 1300000, 2610000), 3950000, 50000, "28.12.2026 03:00:00")), 0, True, s)
        proba("još nema rezultata", tekst(odg(0, 0, 0, (0, 0, 0), None, None, "-")), 0, False)
        proba("mala razlika u zbiru (upozorenje)", tekst(odg(2000, 1500000, 900000, (10000, 290000, 588100), 888000, 12000)), 0, True)
        proba("zbir kandidata se ne slaže", tekst(odg(2000, 1500000, 900000, (10000, 290000, 688000), 888000, 12000)), 2, False)
        proba("glasalo više od upisanih", tekst(odg(2000, 800000, 900000, (10000, 290000, 588000), 888000, 12000)), 2, False)
        proba("stariji presek", tekst(odg(2000, 1500000, 900000, (10000, 290000, 588000), 888000, 12000, "27.12.2026 20:15:00")), 2, False, s)
        proba("naglo manje mesta", tekst(odg(500, 1500000, 900000, (10000, 290000, 588000), 888000, 12000, "27.12.2026 23:15:00")), 2, False, s)
        x = copy.deepcopy(dobar); x[1]["table_data"].reverse()
        proba("drugačiji redosled kandidata", tekst(x), 2, False)
        x = copy.deepcopy(dobar); x[1]["stat_sum_numbers"]["election_title"] = "Парламентарни 2026"
        proba("drugi izbori", tekst(x), 2, False)
        x = copy.deepcopy(dobar); del x[1]["sum_config"]
        proba("nedostaje polje", tekst(x), 2, False)
        proba("HTML umesto JSON-a", "<html>503</html>", 2, False)
        proba("prazan odgovor", "", 2, False)
        # opštine: poznata, bez obrađenih mesta, pokvarena (ostaje stara) i nepoznata
        data = 'const DATA=' + json.dumps({"opstine": [["Ада", 0], ["Бач ", 0], ["Бечеј", 0], ["Врање", 0]]}, ensure_ascii=False) + ";"
        stari = json.dumps({**d, "o": {"1": [1, 9, 900, 500, 490, 10, 1, 2, 487], "2": [5, 9, 5000, 2000, 1950, 50, 50, 900, 1000]}}, ensure_ascii=False)
        html.write_bytes(f"{data}\r\nlet PRED_REZ={stari};\r\n".encode())
        f.write_text(tekst(odg(3000, 2000000, 1000000, (10000, 290000, 688000), 988000, 12000, "27.12.2026 22:00:00")), encoding="utf-8")
        g = td / "ops.json"
        g.write_text(json.dumps({"Ада": tekst(odg(10, 9000, 5000, (50, 1450, 3400), 4900, 100, uk=17)), "Бач": tekst(odg(0, 0, 0, (0, 0, 0), None, None, "-", 14)),
                                 "Бечеј": tekst(odg(6, 5000, 2000, (50, 900, 9000), 1950, 50, uk=9)), "Непозната": tekst(dobar)}, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(HERE / "pred_rezultati.py"), "--fajl", str(f), "--opstine", str(g), "--html", str(html)], capture_output=True)
        o = json.loads(html.read_bytes().decode("utf-8").split("PRED_REZ=")[1].split(";\r\n")[0])["o"]
        ok = r.returncode == 0 and o == {"0": [10, 17, 9000, 5000, 4900, 100, 50, 1450, 3400], "2": [5, 9, 5000, 2000, 1950, 50, 50, 900, 1000]}
        lose += not ok
        print("ok   opštine" if ok else f"LOŠE opštine {r.returncode} {o} {r.stderr.decode('utf-8', 'replace')}")
    print("OK" if not lose else f"NEUSPEŠNO: {lose}")
    return 1 if lose else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

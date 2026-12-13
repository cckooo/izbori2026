#!/usr/bin/env python3
"""
Preuzima odluke o određivanju biračkih mesta za predsedničke izbore 27. 12. 2026.
(RIK, izbori 824732, vrsta dokumenta 3) u pred_fajlovi/<opština>/ i piše pred_dokumenti.json.

Već preuzeti fajlovi se preskaču; pisanje ide u .tmp pa se menja posle provere veličine.
Pokretanje: python pred_preuzmi.py
"""
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "pred_fajlovi"
BASE = "https://www.rik.parlament.gov.rs"
API = BASE + "/get-additional-documents"
UA = {"User-Agent": "Mozilla/5.0 (izbori2026)", "X-Requested-With": "XMLHttpRequest"}
IZBORI = "824732"


def get(url, tries=4):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def strana(p):
    q = {"page": p, "filters[document-type]": "3", "filters[election-round]": IZBORI, "filters[municipality-id]": "",
         "filters[election_station]": "0", "filters[additional-document]": "0", "order": "2", "sort": "2",
         "election_type": "2"}
    return json.loads(get(API + "?" + urllib.parse.urlencode(q)).decode("utf-8"))


def bezbedno(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s).strip(" .")[:100] or "_"


def main():
    d = strana(1)
    n = max([int(x) for x in re.findall(r'data-page="(\d+)"', d.get("pagination", ""))] or [1])
    rec = list(d.get("records") or [])
    for p in range(2, n + 1):
        rec += strana(p).get("records") or []
    docs = []
    for r in rec:
        links = r["extfiles_link"]
        links = re.findall(r'href="([^"]+)"', links if isinstance(links, str) else " ".join(links))
        docs.append({"opstina": r.get("municipality_display_name"), "naziv": r.get("document_name"),
                     "vreme": int(r.get("datetime") or 0), "linkovi": [html.unescape(x) for x in links]})
    ok = skip = bad = 0
    for dd in docs:
        dd["fajlovi"] = []
        for l in dd["linkovi"]:
            ime = bezbedno(urllib.parse.unquote(l.rsplit("/", 1)[-1]))
            if not ime.lower().endswith(".pdf"):
                ime += ".pdf"          # skraćeno ime ne sme da izgubi ekstenziju
            # isti naziv može da postoji u više opština ili izmena: dodaj deo putanje (folder 853/451)
            deo = "_".join(l.rstrip("/").split("/")[-3:-1])
            dest = OUT / bezbedno(dd["opstina"]) / f"{deo}__{ime}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dd["fajlovi"].append(str(dest.relative_to(HERE)).replace("\\", "/"))
            if dest.exists() and dest.stat().st_size > 0:
                skip += 1
                continue
            try:
                b = get(BASE + urllib.parse.quote(l) if l.startswith("/") else l)
                if len(b) < 200:
                    raise ValueError("premali fajl")
                tmp = dest.with_suffix(dest.suffix + ".tmp")
                tmp.write_bytes(b)
                tmp.replace(dest)
                ok += 1
            except Exception as e:
                bad += 1
                print("GREŠKA", dd["opstina"], l, e, file=sys.stderr)
    tmp = HERE / "pred_dokumenti.json.tmp"
    tmp.write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(HERE / "pred_dokumenti.json")
    print(f"dokumenata {len(docs)}, novo {ok}, preskočeno {skip}, greške {bad}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

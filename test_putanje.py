#!/usr/bin/env python3
"""
Provera objavljene (izgrađene) verzije sajta sa pravim adresama: python test_putanje.py <folder>   (npr. _site)

1. Fajlovi: svaka adresa ima fajl; naslov, opis, canonical, hreflang (3 pisma + x-default), og:url, html lang; naslovi se ne ponavljaju.
2. Linkovi: svaka interna veza na uzorku stranica vodi na postojeći fajl; nema starih linkova sa ?jezik= i #.
3. Pregledač (390 i 1280 px): stranice se otvaraju bez grešaka u konzoli i bez bočnog skrola, adresa ostaje ista, naslov isti kao u fajlu;
   klik na karticu menja adresu bez ponovnog učitavanja, „nazad“ vraća, izbor pisma menja završetak adrese, stari linkovi (#mapa, ?jezik=) vode na nove adrese.
"""
import functools
import http.server
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
BASE = "https://izbori26.rs"
ERR = []


def err(m):
    ERR.append(m)
    print("GREŠKA:", m)


def file_for(path):
    p = urlsplit(path).path.strip("/")
    f = SITE / p / "index.html" if p else SITE / "index.html"
    return f if f.exists() else (SITE / p if p and (SITE / p).is_file() else None)


def check_files():
    pages = [f for f in SITE.rglob("index.html")]
    titles = {}
    n = 0
    for f in pages:
        rel = "/" + f.parent.relative_to(SITE).as_posix().strip(".") + "/"
        rel = rel.replace("//", "/")
        if rel.startswith(("/naselja", "/_")):
            continue
        h = f.read_text(encoding="utf-8")
        n += 1
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        if not t or not t.group(1).strip():
            err(f"{rel}: nema naslova")
            continue
        lang = "en" if rel.rstrip("/").endswith("/en") or rel == "/en/" else "lat" if rel.rstrip("/").endswith("/lat") or rel == "/lat/" else "cyr"
        titles.setdefault((lang, t.group(1)), []).append(rel)
        d = re.search(r'<meta name="description" content="([^"]*)"', h)
        if not d or not (40 <= len(d.group(1)) <= 330):
            err(f"{rel}: opis {'nedostaje' if not d else len(d.group(1))}")
        c = re.search(r'<link rel="canonical" href="([^"]*)"', h)
        if not c or not c.group(1).startswith(BASE + "/"):
            err(f"{rel}: canonical {c and c.group(1)}")
        alts = re.findall(r'<link rel="alternate" hreflang="([^"]*)" href="([^"]*)"', h)
        if sorted(a[0] for a in alts) != ["en", "sr-Cyrl", "sr-Latn", "x-default"]:
            err(f"{rel}: hreflang {[a[0] for a in alts]}")
        for a in alts:
            if file_for(a[1].replace(BASE, "")) is None:
                err(f"{rel}: hreflang vodi na nepostojeću adresu {a[1]}")
        ou = re.search(r'<meta property="og:url" content="([^"]*)"', h)
        if c and ou and ou.group(1) != c.group(1):
            err(f"{rel}: og:url {ou.group(1)} ≠ canonical {c.group(1)}")
        hl = re.search(r'<html[^>]* lang="([^"]*)"', h)
        want = {"cyr": "sr-Cyrl", "lat": "sr-Latn", "en": "en"}[lang]
        if not hl or hl.group(1) != want:
            err(f"{rel}: html lang {hl and hl.group(1)} umesto {want}")
        if "?jezik=" in h and rel != "/":  # početna ima skriptu za sačuvani izbor pisma (prerender.py)
            err(f"{rel}: stari link sa ?jezik=")
        if not re.search(r"<h1[ >]", h):
            err(f"{rel}: nema <h1>")
    # naslovi: isti naslov na različitim adresama samo ako su im canonical isti
    for (lang, t), paths in titles.items():
        if len(paths) > 1:
            cans = {re.search(r'<link rel="canonical" href="([^"]*)"', file_for(p).read_text(encoding="utf-8")).group(1) for p in paths}
            if len(cans) > 1:
                err(f"naslov se ponavlja ({lang}): {t[:70]} → {paths[:4]}")
    print(f"fajlovi: proverene {n} stranice")


def check_links(sample):
    seen = set()
    for rel in sample:
        f = file_for(rel)
        if f is None:
            err(f"nema fajla za {rel}")
            continue
        h = f.read_text(encoding="utf-8")
        body = re.sub(r"<script.*?</script>", "", h, flags=re.S)
        for href in re.findall(r'<a [^>]*href="([^"]+)"', body):
            if href.startswith(("http", "mailto:", "#", "data:")) and not href.startswith(BASE):
                continue
            href = href.replace(BASE, "")
            if not href.startswith("/"):
                from urllib.parse import urljoin
                href = urljoin(rel, href)
            if href in seen:
                continue
            seen.add(href)
            if file_for(href) is None:
                err(f"{rel}: link vodi na nepostojeću adresu {href}")
            if re.search(r"#(mapa|lista-|opstina/|statistika|predsednicki|mesta|okruzi|opstine|metodologija|pregled)", href):
                err(f"{rel}: stari link sa # {href}")
    print(f"linkovi: provereno {len(seen)} različitih veza")


def check_browser(srv_port):
    from playwright.sync_api import sync_playwright
    root = f"http://127.0.0.1:{srv_port}"
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        for w, hgt in ((390, 844), (1280, 800)):
            ctx = b.new_context(viewport={"width": w, "height": hgt})
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append("js: " + str(e)))
            pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" and "fonts.g" not in m.text and "ERR_" not in m.text else None)
            for path in ("/", "/lat/", "/en/", "/parlamentarni/", "/parlamentarni/en/", "/mapa/", "/mapa/lat/", "/liste/5/", "/liste/3/", "/liste/3/top/en/", "/okruzi/", "/opstine/", "/opstine/grad-novi-sad/",
                         "/opstine/grad-novi-sad/naselja/lat/", "/opstine/grad-novi-sad/p2023/", "/mesta/", "/statistika/", "/statistika/p2023/lat/", "/statistika/ponovljeno/",
                         "/predsednicki/mapa/", "/predsednicki/opstine/", "/predsednicki/opstine/grad-novi-sad/", "/predsednicki/opstine/grad-novi-sad/en/", "/predsednicki/mesta/en/", "/predsednicki/poredjenje/", "/predsednicki/izlaznost/", "/predsednicki/izlaznost/en/", "/metodologija/", "/metodologija/en/"):
                errs.clear()
                pg.goto(root + path)
                pg.wait_for_function("typeof cur!=='undefined'&&cur&&document.querySelector('main section:not([hidden])')&&document.querySelector('main section:not([hidden])').innerText.length>60", timeout=30000)
                pg.wait_for_timeout(700)
                now = pg.evaluate("location.pathname+location.search")
                if now != path:
                    err(f"{w}px {path}: adresa posle učitavanja {now}")
                f = file_for(path)
                ft = re.search(r"<title>(.*?)</title>", f.read_text(encoding="utf-8"), re.S).group(1)
                import html as H
                ft = H.unescape(ft)
                dt = pg.title()
                if dt != ft:
                    err(f"{w}px {path}: naslov u fajlu „{ft}“ ≠ u pregledaču „{dt}“")
                ov = pg.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
                if ov > 1:
                    err(f"{w}px {path}: bočni skrol {ov} px")
                if errs:
                    err(f"{w}px {path}: {errs[:3]}")
            # navigacija bez ponovnog učitavanja
            errs.clear()
            pg.goto(root + "/")
            pg.wait_for_function("document.querySelector('#pocetna .izc')", timeout=30000)
            pg.evaluate("window.__m=1")
            pg.click('#izb button[data-izb="parl"]')  # sa početne na parlamentarne bez ponovnog učitavanja
            pg.wait_for_timeout(500)
            if pg.evaluate("location.pathname") != "/parlamentarni/" or not pg.evaluate("window.__m===1"):
                err(f"{w}px klik Parlamentarni: adresa {pg.evaluate('location.pathname')}")
            pg.click('.brand')  # naziv sajta vodi na početnu
            pg.wait_for_function("document.querySelector('#pocetna .izc')", timeout=30000)
            if pg.evaluate("location.pathname") != "/":
                err(f"{w}px naziv sajta: adresa {pg.evaluate('location.pathname')}")
            pg.goto(root + "/parlamentarni/")
            pg.wait_for_function("document.querySelector('#resTbl tbody tr')", timeout=30000)
            pg.evaluate("window.__m=1")
            for tab, want in (("mapa", "/mapa/"), ("liste", "/liste/3/"), ("statistika", "/statistika/")):
                pg.click(f'#tabs button[data-tab="{tab}"]')
                pg.wait_for_timeout(500)
                if pg.evaluate("location.pathname") != want:
                    err(f"{w}px klik {tab}: adresa {pg.evaluate('location.pathname')}")
                if not pg.evaluate("window.__m===1"):
                    err(f"{w}px klik {tab}: stranica se ponovo učitala")
            pg.go_back()
            pg.wait_for_timeout(500)
            if pg.evaluate("location.pathname") != "/liste/3/":
                err(f"{w}px nazad: {pg.evaluate('location.pathname')}")
            pg.click('#lang button[data-s="lat"]')
            pg.wait_for_timeout(500)
            if pg.evaluate("location.pathname") != "/liste/3/lat/":
                err(f"{w}px pismo: {pg.evaluate('location.pathname')}")
            pg.click('#tabs button[data-tab="mapa"]')
            pg.wait_for_timeout(500)
            if pg.evaluate("location.pathname") != "/mapa/lat/":
                err(f"{w}px pismo+klik: {pg.evaluate('location.pathname')}")
            pg.evaluate("localStorage.removeItem('izbori2026.jezik')")
            # stari linkovi
            for old, new in (("/#pregled", "/parlamentarni/"), ("/#mapa", "/mapa/"), ("/?jezik=lat#mapa", "/mapa/lat/"), ("/#lista-3-top", "/liste/3/top/"), ("/#opstina/grad-novi-sad/naselja", "/opstine/grad-novi-sad/naselja/"),
                             ("/#mesta?op=grad-novi-sad&l=3", "/mesta/?op=grad-novi-sad&l=3"), ("/#predsednicki-mapa", "/predsednicki/mapa/"), ("/?jezik=en", "/en/")):
                pg.evaluate("localStorage.removeItem('izbori2026.jezik')")
                pg.goto(root + old)
                pg.wait_for_timeout(1200)
                now = pg.evaluate("location.pathname+location.search")
                if now != new:
                    err(f"{w}px stari link {old}: dobijeno {now}, očekivano {new}")
            # filter biračkih mesta ostaje u adresi
            pg.evaluate("localStorage.removeItem('izbori2026.jezik')")
            ctx.close()
        b.close()
    print("pregledač: gotovo")


def main():
    check_files()
    sample = ["/", "/lat/", "/en/", "/parlamentarni/", "/parlamentarni/lat/", "/mapa/", "/liste/3/", "/liste/", "/statistika/", "/okruzi/", "/opstine/", "/metodologija/", "/predsednicki/", "/predsednicki/lat/",
              "/predsednicki/mapa/", "/opstina/", "/opstina/grad-novi-sad/", "/opstina/grad-novi-sad/en/", "/opstine/grad-novi-sad/naselja/", "/mesta/", "/404.html"]
    check_links(sample)

    class Tih(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Tih, directory=str(SITE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        check_browser(srv.server_address[1])
    finally:
        srv.shutdown()
    print("OK" if not ERR else f"{len(ERR)} grešaka")
    sys.exit(1 if ERR else 0)


if __name__ == "__main__":
    main()

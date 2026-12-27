#!/usr/bin/env python3
"""
Prave adrese za svaku stranu sajta (umesto #): /mapa/, /liste/3/top/, /opstine/grad-cacak/naselja/, /statistika/p2023/,
/predsednicki/mapa/ ... svaka u tri verzije (ćirilica, /lat/, /en/).

Svaka adresa je pravi fajl: ista tanka stranica (kod i podaci su u deljenim fajlovima app.<otisak>.js i podaci.<otisak>.js, pa se
preuzimaju jednom) sa gotovim sadržajem te strane (naslov, opis, canonical, hreflang, zaglavlje, sadržaj, podnožje), koji kod posle
učitavanja ponovo iscrta. Sadržaj uzima iz same aplikacije otvorene u pregledaču (show(ruta)), pa je uvek isti kao na sajtu.

Pokreće se posle podeli_sajt.py, prerender.py i stranice_opstina.py (dopunjuje i sitemap.xml):

    python putanje.py [_site]

Početna strana (/) ostaje index.html iz prerender.py (ima i latinicu i engleski za sačuvani izbor pisma); ovde dobija samo hreflang.
Opštine i predsednička strana imaju posebne lake stranice (stranice_opstina.py); aplikacija im je na /opstine/<opština>/ i /predsednicki/<deo>/
sa canonical adresom ka lakoj stranici.
"""
import functools
import html as H
import http.server
import json
import multiprocessing
import re
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
BASE = "https://izbori26.rs"
LANGS = (("cyr", "sr-Cyrl", "sr_RS"), ("lat", "sr-Latn", "sr_RS"), ("en", "en", "en_GB"))
PRERENDER_SKIP = re.compile(r"^opstina/[^/]+/\w+$")  # delovi opštine (naselja, p2023): sadržaj crta kod, adresa i naslov su pravi


def shell_base():
    """index.html bez šablona za latinicu/engleski i bez skripte koja ih menja (adresa već određuje pismo)."""
    h = (SITE / "index.html").read_text(encoding="utf-8")
    h = re.sub(r'<template id="pre-[^"]*">.*?</template>', "", h, flags=re.S)
    h = re.sub(r'<script>\(function\(\)\{try\{var q=new URLSearchParams.*?</script>', "", h, flags=re.S)
    h = re.sub(r'<link rel="alternate" hreflang="[^"]*" href="[^"]*">', "", h)  # ponovno pokretanje: bez udvostručenih
    return h


def set_attr(h, pattern, value, what):
    new, n = re.subn(pattern, lambda m: m.group(1) + H.escape(value, quote=True) + m.group(2), h, count=1)
    if n != 1:
        raise RuntimeError("nije nađeno: " + what)
    return new


def compose(base, d, lang, route, canon):
    """Tanka stranica za (rutu, pismo): glava iz osnovne stranice sa naslovom/opisom/canonical/hreflang iz aplikacije + gotov sadržaj."""
    _, html_lang, og_loc = next(x for x in LANGS if x[0] == lang)
    h = re.sub(r'<html data-paths lang="[^"]*"', f'<html data-paths lang="{html_lang}"', base, count=1)
    h = re.sub(r"<title>.*?</title>", lambda m: "<title>" + H.escape(d["title"], quote=False) + "</title>", h, count=1, flags=re.S)
    for pat, key in ((r'(<meta name="description" content=")[^"]*(")', "desc"), (r'(<meta property="og:title" content=")[^"]*(")', "title"),
                     (r'(<meta property="og:description" content=")[^"]*(")', "ogd"), (r'(<meta property="og:url" content=")[^"]*(")', "canon"),
                     (r'(<meta property="og:image" content=")[^"]*(")', "img"), (r'(<meta name="twitter:title" content=")[^"]*(")', "title"),
                     (r'(<meta name="twitter:description" content=")[^"]*(")', "ogd"), (r'(<meta name="twitter:image" content=")[^"]*(")', "img"),
                     (r'(<meta property="og:locale" content=")[^"]*(")', "loc")):
        h = set_attr(h, pat, {"loc": og_loc}.get(key) or d[key], pat[:40])
    alts = "".join(f'<link rel="alternate" hreflang="{a["h"]}" href="{H.escape(a["u"], quote=True)}">' for a in d["alts"])
    h = re.sub(r'<link rel="canonical" href="[^"]*">', lambda m: f'<link rel="canonical" href="{H.escape(d["canon"], quote=True)}">' + alts, h, count=1)
    # strukturirani podaci: celoj aplikaciji (Dataset, Event) pripada samo početna strana; ostale dobijaju putanju (BreadcrumbList)
    lds = re.findall(r'<script type="application/ld\+json">.*?</script>\n?', h, flags=re.S)
    h = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', "", h, flags=re.S)
    keep = lds[0].replace('"url":"https://izbori26.rs/"', '"url":"' + d["canon"] + '"') if route == "pregled" and lds else ""  # Dataset rezultata parlamentarnih izbora pripada njihovom pregledu (Event ima laka stranica /predsednicki/)
    bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "izbori26.rs", "item": BASE + "/"},
        {"@type": "ListItem", "position": 2, "name": d["title"], "item": d["canon"]}]}
    bcs = "" if route == "pocetna" else '<script type="application/ld+json">' + json.dumps(bc, ensure_ascii=False).replace("<", "\\u003c") + '</script>\n'
    h = h.replace("<meta property=\"og:type\"", keep + bcs + '<meta property="og:type"', 1)
    # zaglavlje, sadržaj i podnožje iz aplikacije
    for tag, key in (("header", "header"), ("main", "main"), ("footer", "footer")):
        pat = rf"<{tag}(?: [^>]*)?>.*?</{tag}>"
        if not re.search(pat, h, flags=re.S):
            raise RuntimeError("nema <" + tag + ">")
        h = re.sub(pat, lambda m: d[key], h, count=1, flags=re.S)
    return h


JS_ROUTES = """() => {
  const slugs=OP.map((_,i)=>opSlug(i)),R=['pocetna','pregled','mapa','liste'];
  for(let n=1;n<=NL;n++){R.push('lista-'+n);LSUB.slice(1).forEach(k=>R.push('lista-'+n+'-'+k[0]))}
  R.push('okruzi','opstine','mesta','statistika');STAT_SUB.slice(1).forEach(k=>R.push('statistika-'+k[0]));
  PSUB_ON().slice(1).forEach(k=>R.push('predsednicki-'+k[0]));R.push('metodologija');
  slugs.forEach(s=>R.push('predsednicki-opstina/'+s));
  slugs.forEach(s=>{R.push('opstina/'+s);OSUB.slice(1).forEach(k=>R.push('opstina/'+s+'/'+k[0]))});
  return R}"""

JS_GRAB = """() => {
  fixLinks();h1fix();
  const m=document.querySelector('main').cloneNode(true);
  m.querySelectorAll('section[hidden]').forEach(s=>{s.innerHTML=''});
  m.querySelectorAll('.pager,.msort').forEach(e=>e.remove()); // kontrole strana i sortiranja rade samo uz JS
  m.querySelectorAll('template,script').forEach(e=>e.remove()); // šabloni i skripta za pismo iz prerender.py ostaju samo na početnoj strani
  const q=(s,a)=>{const e=document.querySelector(s);return e?e.getAttribute(a):''};
  return {title:document.title,desc:q('meta[name="description"]','content'),ogd:q('meta[property="og:description"]','content'),
    img:q('meta[property="og:image"]','content'),canon:q('link[rel="canonical"]','href'),
    alts:[...document.querySelectorAll('link[rel="alternate"][hreflang]')].map(e=>({h:e.hreflang,u:e.href})),
    header:document.querySelector('header.top').outerHTML,main:m.outerHTML,footer:document.querySelector('footer').outerHTML,
    text:document.querySelector('main section:not([hidden])').innerText.length}}"""


def out_path(route_href):
    p = route_href.split("?")[0].strip("/")
    return SITE / p / "index.html" if p else SITE / "index.html"


def obradi(lang, port, base):
    """Sve strane na jednom pismu, u svom pregledaču. Početnu (/) ne piše, nego vraća njen sadržaj: druga pisma u isto vreme učitavaju index.html."""
    from playwright.sync_api import sync_playwright
    written, empty, pocetna = [], [], None
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errs, pend = [], [0]
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: pend.__setitem__(0, pend[0] + 1))
        pg.on("requestfinished", lambda r: pend.__setitem__(0, pend[0] - 1))
        pg.on("requestfailed", lambda r: pend.__setitem__(0, pend[0] - 1))
        pg.goto(f"http://127.0.0.1:{port}/index.html")
        pg.wait_for_function("document.querySelectorAll('#pocetna .izc').length>0", timeout=60000)
        pg.evaluate("window.__pre=1")  # statične stranice ispisuju sva mesta 2022 (bez stranica u tabeli)
        routes = pg.evaluate(JS_ROUTES)
        pg.evaluate(f"setScript('{lang}')")
        for r in routes:
            pg.evaluate("r=>show(r)", r)
            quiet = 0
            for _ in range(100):  # sačekaj preuzimanja (mapa.json, prethodni.json…) i iscrtavanje
                pg.wait_for_timeout(40)
                quiet = quiet + 1 if pend[0] <= 0 else 0
                if quiet >= 2:
                    break
            d = pg.evaluate(JS_GRAB)
            if d["text"] < 40:
                empty.append((lang, r))
            href = pg.evaluate("([r,s])=>hrefOf(r,s)", [r, lang])
            if r == "pocetna" and lang == "cyr":  # / ostaje index.html iz prerender.py, samo dobija hreflang (upisi_pocetnu)
                pocetna = d
            else:
                f = out_path(href)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(compose(base, d, lang, r, d["canon"]), encoding="utf-8", newline="")
            written.append((r, lang, href, d["canon"]))
        b.close()
        if errs:
            raise RuntimeError(errs[0])
    return written, empty, len(routes), pocetna


def upisi_pocetnu(d):
    idx = (SITE / "index.html").read_text(encoding="utf-8")
    alts = "".join(f'<link rel="alternate" hreflang="{a["h"]}" href="{H.escape(a["u"], quote=True)}">' for a in d["alts"])
    idx = re.sub(r'<link rel="alternate" hreflang="[^"]*" href="[^"]*">', "", idx)
    idx = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', "", idx, flags=re.S)  # Dataset je na /parlamentarni/, Event na /predsednicki/
    ws = {"@context": "https://schema.org", "@type": "WebSite", "name": "izbori26.rs", "url": BASE + "/", "inLanguage": ["sr-Cyrl", "sr-Latn", "en"]}
    idx = idx.replace('<meta property="og:type"', '<script type="application/ld+json">' + json.dumps(ws, ensure_ascii=False) + '</script>\n<meta property="og:type"', 1)
    for pat, key in ((r'(<meta name="description" content=")[^"]*(")', "desc"), (r'(<meta property="og:title" content=")[^"]*(")', "title"),
                     (r'(<meta property="og:description" content=")[^"]*(")', "ogd"), (r'(<meta name="twitter:title" content=")[^"]*(")', "title"),
                     (r'(<meta name="twitter:description" content=")[^"]*(")', "ogd"),
                     (r'(<meta property="og:image" content=")[^"]*(")', "img"), (r'(<meta name="twitter:image" content=")[^"]*(")', "img")):
        idx = set_attr(idx, pat, d[key], pat[:40])  # ćirilica je podrazumevana: naslov i opis na istom pismu
    idx = idx.replace('<link rel="canonical" href="https://izbori26.rs/">', '<link rel="canonical" href="https://izbori26.rs/">' + alts, 1)
    (SITE / "index.html").write_text(idx, encoding="utf-8", newline="")


def main():
    base = shell_base()

    class Tih(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Tih, directory=str(SITE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    t0, port, pisma = time.time(), srv.server_address[1], [x[0] for x in LANGS]
    try:
        try:  # sva tri pisma u isto vreme, svako u svom procesu i pregledaču
            with ProcessPoolExecutor(len(pisma), mp_context=multiprocessing.get_context("spawn")) as ex:
                delovi = list(ex.map(obradi, pisma, [port] * len(pisma), [base] * len(pisma)))
        except Exception as e:  # npr. nestane memorije: jedno po jedno, kao ranije (sporije); prava greška stranice i tu prekida objavu
            print("UPOZORENJE: uporedna izrada nije uspela, ide jedno po jedno pismo:", str(e)[:300], file=sys.stderr)
            delovi = [obradi(x, port, base) for x in pisma]
    finally:
        srv.shutdown()
    written = [w for d in delovi for w in d[0]]
    empty = [w for d in delovi for w in d[1]]
    ruta = delovi[0][2]
    upisi_pocetnu(delovi[0][3])
    # 404.html (GitHub Pages): obična stranica sa vezama, bez aplikacije
    nf = re.sub(r"<script[^>]*src=[^>]*></script>\n?", "", base)
    nf = re.sub(r'<link rel="preload"[^>]*>', "", nf)
    nf = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', "", nf, flags=re.S)
    nf = re.sub(r'<link rel="canonical"[^>]*>|<link rel="alternate" hreflang[^>]*>', "", nf)
    nf = re.sub(r"<title>.*?</title>", "<title>Stranica nije pronađena – izbori26.rs</title>", nf, count=1, flags=re.S)
    nf = nf.replace('href="./"', 'href="/"').replace('lang="sr-Cyrl"', 'lang="sr-Latn"')
    nf = nf.replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1)
    nf = re.sub(r"<main>.*?</main>", '<main><section><h1>Stranica nije pronađena</h1><p>Adresa ne postoji ili je premeštena. '
                '<a href="/">Početna strana</a> · <a href="/mapa/">Mapa</a> · <a href="/opstina/">Rezultati po opštinama</a> · <a href="/predsednicki/">Predsednički izbori 27. 12.</a></p></section></main>', nf, count=1, flags=re.S)
    (SITE / "404.html").write_text(nf, encoding="utf-8", newline="")
    # sitemap: glavne strane aplikacije u sva tri pisma (delovi opština i jedinstvene liste ulaze samo ako imaju svoj canonical)
    sm = (SITE / "sitemap.xml").read_text(encoding="utf-8")
    have = set(re.findall(r"<loc>([^<]*)</loc>", sm))
    today = date.today().isoformat()
    add = []
    for r, lang, href, canon in written:
        if r.startswith("opstina/") or r.startswith("opstine") or r.startswith("predsednicki") and r == "predsednicki":
            continue
        u = BASE + href
        if canon == u and u not in have:
            have.add(u)
            add.append(f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n")
    for u in (BASE + "/lat/", BASE + "/en/"):
        if u not in have:
            add.append(f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n")
    sm = sm.replace("</urlset>", "".join(add) + "</urlset>")
    (SITE / "sitemap.xml").write_text(sm, encoding="utf-8")
    print(f"Adrese: {len(written)} stranica ({ruta} ruta × 3 pisma) za {time.time() - t0:.0f} s, u sitemap dodato {len(add)}")
    if empty:
        print("UPOZORENJE: prazan sadržaj:", empty[:10], "…" if len(empty) > 10 else "", file=sys.stderr)


if __name__ == "__main__":
    main()

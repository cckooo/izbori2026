#!/usr/bin/env python3
"""
Posebna stranica za svaku opštinu (za Google i za pregled linka na mrežama) u tri verzije, kao glavni sajt:
ćirilica (podrazumevano) _site/opstina/<slug>/, latinica _site/opstina/<slug>/lat/ i engleski
_site/opstina/<slug>/en/, sa rezultatima svih listi, mapom sela i tabelom naselja, plus slika za pregled linka
(og.png), spisak svih opština (_site/opstina/, lat/, en/), sitemap.xml i robots.txt.

Sadržaj se uzima iz same objavljene stranice (otvori se u pregledaču, kao u prerender.py), pa su brojevi isti
kao na sajtu; ćirilična verzija se preslovljava istom funkcijom kao na sajtu (locNode). Interaktivni prikaz
ostaje na glavnom sajtu (#opstina/<slug>).

    python stranice_opstina.py [_site]

Ako nešto ne uspe, objava ide dalje bez ovih stranica.
"""
import functools
import html as H
import http.server
import json
import re
import sys
import threading
from datetime import date
from pathlib import Path

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
BASE = "https://izbori26.rs"
LAT = str.maketrans({"č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "dj"})
# verzije stranice: podfolder u odnosu na ćiriličnu
SFX = {"cyr": "", "lat": "lat/", "en": "en/"}


def r2p(r):
    """Ruta aplikacije (nekadašnji deo iza #) u putanju; isto kao r2p u izbori2026.html."""
    q = ""
    if "?" in r:
        r, q = r.split("?", 1)
        q = "?" + q
    if r == "pocetna":
        return "/" + q
    if r == "pregled":
        return "/parlamentarni/" + q
    m = re.fullmatch(r"lista-(\d+)(?:-(\w+))?", r)
    if m:
        return f"/liste/{m[1]}/" + (m[2] + "/" if m[2] and m[2] != "osnovno" else "")
    m = re.fullmatch(r"predsednicki-opstina/([a-z0-9-]+)", r)
    if m:
        return f"/predsednicki/opstine/{m[1]}/"
    m = re.fullmatch(r"(statistika|predsednicki)-(\w+)", r)
    if m:
        return f"/{m[1]}/" + ("" if m[2] == "osnovno" else m[2] + "/")
    m = re.fullmatch(r"opstina/([a-z0-9-]+)(?:/(\w+))?", r)
    if m:
        return f"/opstine/{m[1]}/" + (m[2] + "/" if m[2] and m[2] != "rezultati" else "")
    if r == "teritorija":
        r = "opstine"
    return f"/{r}/" + q


def A(s, r):
    """Adresa u aplikaciji za rutu r na pismu s (npr. A("lat", "mapa") = /mapa/lat/)."""
    p = r2p(r)
    b, _, q = p.partition("?")
    return b + SFX[s] + ("?" + q if q else "")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower().translate(LAT)).strip("-")


def tr(s, sr, en):
    # tekst šablona: srpski latinicom (ćirilica nastaje preslovljavanjem, JS_CYR) ili engleski
    return en if s == "en" else sr

# podaci za jednu opštinu, iz stranice (na trenutnom pismu/jeziku); naselja: grupisano po r.nsl kao tabela „Po naseljima“
JS_OP = r"""i => {
  const o=OP[i],a=OP_AGG[i],rows=BY_OP[i];
  const g=new Map();for(const r of rows){const k=r.nsl||"";if(!g.has(k))g.set(k,[]);g.get(k).push(r)}
  // popis 2022 (STAN, kao u tabeli „Po naseljima“): za „X и Y“ zbir naselja
  const sp=STAN[o.full]||{},popOf=k=>{const ps=k?k.split(/, | и /).map(n=>sp[n]):[];return ps.length&&ps.every(Boolean)?ps.reduce((s,p)=>s+p[0],0):null};
  const popAll=Object.values(sp).reduce((s,p)=>s+p[0],0);
  // manje stanovnika nego upisanih: ime naselja u odluci pokriva i deo grada (npr. Љубић u Čačku), broj se ne prikazuje
  const nas=[...g].map(([k,rs])=>{const x=agg(rs),pp=popOf(k);return {name:k?T(k):U("(naselje nije utvrđeno)","(settlement unknown)"),n:rs.length,up:x.up,pop:pp&&pp>=x.up?pp:null,
    turn:x.turn,win:x.va?x.win:-1,sh:x.va?x.v[x.win]/x.d:null}}).sort((p,q)=>q.up-p.up);
  const c=cmp23([i],a);
  // opis za pretragu: brojke na početku (Google prikaže ~155 znakova), pa 2023. i popis
  const bareT=T(o.full.replace(/^(Градска општина|Град|Општина) /,"")),Ls=k=>`${LISTS[a.rank[k]].short} ${P(a.v[a.rank[k]]/a.d)}`;
  const t23=c?` (2023: ${P(c.t0)})`:"";
  const d0=a.va?U(`${bareT}, izbori 2026: ${Ls(0)}, ${Ls(1)}. Izlaznost ${P(a.turn)}${t23}.${popAll?` Popis 2022: ${N(popAll)} stanovnika.`:""} Poređenje sa 2023. i rezultati po selima.`,
    `${bareT}, 2026 election: ${Ls(0)}, ${Ls(1)}. Turnout ${P(a.turn)}${t23}.${popAll?` 2022 census: ${N(popAll)} residents.`:""} Comparison with 2023 and results by village.`):"";
  const desc=script==="cyr"?cyr(d0):d0;
  // kratko, za vrh stranice (ceo zbirni tekst je na dnu)
  const kratko=a.va?`${Ls(0)}, ${Ls(1)}. ${U("Izlaznost","Turnout")} ${P(a.turn)}${t23}.`:"";
  // zbirni tekst: ista funkcija kao u interaktivnom prikazu (opSum u izbori2026.html)
  const bareC=o.full.replace(/^(Градска општина|Град|Општина) /,""),bare=lat(bareC); // „Чачак“ bez „Град“
  const sum=opSum(i);
  return {slug:opSlug(i),name:T(o.name),full:T(o.full),bare,bareC,okrug:T(OK[o.ok].name),status:statusLine(a),sum,
    rows:listRows(a),nas:nas.map(e=>({...e,lst:e.win>=0?LISTS[e.win].short:"",c:e.win>=0?LISTS[e.win].c:"",
      shs:e.sh==null?"–":P(e.sh),ts:e.turn==null?"–":P(e.turn),ups:N(e.up),pops:e.pop?N(e.pop):"–"})),
    pop:popAll?N(popAll):"",desc,kratko,ab:ABROAD(i),c23:c?{t0:P(c.t0),t1:P(c.t1),v0:P(c.v0),v1:P(c.v1),nt0:N(c.n.t0),nt1:N(c.n.t1),nv0:N(c.n.v0),nv1:N(c.n.v1)}:null,
    top:a.va?a.rank.slice(0,4).map(k=>({n:cyr(LISTS[k].short),c:LISTS[k].c,p:a.v[k]/a.d,ps:P(a.v[k]/a.d)})):[],
    turn:a.turn==null?"–":P(a.turn),nd:a.nd,n:a.n,win:a.win>=0?LISTS[a.win].short:"",
    winp:a.win>=0&&a.va?P(a.v[a.win]/a.d):""};
}"""
# ćirilična verzija: telo stranice kroz preslovljavanje sa sajta (preskače .keep, script i style)
JS_CYR = r"""h => {const d=document.createElement('div');d.innerHTML=h;const s=script;script='cyr';locNode(d);script=s;return d.innerHTML}"""


# meni kao na glavnom sajtu: kartice vode na glavni sajt na istom pismu/jeziku; Ћир/Lat/EN prebacuju između tri
# verzije ove stranice (i pamte izbor kao na glavnom sajtu)
TABS = [("pregled", "Pregled", "Overview"), ("mapa", "Mapa", "Map"), ("liste", "Liste", "Lists"),
        ("teritorija", "Teritorija", "Territory"), ("statistika", "Statistika", "Statistics")]
MENU_CSS = """.stp h1{margin-bottom:.35rem}
#terNav{margin:0;padding:8px 0 10px;border-top:1px solid var(--line);display:flex;flex-wrap:wrap;gap:6px}
#terNav a{border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:999px;padding:9px 12px 7px;font-size:.92rem;font-weight:400;text-decoration:none}
#terNav a:hover{background:var(--hover)}#terNav a[aria-current="true"]{background:var(--accent);border-color:var(--accent);color:var(--surface);font-weight:600}
h1:has(+p>.sharebtn){display:inline-block;margin-right:16px;vertical-align:middle}h1+p:has(>.sharebtn){display:inline-block;vertical-align:middle;margin:0}
@media(max-width:720px){h1:has(+p>.sharebtn){display:block;margin-right:0}h1+p:has(>.sharebtn){display:block;margin:2px 0 8px}}
.sharebtn{display:inline-flex;align-items:center;gap:7px}.sharebtn .ico{flex:none}
nav a{border-bottom:3px solid transparent;padding:14px 12px 11px;white-space:nowrap;color:var(--muted);font-weight:600;text-decoration:none}
.sub nav a{padding:9px 12px 7px;font-size:.92rem}@media(max-width:430px){#tabs a{padding-left:8px;padding-right:8px;font-size:.93rem}}
nav a[aria-current="page"]{color:var(--ink);border-bottom-color:var(--accent)} nav a:hover{color:var(--ink)} .brand{text-decoration:none;color:inherit}
.stp h1{font-size:1.4rem;line-height:1.25} .stp h2{font-size:1.05rem} /* kao na glavnom sajtu: naslov kao h2 kartice, delovi kao h3 */
@media (max-width:720px){table.cards td[data-l="Leading list"]{grid-column:1/-1}}"""
SAVE = """onclick="try{localStorage.setItem('izbori2026.jezik','%s')}catch(e){}\""""


def rel(s):
    # put od verzije s do svake od tri verzije iste stranice
    up = "" if s == "cyr" else "../"
    return {k: (up + v) or "./" for k, v in SFX.items()}


def head_js(s):
    # posetilac koji je izabrao drugo pismo/jezik (ovde ili na glavnom sajtu) odmah dobija svoju verziju
    return (f'<script>try{{var j=localStorage.getItem("izbori2026.jezik"),m={json.dumps(rel(s))};'
            f'if(j&&j!=="{s}"&&m[j])location.replace(m[j]+location.hash)}}catch(e){{}}</script>')


ICON_SHARE = '<svg class="ico" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></g></svg>'


def share_btn(s):
    """Dugme „Kopiraj link“ kao na glavnom sajtu: deli adresu ove stranice (na telefonu sistemski izbor, inače kopira)."""
    lab, done = tr(s, "Kopiraj link", "Copy link"), tr(s, "Link kopiran", "Link copied")
    return (f'<p style="margin:2px 0 8px"><button type="button" class="btn ghost sharebtn" id="shb">{ICON_SHARE}<span>{lab}</span></button><span id="shok" hidden>{done}</span></p>'
            '<script>(function(){var b=document.getElementById("shb"),l=b.lastChild;b.onclick=function(){var u=location.origin+location.pathname;'
            'if(navigator.share&&matchMedia("(max-width:720px)").matches){navigator.share({title:document.title,url:u}).catch(function(){});return}'
            f'(navigator.clipboard?navigator.clipboard.writeText(u):Promise.reject()).then(function(){{var o=l.textContent;l.textContent=document.getElementById("shok").textContent;setTimeout(function(){{l.textContent=o}},1800)}},function(){{prompt("URL",u)}})}}}})()</script>')


BUILD_SAJT = ""  # „2026-12-14 00:53“, vreme poslednje izmene sajta (iz index.html, upisuje podeli_sajt.py)


def footer_html(s, pred=False, vreme=""):
    """Podnožje kao na glavnom sajtu (autor, vreme izmene, kontakt, linkovi), da se stranice ne razlikuju."""
    t = functools.partial(tr, s)
    izm = ""
    m = re.match(r"(\d+)-(\d+)-(\d+) (\d+:\d+)", BUILD_SAJT or "")
    if m:
        y, mo, d, hm = m.groups()
        izm = t(f"Poslednja izmena sajta: {int(d)}. {int(mo)}. {y}. u {hm}", f"Site last updated: {int(d)}/{int(mo)}/{y}, {hm}")
    parts = [t("Autor: Rako Smiljanić", "Author: Rako Smiljanić"), izm,
             t("Kontakt: ", "Contact: ") + '<a class="keep" href="mailto:izbori26.rs@gmail.com">izbori26.rs@gmail.com</a>',
             f'<a href="{A(s, "metodologija")}">{t("O sajtu i metodologija", "About and methodology")}</a>',
             f'<a href="/opstina/{SFX[s]}">{t("Rezultati po opštinama", "Results by municipality")}</a>',
             f'<a href="/predsednicki/{SFX[s]}">{t("Predsednički izbori 27. 12.", "Presidential election, 27 Dec")}</a>']
    izvor = t("Izvor podataka: Republička izborna komisija, rezultati po biračkim mestima. Nazivi i redosled listi (1–18) prema zbirnoj izbornoj listi na sajtu RIK-a. Privremeni, neslužbeni prikaz za analizu.",
              "Source: Republic Electoral Commission (RIK), results by polling station. List names and order (1–18) follow the RIK consolidated electoral list. Provisional, unofficial presentation for analysis.")
    if pred:  # predsednička strana: svoj izvor i vreme unosa, kao podnozje() na sajtu
        izvor = t(f"Izvor podataka: Republička izborna komisija, rezultati predsedničkih izbora 27. 12. 2026. po biračkim mestima{', unos do ' + vreme if vreme else ''}. Privremeni, neslužbeni prikaz.",
                  f"Source: Republic Electoral Commission (RIK), 27 December 2026 presidential election results by polling station{', entered up to ' + vreme if vreme else ''}. Provisional, unofficial presentation.")
        parts[4:] = [f'<a href="{A(s, k)}">{t(a, b)}</a>' for k, a, b in PTABS] + [f'<a href="{A(s, "pregled")}">{t("Parlamentarni izbori", "Parliamentary election")}</a>']
    return f'<footer><p>{izvor}</p><p>' + " · ".join(x for x in parts if x) + '</p></footer>'


PTABS = [("predsednicki", "Pregled", "Overview"), ("predsednicki-mapa", "Mapa", "Map"), ("predsednicki-opstine", "Opštine", "Municipalities"), ("predsednicki-mesta", "Biračka mesta", "Polling stations"), ("predsednicki-izlaznost", "Izlaznost", "Turnout"),
         ("predsednicki-poredjenje", "Sa 25. 10.", "Vs. 25 Oct"), ("predsednicki-p2022", "Sa 2022.", "Vs. 2022")]


OBAV = {}  # obaveštenje o ponovnom glasanju 10. 1. (samo predsedničke stranice), po pismu (uzima se iz objavljene stranice, vidi main)


def header(s, pred=False):
    # pred: stranica predsedničkih izbora (podmeni kao na glavnom sajtu, „Pregled“ je ova stranica)
    tabs, sel = (PTABS, "predsednicki") if pred else (TABS, "teritorija")
    nav = "".join(f'<a href="{A(s, k)}"' + (' aria-current="page"' if k == sel else "") + f">{tr(s, sr, en)}</a>" for k, sr, en in tabs)
    ter = "" if pred else (f'<nav id="terNav" class="subnav" aria-label="{tr(s, "Teritorija", "Territory")}">'
                           + "".join(f'<a href="{A(s, k)}"' + (' aria-current="true"' if k == "opstine" else "") + f">{tr(s, sr, en)}</a>"
                                     for k, sr, en in (("okruzi", "Okruzi", "Districts"), ("opstine", "Opštine", "Municipalities"), ("mesta", "Biračka mesta", "Polling stations")))
                           + "</nav>")
    m = rel(s)
    lang = "".join(f'<a aria-pressed="true" href="#">{lab}</a>' if k == s else f'<a href="{m[k]}" {SAVE % k}>{lab}</a>'
                   for k, lab in (("cyr", "Ћир"), ("lat", "Lat"), ("en", "EN")))
    # ako je izbor već sačuvan, linkovi na glavni sajt bez ?jezik= (ostaje izbor posetioca)
    # zaglavlje kao na glavnom sajtu: izbor izbora (kartice prvog nivoa), ispod njih kartice parlamentarnih izbora;
    # stranica opštine prikazuje rezultate parlamentarnih izbora
    izb = (f'<div class="izb2" id="izb" role="group" aria-label="{tr(s, "Izbori", "Elections")}">'
           f'<a href="{A(s, "predsednicki")}"' + (' aria-pressed="true"' if pred else "") + f'>{tr(s, "Predsednički 27. 12.", "Presidential 27 Dec")}</a>'
           f'<a href="{A(s, "pregled")}"' + ("" if pred else ' aria-pressed="true"') + f'>{tr(s, "Parlamentarni 25. 10.", "Parliamentary 25 Oct")}</a></div>')
    return (f'<header class="top"><div class="top-in"><a class="brand" href="{A(s, "pocetna")}">{tr(s, "Izbori u Srbiji 2026", "Serbia elections 2026")}</a>'
            f'{izb}<div class="seg keep" id="lang" role="group" aria-label="{tr(s, "Jezik i pismo", "Language")}">{lang}</div></div>'
            f'<div class="sub"><div class="sub-in"><nav id="tabs" aria-label="{tr(s, "Pregledi", "Views")}">{nav}</nav>{ter}</div></div></header>'
            + (OBAV.get(s, "") if pred else "") +
            '<script>'
            # kao na glavnom sajtu: izabrana kartica u vidnom polju, bledi prelaz dok ima još kartica sa strane
            '(function(){var n=document.getElementById("tabs"),s=n.querySelector("[aria-current=page]");'
            'function h(){n.classList.toggle("more-r",n.scrollLeft+n.clientWidth<n.scrollWidth-4);n.classList.toggle("more-l",n.scrollLeft>4)}'
            'if(s&&n.scrollWidth>n.clientWidth)n.scrollLeft=s.offsetLeft-n.offsetLeft-(n.clientWidth-s.offsetWidth)/2;h();'
            'n.addEventListener("scroll",h,{passive:true});window.addEventListener("resize",h)})()</script>')


def alt_links(path):
    # ista stranica na tri verzije (Google prikazuje onu na pismu/jeziku pretrage)
    return (f'<link rel="alternate" hreflang="sr-Cyrl" href="{BASE}{path}"><link rel="alternate" hreflang="sr-Latn" href="{BASE}{path}lat/">'
            f'<link rel="alternate" hreflang="en" href="{BASE}{path}en/"><link rel="alternate" hreflang="x-default" href="{BASE}{path}">')


def html_lang(s):
    return {"cyr": "sr-Cyrl", "lat": "sr-Latn", "en": "en"}[s]


def page(op, s, css, fonts, snap, map_svg, legend, okr_links):
    # op: podaci na pismu/jeziku stranice; latinični tekst šablona u ćiriličnoj verziji preslovljava JS_CYR (u main)
    e = H.escape
    t = functools.partial(tr, s)
    path = f"/opstina/{op['slug']}/"
    url = BASE + path + SFX[s]
    if s == "cyr":
        title = f"Резултати избора 2026: {op['bareC']} ({op['bare']}) – по бирачким местима и селима"
        desc = op["desc"] or f"Парламентарни избори 2026, {op['full']} ({op['okrug']}): резултати по насељима и бирачким местима."
    elif s == "en":
        title = f"2026 Serbian election results: {op['bare']} ({op['bareC']}) – by polling station and village"
        desc = op["desc"] or f"2026 parliamentary election, {op['full']} ({op['okrug']}): results by settlement and polling station."
    else:
        title = f"Rezultati izbora 2026: {op['bare']} ({op['bareC']}) – po biračkim mestima i selima"
        desc = op["desc"] or f"Parlamentarni izbori 2026, {op['full']} ({op['okrug']}): rezultati po naseljima i biračkim mestima."
    ab = op["ab"]  # inostranstvo: države umesto naselja, bez popisa
    unit = t("Država", "Country") if ab else t("Naselje", "Settlement")
    hb, hp, hu, ht, hw = t("Biračkih mesta", "Polling stations"), t("Stanovnika (2022)", "Population (2022)"), t("Upisano", "Registered"), \
        t("Izlaznost", "Turnout"), t("Prva lista", "Leading list")
    rows = [
        f'<tr><td class="ttl" data-l="{unit}"><b>{e(x["name"])}</b></td><td class="num" data-l="{hb}">{x["n"]}</td>'
        + ("" if ab else f'<td class="num" data-l="{hp}">{x["pops"]}</td>') +
        f'<td class="num" data-l="{hu}">{x["ups"]}</td><td class="num" data-l="{ht}">{x["ts"]}</td>'
        f'<td data-l="{hw}">' + (f'<span class="sw" style="background:{x["c"]}"></span>{e(x["lst"])} {x["shs"]}' if x["lst"] else "–")
        + "</td></tr>" for x in op["nas"]]
    thead = (f'<thead><tr><th>{unit}</th><th class="num">{hb}</th>{"" if ab else f"<th class=num>{hp}</th>"}'
             f'<th class="num">{hu}</th><th class="num">{ht}</th><th>{hw}</th></tr></thead>')
    # prvih 15 odmah, ostala na klik (details: bez JavaScript-a, Google vidi sva); stranica na telefonu inače ima 10.000+ px
    nas_tbl = f'<div class="tw"><table class="cards">{thead}<tbody>{"".join(rows[:15])}</tbody></table></div>'
    if len(rows) > 15:
        nas_tbl += (f'<details class="more"><summary class="btn ghost">{t("Prikaži sve", "Show all")} ({len(rows)})</summary>'
                    f'<div class="tw"><table class="cards">{thead}<tbody>{"".join(rows[15:])}</tbody></table></div></details>')
    nas_tbl = f'<div class="nast">{nas_tbl}</div>'
    c = op["c23"]
    cmp = (f'<div class="block"><h2>{t("Poređenje sa izborima 2023.", "Comparison with the 2023 election")}</h2><div class="tw"><table class="cards"><thead><tr><th></th>'
           f'<th class="num">2023</th><th class="num">2026</th></tr></thead><tbody>'
           f'<tr><td class="ttl" data-l=""><b>{ht}</b></td><td class="num" data-l="2023">{c["t0"]} ({c["nt0"]})</td><td class="num" data-l="2026">{c["t1"]} ({c["nt1"]})</td></tr>'
           f'<tr><td class="ttl" data-l=""><b>{t("Lista Aleksandra Vučića", "Aleksandar Vučić list")}</b></td><td class="num" data-l="2023">{c["v0"]} ({c["nv0"]})</td><td class="num" data-l="2026">{c["v1"]} ({c["nv1"]})</td></tr>'
           f'</tbody></table></div><p class="note">{t("U zagradi je broj glasalih, odnosno glasova za listu. Izvor za 2023: RIK, rezultati po biračkim mestima.", "In brackets: number of voters, or votes for the list. Source for 2023: RIK, results by polling station.")} '
           f'{t("Više u delu", "More in")} <a href="{A(s, "opstina/" + op["slug"] + "/p2023")}">{t("Poređenje sa 2023.", "Compared with 2023")}</a></p></div>') if c else ""
    pop = (" " + t(f"Po popisu 2022. ima {op['pop']} stanovnika.", f"Population (2022 census): {op['pop']}.")) if op["pop"] else ""
    # strukturisani podaci za Google: skup podataka (izbori 2026, poređenje sa 2023, popis 2022)
    ld = json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": title, "description": desc, "url": url,
                     "inLanguage": html_lang(s),
                     "keywords": [f"izbori 2026 {op['bare']}", f"rezultati izbora {op['bare']}", "rezultati po selima", "biračka mesta",
                                  "izbori 2023", "popis stanovništva 2022"] if s != "en" else
                                 [f"Serbia election 2026 {op['bare']}", f"{op['bare']} election results", "results by village", "polling stations",
                                  "2023 election", "2022 census"],
                     "temporalCoverage": "2023/2026", "spatialCoverage": {"@type": "Place", "name": f"{op['full']}, {t('Srbija', 'Serbia')}"},
                     "variableMeasured": ["izlaznost", "glasovi po izbornim listama", "izlaznost i rezultati 2023.", "broj stanovnika (popis 2022)"] if s != "en" else
                                         ["turnout", "votes by electoral list", "2023 turnout and results", "population (2022 census)"],
                     "isBasedOn": ["https://www.rik.parlament.gov.rs/542645/rezultati/", "https://www.stat.gov.rs/"],
                     "isPartOf": {"@type": "WebSite", "name": "izbori26.rs", "url": BASE + "/"},
                     "creator": {"@type": "Organization", "name": "izbori26.rs", "url": BASE + "/"}},
                    ensure_ascii=False).replace("<", "\\u003c")
    app = A(s, "opstina/" + op["slug"])
    home = "/opstina/" + SFX[s]
    if map_svg and ab:
        mapb = (f'<div class="block"><h2>{t("Mapa: gradovi u Evropi, ko je prvi", "Map: cities in Europe, who came first")}</h2><div class="lgd maplgd">{legend}</div><div class="mapwrap">{map_svg}</div>'
                f'<p class="note">{t("Krug je grad sa biračkim mestima, veličina prati broj glasalih.", "Each circle is a city with polling stations; size follows the number of voters.")} '
                f'{t("Granice", "Boundaries")}: <span class="keep">Natural Earth</span>.</p></div>')
    elif map_svg:
        mapb = (f'<div class="block"><h2>{t("Mapa sela: ko je prvi", "Village map: who came first")}</h2><div class="lgd maplgd">{legend}</div><div class="mapwrap">{map_svg}</div>'
                f'<p class="note">{t("Bleđa boja znači tesniju pobedu. Granice: ©", "A paler colour means a closer win. Boundaries: ©")} <span class="keep">OpenStreetMap</span> '
                f'{t("saradnici", "contributors")} (<span class="keep">ODbL</span>).</p></div>')
    else:
        mapb = ""
    nash = (f'<div class="block"><h2>{t("Rezultati po državama", "Results by country")}</h2><p class="note">{t("Biračka mesta sabrana po državi, poređano po broju upisanih birača.", "Polling stations summed by country, sorted by registered voters.")}</p>' if ab else
            f'<div class="block"><h2>{t("Rezultati po naseljima i popis 2022.", "Results by settlement and the 2022 census")}</h2><p class="note">{t("Biračka mesta sabrana po naselju, poređano po broju upisanih birača. Broj stanovnika: popis 2022. (RZS).", "Polling stations summed by settlement, sorted by registered voters. Population: 2022 census (RZS).")}</p>')
    body = f"""<body>
{header(s)}
<main class="stp">
<h1>{t("Rezultati izbora 2026", "2026 election results")}: {e(op['full'])}</h1>
{share_btn(s)}
<p class="lead">{e(op['kratko']) or e(op['full'] + ', ' + op['okrug'] + '.')}</p>
<p class="note">{e(op['full'])}, {e(op['okrug'])}.{pop} {op['status']}</p>
<div class="cta"><a class="btn" href="{app}">{t("Mapa sela, biračka mesta i poređenje sa 2023. →", "Village map, polling stations and comparison with 2023 →")}</a><a class="btn ghost" href="{A(s, "pregled")}">{t("Gde ja glasam?", "Where do I vote?")}</a><a class="btn ghost" href="{A(s, "predsednicki-opstina/" + op["slug"])}">{t("Predsednički izbori 27. 12. →", "Presidential election 27 Dec →")}</a></div>
<div class="block"><h2>{t("Rezultati svih listi", "Results of all lists")}</h2><p class="note">{t("Udeo u listićima u kutiji (važeći i nevažeći, kao na sajtu RIK-a), na biračkim mestima sa unetim rezultatom.", "Share of ballots in the box (valid and invalid, as on the RIK site), at polling stations with results entered.")}</p>
<div class="dlg" style="padding:0;max-height:none;overflow:visible">{op['rows']}</div></div>
{cmp}
{mapb}
{nash}
{nas_tbl}</div>
{f'<div class="block"><h2>{t("Ukratko", "In brief")}</h2><p>{e(op["sum"])}</p></div>' if op['sum'] else ''}
<div class="cta"><a class="btn" href="{app}">{t(f"Otvori {e(op['name'])} na sajtu →", f"Open {e(op['name'])} on the site →")}</a><a class="btn ghost" href="{home}">{t("Sve opštine", "All municipalities")}</a></div>
{okr_links}
<p class="note">{t(f"Izvor: Republička izborna komisija, rezultati po biračkim mestima (unos do {e(snap)}). Privremeni, nezvanični prikaz.", f"Source: Republic Electoral Commission (RIK), results by polling station (entered up to {e(snap)}). Provisional, unofficial presentation.")} <a href="{A(s, "metodologija")}">{t("O sajtu i metodologija", "About and methodology")}</a></p>
</main>{footer_html(s)}</body>"""
    return f"""<!doctype html>
<html lang="{html_lang(s)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head_js(s)}
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">{alt_links(path)}
<script type="application/ld+json">{ld}</script>
<meta property="og:type" content="article"><meta property="og:site_name" content="izbori26.rs"><meta property="og:locale" content="{t('sr_RS', 'en_US')}">
<meta property="og:url" content="{url}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{BASE}{path}og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{BASE}{path}og.png">
<meta name="theme-color" content="#16294d"><link rel="icon" type="image/png" href="/ikona.png"><link rel="apple-touch-icon" href="/ikona.png">
{fonts}
<style>{css}
.stp{{max-width:1120px;margin:0 auto;padding:22px 14px 60px}} @media(max-width:720px){{.stp{{padding:16px 12px 50px}}}} .stp .cta{{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}}
.stp .mapsvg{{max-width:560px}} .stp .mapwrap{{justify-content:center}}
details.more summary{{display:inline-block;margin:10px 0;cursor:pointer;list-style:none}} details.more summary::-webkit-details-marker{{display:none}}
details.more[open] summary{{display:none}} details.more .tw thead{{display:none}}
.nast table{{table-layout:fixed;width:100%}} /* iste širine kolona u oba dela tabele naselja */
.nast tr>:first-child{{width:22%}} .nast tr>:last-child{{width:30%}} .nast td:last-child{{white-space:normal}}
@media (max-width:720px){{.nast table.cards tr{{grid-template-columns:repeat(3,minmax(0,1fr))}}}} .stp a.btn{{text-decoration:none}}
{MENU_CSS}
</style></head>
""", body + "</html>"


def okr_block(op, sib, s, anchor):
    sfx = SFX[s]
    links = " · ".join(f'<a href="/opstina/{o["slug"]}/{sfx}">{H.escape(o["name"])}</a>' for o in sib)
    return (f'<div class="block"><h2>{tr(s, "Ostale opštine", "Other municipalities")}: {H.escape(op["okrug"])}</h2><p>{links}</p>'
            f'<p class="note"><a href="/opstina/{sfx}#{anchor}">{tr(s, "Sve opštine po okruzima", "All municipalities by district")}</a></p></div>') if sib else ""


def index_page(groups, s, css, fonts, pred=False):
    # groups: [(okrug na latinici, okrug na pismu/jeziku stranice, [op na pismu/jeziku stranice])]
    sfx = SFX[s]
    base = "/predsednicki/opstine/" if pred else "/opstina/"  # pred: spisak opština za predsedničke izbore
    lst = "".join(f'<div class="block" id="{slug(k)}"><h2>{H.escape(kn)}</h2><p>' + " · ".join(
        f'<a href="{base}{o["slug"]}/{sfx}">{H.escape(o["name"])}</a>' for o in v) + "</p></div>" for k, kn, v in groups)
    title, desc = {
        "cyr": ("Резултати избора 2026 по општинама – izbori26.rs",
                "Резултати парламентарних избора 2026. за сваку општину у Србији: листе, излазност, поређење са 2023, попис 2022, мапа села и резултати по насељима."),
        "lat": ("Rezultati izbora 2026 po opštinama – izbori26.rs",
                "Rezultati parlamentarnih izbora 2026. za svaku opštinu u Srbiji: liste, izlaznost, poređenje sa 2023, popis 2022, mapa sela i rezultati po naseljima."),
        "en": ("2026 Serbian election results by municipality – izbori26.rs",
               "Results of the 2026 parliamentary election for every municipality in Serbia: lists, turnout, comparison with 2023, 2022 census, village map and results by settlement.")}[s]
    if pred:
        title, desc = {"cyr": ("Председнички избори 27. 12. 2026 по општинама – izbori26.rs", "Број бирачких места за председничке изборе 27. децембра 2026. у свакој општини, листе кандидата из октобра и резултати председничких избора 2022."),
                       "lat": ("Predsednički izbori 27. 12. 2026 po opštinama – izbori26.rs", "Broj biračkih mesta za predsedničke izbore 27. decembra 2026. u svakoj opštini, liste kandidata iz oktobra i rezultati predsedničkih izbora 2022."),
                       "en": ("Presidential election 27 Dec 2026 by municipality – izbori26.rs", "Number of polling stations for the 27 December 2026 presidential election in every municipality, the candidates' October lists and the 2022 presidential results.")}[s]
    headp = f"""<!doctype html><html lang="{html_lang(s)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head_js(s)}<title>{title}</title><meta name="description" content="{desc}">
<link rel="canonical" href="{BASE}{base}{sfx}">{alt_links(base)}<meta property="og:image" content="{BASE}/og.png"><link rel="icon" type="image/png" href="/ikona.png">
{fonts}<style>{css}
.stp{{max-width:1120px;margin:0 auto;padding:22px 14px 60px}} @media(max-width:720px){{.stp{{padding:16px 12px 50px}}}} .stp p a{{white-space:nowrap}}
{MENU_CSS}</style></head>
"""
    h1 = tr(s, "Predsednički izbori po opštinama", "Presidential election by municipality") if pred else tr(s, "Rezultati izbora 2026 po opštinama", "2026 election results by municipality")
    lead = tr(s, "Izaberi opštinu: biračka mesta, liste iz oktobra, rezultati 2022.", "Choose a municipality: polling stations, October lists, 2022 results.") if pred else tr(s, "Izaberi opštinu za rezultate svih listi, mapu sela i rezultate po naseljima.", "Choose a municipality for the results of all lists, the village map and results by settlement.")
    body = f"""<body>{header(s, pred)}
<main class="stp"><h1>{h1}</h1>{share_btn(s) if pred else ""}<p class="lead">{lead}</p>{lst}</main>{footer_html(s, pred)}</body>"""
    return headp, body + "</html>"


# brojke RIK-a o predsedničkim izborima i rezultat lista kandidata 25. 10. (iste funkcije kao na sajtu; Karić 11, Dačić 2, Saičić 3 po listiću)
JS_PRED = r"""() => { const P0=PRED; return {ogv:OGV(),birac:N(P0.birac),bm:N(P0.bm),zemlja:N(P0.zemlja),ino:N(P0.ino),drzave:P0.drzave,zavodi:P0.zavodi,kim:P0.kim,jezika:P0.jezika,
  old:N(ROWS.length),izl:PRED_REZ?[]:IZLAZNOST.map(([h,p,u])=>({h,p:P(p/100,2),u,o:(x=>x?P(x[1]/100,2):"")(IZL_PRE.find(x=>x[0]===h))})),rez:(R=>{if(!R||!R.up||!R.bm[1])return null;const tot=R.va+R.nv||1;return {k:[...R.kand].sort((a,b)=>b[1]-a[1]).map(k=>({n:k[0],p:P(k[1]/tot),v:N(k[1])})),izl:P(R.gl/R.up),va:N(R.va),nv:N(R.nv),gl:N(R.gl),up:N(R.up),bm:[N(R.bm[0]),N(R.bm[1])],gotovo:R.bm[0]>=R.bm[1],presek:IZLAZNOST.length?(([h,p])=>[h,P(p/100,2)])(IZLAZNOST[IZLAZNOST.length-1]):null,vreme:(R.vreme||"").slice(0,16).replace("T"," ")}})(PRED_REZ),c:[10,1,2].map(i=>({s:LISTS[i].short,p:P(TOTAL.v[i]/TOTAL.d),c:LISTS[i].c}))} }"""
RIK_VEST = "https://www.rik.parlament.gov.rs/vest/853835/zapoceto-stampanje-glasackih-listica-za-izbor-predsednika-republike.php"
RIK_PROVERA = "https://www.rik.parlament.gov.rs/tekst/9033/provera-izvoda-iz-birackog-spiska.php"


OG_PRED = {"cyr": "og-predsednicki.png", "lat": "og-predsednicki-lat.png", "en": "og-predsednicki-en.png"}


def og_pred(pg, s, out):
    """Slika za deljenje predsedničkih strana i početne: sa rezultatima udeli i trake (od prvog ka poslednjem), broj obrađenih mesta i vreme; bez njih kandidati po listiću."""
    pg.evaluate("s=>{script=s}", s)
    pg.evaluate("""()=>{let c=document.getElementById('ogcard');if(c)c.remove();c=document.createElement('div');c.id='ogcard';
      const L=(a,b)=>esc(S(a,b)),R=PRED_REZ&&PRED_REZ.bm[0]?PRED_REZ:null,BOJA={"Bogoljub Karić":["#b5338a","#fff"],"Ivica Dačić":["#f08a1c","#101826"],"Radomir Saičić":["#d62828","#fff"]},IME=Object.keys(BOJA);
      c.style.cssText='position:fixed;left:0;top:0;width:1200px;height:630px;background:#fff;color:#101826;z-index:9999;display:flex;flex-direction:column;font-family:"Source Sans 3",Arial,sans-serif;box-sizing:border-box;padding:0;';
      const d=R?(R.va+R.nv||1):1,k=R?[...R.kand].sort((a,b)=>b[1]-a[1]):[];
      const rows=R?k.map(x=>`<div style="margin:0 0 20px"><div style="display:flex;justify-content:space-between;align-items:baseline;font-size:44px;line-height:1.2"><b>${esc(T(x[0]))}</b><b style="font-size:54px">${P(x[1]/d)}</b></div><div style="height:22px;border-radius:11px;background:#e6eaf1;margin-top:4px;overflow:hidden"><div style="height:100%;width:${Math.max(.6,x[1]/d*100)}%;background:${(BOJA[x[0]]||["#566175"])[0]}"></div></div></div>`).join('')
        :IME.map((n,i)=>`<div style="display:flex;align-items:center;gap:22px;margin:26px 0;font-size:46px"><span style="width:64px;height:64px;border-radius:50%;background:${BOJA[n][0]};color:${BOJA[n][1]};display:flex;align-items:center;justify-content:center;font-weight:700;font-size:36px">${i+1}</span><b>${esc(T(n))}</b></div>`).join('');
      const pod=R?(R.bm[0]>=R.bm[1]?L("Obrađena sva biračka mesta","All polling stations counted"):L(`Obrađeno ${N(R.bm[0])} od ${N(R.bm[1])} biračkih mesta`,`${N(R.bm[0])} of ${N(R.bm[1])} polling stations counted`))+" · "+L("stanje ","as of ")+esc(T(fmtSnap(R.vreme))):L("27. decembar 2026.","27 December 2026");
      c.innerHTML=`<div style="background:#16294d;color:#fff;padding:22px 64px;display:flex;justify-content:space-between;align-items:center"><div style="font:700 32px Literata,Georgia,serif">${L("Izbori 2026","Elections 2026")}</div><div class="keep" style="font-size:32px;font-weight:700">izbori26.rs</div></div>
        <div style="padding:26px 64px 0"><div id="ogt" style="font:700 ${R?66:80}px/1.05 Literata,Georgia,serif;margin:0 0 8px;white-space:nowrap;width:max-content">${R?L("Predsednički izbori: rezultati","Presidential election results"):L("Predsednički izbori","Presidential election")}</div>
        <div style="font-size:${R?30:40}px;color:#566175">${pod}</div><div style="margin-top:${R?22:26}px">${rows}</div></div>`;
      document.body.appendChild(c);locNode(c);
      const h=c.querySelector('#ogt');let v=R?66:80;while(h.offsetWidth>1072&&v>40)h.style.fontSize=(v-=2)+'px'}""")
    pg.locator("#ogcard").screenshot(path=str(out))
    pg.evaluate("document.getElementById('ogcard').remove()")


def pred_page(s, css, fonts, snap, d, title, desc, cyr=None, ops=()):
    """Stranica predsedničkih izbora 27. 12. (/predsednicki/, /lat/, /en/): tekst bez JavaScripta za pretraživače i pregled linka.
    d: brojke sa sajta na pismu/jeziku s; title/desc su već na pismu stranice."""
    e = H.escape
    OGP = "/" + OG_PRED[s] + (d.get("ogv") or "")  # slika za deljenje na pismu stranice; ?v=vreme unosa, da mreže preuzmu novu
    t = functools.partial(tr, s)
    path = "/predsednicki/"
    url = BASE + path + SFX[s]
    cands = [("Bogoljub Karić", t("Pokret SNAGA SRBIJE – BK", "Movement SNAGA SRBIJE – BK")),
             ("Ivica Dačić", t("koalicija „Ivica Dačić – Nema predaje! Živela Srbija!“ (SPS, Jedinstvena Srbija, Zeleni Srbije)",
                               "coalition “Ivica Dačić – No surrender! Long live Serbia!” (SPS, Jedinstvena Srbija, Zeleni Srbije)")),
             ("Radomir Saičić", t("grupa građana „Studenti ponovo pobeđuju!“", "citizens' group “Students win again!”"))]
    INK = ["#fff", "#101826", "#fff"]  # slovo na broju kandidata (kao inkOn na sajtu)
    kr = {k["n"]: k for k in (d.get("rez") or {}).get("k", [])}  # rezultat 27. 12. po kandidatu; lista iz oktobra samo dok ga nema
    cl = "".join(f'<div class="cand" style="--cc:{k["c"]};--ci:{INK[i]}"><span class="cn">{i + 1}</span><b>{e(n)}</b><span class="cd">{e(x)}</span>'
                 + (f'<span class="cp">{t("Rezultat 27. 12.", "Result, 27 Dec")}: <b>{kr[n]["p"]}</b> ({t("glasova", "votes")}: {kr[n]["v"]})</span></div>' if n in kr else
                    f'<span class="cp">{t("Lista na izborima 25. 10.", "List on 25 Oct")}: {e(k["s"])} <b>{k["p"]}</b></span></div>') for i, ((n, x), k) in enumerate(zip(cands, d["c"])))
    q1 = t("Kada su bili predsednički izbori?", "When was the presidential election?")
    a1 = t("Izbori za predsednika Republike Srbije održani su 27. decembra 2026.", "The election for President of the Republic of Serbia was held on 27 December 2026.")
    q2 = t("Ko su kandidati?", "Who are the candidates?")
    a2 = t("Na listiću su tri kandidata, po redosledu određenom žrebom RIK-a 11. decembra 2026: ", "There are three candidates on the ballot, in the order drawn by RIK on 11 December 2026: ") + ", ".join(n for n, _ in cands) + "."
    q3 = t("Gde da nađem svoje biračko mesto?", "How do I find my polling station?")
    a3 = (t("Biračko mesto je upisano u izvod iz biračkog spiska; najpouzdanije ga proveriš na sajtu RIK-a: ", "Your polling station is recorded in your voter register extract; the most reliable way is to check it on the RIK website: ")
          + f'<a href="{RIK_PROVERA}" rel="noopener">{t("provera izvoda iz biračkog spiska", "voter register extract check")}</a>. '
          + t("Pretraga na kartici „Biračka mesta“ pokazuje mesta sa spiska RIK-a za 27. decembar i kako se na njima glasalo.",
              "The search on the “Polling stations” tab shows stations from RIK's list for 27 December and how they voted."))
    q4 = t("Kakvi su rezultati predsedničkih izbora?", "What are the results of the presidential election?") if d.get("rez") else t("Kada će se videti rezultati?", "When will results appear?")
    a4 = t("Čim RIK počne da objavljuje rezultate predsedničkih izbora, ovde će biti rezultati po biračkim mestima, opštinama i okruzima, uz poređenje sa parlamentarnim izborima 25. oktobra.",
           "As soon as RIK starts publishing the presidential results, this site will show results by polling station, municipality and district, compared with the 25 October parliamentary election.")
    q5 = t("Šta je novo u odnosu na parlamentarne izbore?", "What is new compared with the parliamentary election?")
    a5 = t(f"Birača je {d['birac']} (RIK, 27. 12.), a biračkih mesta {d['bm']} (25. 10. ih je bilo {d['old']}). Biračka mesta su odredile opštinske izborne komisije; promene po opštinama su na kartici „Biračka mesta“.",
           f"There are {d['birac']} registered voters (RIK, 27 Dec) and {d['bm']} polling stations (there were {d['old']} on 25 Oct). Polling stations were set by municipal electoral commissions; changes by municipality are on the “Polling stations” tab.")
    lead = (t("Izbori za predsednika Republike održani su 27. decembra 2026. Rezultati su ispod, uz kandidate i biračka mesta.",
              "The presidential election was held on 27 December 2026. Results are below, with the candidates and polling stations.") if d.get("rez") else
            t("Izbori za predsednika Republike su 27. decembra 2026. Rezultate ćemo prikazati čim ih RIK počne da objavljuje; do tada su ovde kandidati i biračka mesta. Parlamentarni rezultati od 25. oktobra su na kartici „Parlamentarni“.",
              "The presidential election is on 27 December 2026. Results will appear here as soon as RIK starts publishing them; until then, see the candidates and polling stations. Results of the 25 October parliamentary election are under “Parliamentary”."))
    rez = d.get("rez")
    rez_html = ""
    if d.get("izl"):  # preseci izlaznosti tokom dana (izlaznost.py), dok nema rezultata
        rez_html = (f'<div class="block"><h2>{t("Izlaznost", "Turnout")}</h2><div class="facts">'
                    + "".join(f'<div><b>{x["p"]}</b><span>{t(f"do {x['h']} časova", f"by {x['h']}:00")}{" (" + t("25. 10", "25 Oct") + ": " + x["o"] + ")" if x["o"] else ""}</span></div>' for x in d["izl"])
                    + f'</div><p class="note">{t("Od ukupnog broja upisanih birača, bez Kosova i Metohije. Izvor:", "Of all registered voters, excluding Kosovo and Metohija. Source:")} '
                    f'{"" if "rik.parlament" in d["izl"][-1]["u"] else t("konferencija RIK-a, preneo ", "RIK press conference, reported by ")}<a class="keep" href="{e(d["izl"][-1]["u"])}" rel="noopener">{"rik.parlament.gov.rs" if "rik.parlament" in d["izl"][-1]["u"] else "N1"}</a> · <a href="{A(s, "predsednicki-izlaznost")}">{t("Poređenje sa oktobrom i 2022. →", "Compared with October and 2022 →")}</a></p></div>')
    if rez:
        try:  # vreme stanja: „27. 12. 2026. u 21:05“ (en: „27 Dec 2026, 21:05“)
            _d, _t = rez["vreme"].split(" ")
            _y, _m, _dd = _d.split("-")
            rez["vreme"] = t(f"{int(_dd)}. {int(_m)}. {_y}. u {_t}", f"{int(_dd)} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(_m) - 1]} {_y}, {_t}")
        except Exception:
            pass
        top = rez["k"][0]
        stanje = t("Obrađeno svih biračkih mesta.", "All polling stations counted.") if rez["gotovo"] else t(f"Obrađeno {rez['bm'][0]} od {rez['bm'][1]} biračkih mesta.", f"{rez['bm'][0]} of {rez['bm'][1]} polling stations counted.")
        a4 = t(f"Rezultati su objavljeni: prvi je {top['n']} sa {top['p']} glasova. {stanje} Stanje: {rez['vreme']}. Privremeni, nezvanični prikaz prema podacima RIK-a.",
               f"Results are in: {top['n']} leads with {top['p']} of the votes. {stanje} As of: {rez['vreme']}. Provisional, unofficial display based on RIK data.")
        rows = "".join(f"<tr><td>{i + 1}.</td><td><b>{e(k['n'])}</b></td><td class=\"num\">{k['p']}</td><td class=\"num\">{k['v']}</td></tr>" for i, k in enumerate(rez["k"]))
        # izlaznost za celu zemlju tek kad su sva mesta obrađena (RIK deli sa svim upisanima); do tada poslednji presek
        if rez["gotovo"]:
            izl = f'{t("Izlaznost", "Turnout")} {rez["izl"]} ({rez["gl"]} {t("od", "of")} {rez["up"]})'
        else:
            izl = (t(f"Izlaznost do {rez['presek'][0]} časova: {rez['presek'][1]}. ", f"Turnout by {rez['presek'][0]}:00: {rez['presek'][1]}. ") if rez.get("presek") else "") + t(f"Na obrađenim mestima glasalo je {rez['gl']}", f"{rez['gl']} voted at the stations counted")
        rez_html = (f'<div class="block"><h2>{t("Rezultati", "Results")}</h2><p class="note">{stanje} {t("Stanje", "As of")}: {rez["vreme"]}. '
                    f'{t("Privremeni, nezvanični prikaz prema podacima RIK-a.", "Provisional, unofficial display based on RIK data.")}</p>'
                    f'<table><thead><tr><th></th><th>{t("Kandidat", "Candidate")}</th><th class="num">{t("Udeo", "Share")}</th><th class="num">{t("Glasova", "Votes")}</th></tr></thead><tbody>{rows}</tbody></table>'
                    f'<p class="note">{izl}; {rez["va"]} {t("važećih", "valid")}, {rez["nv"]} {t("nevažećih listića", "invalid ballots")}. <a href="{A(s, "predsednicki-opstine")}">{t("Rezultati po opštinama →", "Results by municipality →")}</a> · <a href="{A(s, "predsednicki-mesta")}">{t("Po biračkim mestima →", "By polling station →")}</a></p></div>')
        desc = t(f"Preliminarni rezultati: {top['n']} {top['p']}{', izlaznost ' + rez['izl'] if rez['gotovo'] else ''}. {stanje}", f"Preliminary results: {top['n']} {top['p']}{', turnout ' + rez['izl'] if rez['gotovo'] else ''}. {stanje}")
        if cyr:
            desc = cyr(desc).replace("избори26.рс", "izbori26.rs")  # meta opis na ćirilici, adresa sajta ostaje latinicom
    faq = [(q1, a1), (q2, a2), (q3, a3), (q4, a4), (q5, a5)]
    plain = lambda x: re.sub(r"<[^>]+>", "", x)
    ld = [
        {"@context": "https://schema.org", "@type": "Event", "name": t("Predsednički izbori u Srbiji 2026", "Serbian presidential election 2026"), "description": desc, "url": url, "inLanguage": html_lang(s),
         "startDate": "2026-12-27", "endDate": "2026-12-27", "eventStatus": "https://schema.org/EventScheduled",
         "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "image": BASE + OGP,
         "location": {"@type": "Place", "name": t("Srbija", "Serbia"), "address": {"@type": "PostalAddress", "addressCountry": "RS"}},
         "organizer": {"@type": "Organization", "name": t("Republička izborna komisija", "Republic Electoral Commission"), "url": "https://www.rik.parlament.gov.rs/"}},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in faq]},
    ]
    if cyr:  # ćirilica: preslovi samo tekstualna polja (ne adrese, tipove i datume)
        SKIP = {"url", "image", "inLanguage", "startDate", "endDate", "addressCountry", "eventStatus", "eventAttendanceMode"}
        def conv(x):
            if isinstance(x, dict):
                return {k: (v if k.startswith("@") or k in SKIP else conv(v)) for k, v in x.items()}
            if isinstance(x, list):
                return [conv(v) for v in x]
            return cyr(x).replace("избори26.рс", "izbori26.rs") if isinstance(x, str) else x
        ld = conv(ld)
    ld = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    facts = (f'<li>{d["birac"]} {t("birača u spisku (RIK, 27. 12.)", "voters on the register (RIK, 27 Dec)")}</li>'
             f'<li>{d["bm"]} {t("biračkih mesta", "polling stations")} ({d["zemlja"]} {t("u zemlji i", "in Serbia and")} {d["ino"]} {t("u inostranstvu", "abroad")}, {d["drzave"]} {t("država", "countries")})</li>'
             f'<li>{d["zavodi"]} {t("biračkih mesta u zavodima za izvršenje krivičnih sankcija", "polling stations in prisons")}</li>'
             f'<li>{d["kim"]} {t("mesta za birače sa Kosova i Metohije", "stations for voters from Kosovo and Metohija")}</li>'
             f'<li>{d["jezika"]} {t("jezičkih varijanti listića", "ballot language variants")}</li>')
    opl = (f'<details class="fold note"><summary><b>{t("Sve opštine i gradovi", "All municipalities and cities")}</b></summary><p><a href="/predsednicki/opstine/{SFX[s]}">{t("Spisak po okruzima →", "List by district →")}</a></p><p>' + " · ".join(
        f'<a href="/predsednicki/opstine/{o["slug"]}/{SFX[s]}">{H.escape(o["name"])}</a>' for o in ops) + "</p></details>\n") if ops else ""
    body = f"""<body>
{header(s, True)}
<main class="stp">
<h1>{t("Predsednički izbori 27. decembra 2026.", "Presidential election, 27 December 2026")}</h1>
{share_btn(s)}
<p class="lead">{lead}</p>
{rez_html}
<form class="block gde" action="{A(s, "predsednicki-mapa")}" method="get" role="search"><h2>{t("Pronađi opštinu, mesto ili biračko mesto", "Find a municipality, town or polling station")}</h2>
<div style="display:flex;gap:8px;flex-wrap:wrap"><input type="search" name="q" class="gdeq" style="flex:1 1 220px" minlength="2" required placeholder="{t("npr. Čačak, Zlatibor, OŠ Sveti Sava…", "e.g. Čačak, Zlatibor, OŠ Sveti Sava…")}" aria-label="{t("Pretraga opštine, naselja ili biračkog mesta", "Search municipality, settlement or polling station")}"><button class="btn">{t("Traži", "Search")}</button></div></form>
<div class="block"><h2>{t("Kandidati", "Candidates")}</h2><p class="note">{t("Redosled na listiću određen je žrebom RIK-a 11. decembra 2026.", "The order on the ballot was drawn by RIK on 11 December 2026.")} <a class="keep" href="{RIK_VEST}" rel="noopener">rik.parlament.gov.rs</a></p><div class="cands">{cl}</div><p class="note">{t("Udeli su od listića u kutiji (kao RIK), samo za obrađena mesta.", "Shares are of ballots in the box (as RIK), counted stations only.") if kr else t("Procenat je rezultat liste na parlamentarnim izborima 25. oktobra, a ne predviđanje predsedničkih glasova.", "The percentage is the list's result in the 25 October parliamentary election, not a forecast of presidential votes.")}</p></div>
<div class="plinks">
<a href="{A(s, "predsednicki-opstine")}"><b>{t("Opštine", "Municipalities")}</b><span>{t("Rezultat u svakoj opštini i na svakom njenom biračkom mestu", "Result in every municipality and at each of its polling stations")}</span></a>
<a href="{A(s, "predsednicki-mapa")}"><b>{t("Mapa", "Map")}</b><span>{t("Ko gde vodi, na karti Srbije", "Who leads where, on a map of Serbia") if d.get("rez") else t("Promena broja mesta po opštinama i rezultati lista iz oktobra", "Change in polling stations by municipality and October list results")}</span></a>
<a href="{A(s, "predsednicki-mesta")}"><b>{t("Biračka mesta", "Polling stations")}</b><span>{t("Kako se glasalo na vašem mestu: pretraga po ulici ili nazivu", "How your station voted: search by street or name")}</span></a>
<a href="{A(s, "predsednicki-poredjenje")}"><b>{t("Poređenje sa 25. 10.", "Compared with 25 Oct")}</b><span>{t("Rezultati kandidata i njihovih lista iz oktobra, po opštinama", "Results of candidates and their October lists, by municipality")}</span></a>
</div>
<div class="facts">
<div><b>{d["birac"]}</b><span>{t("birača u spisku (RIK, 27. 12.)", "voters on the register (RIK, 27 Dec)")}</span></div>
<div><b>{d["bm"]}</b><span>{t("biračkih mesta", "polling stations")}</span></div>
<div><b>{d["zemlja"]} + {d["ino"]}</b><span>{t("u zemlji i u inostranstvu", "in Serbia and abroad")} ({d["drzave"]} {t("država", "countries")})</span></div>
<div><b>3</b><span>{t("kandidata na listiću", "candidates on the ballot")}</span></div>
</div>
{opl}<details class="fold note"><summary><b>{t("Izvor i dodatne brojke", "Source and more figures")}</b></summary><ul>{facts}</ul><p class="note">{t("Izvor: saopštenje RIK-a od 13. decembra 2026.", "Source: RIK statement of 13 December 2026.")} <a class="keep" href="{RIK_VEST}" rel="noopener">rik.parlament.gov.rs</a></p></details>
<div class="block"><h2>{t("Najčešća pitanja", "Frequently asked questions")}</h2>{"".join(f"<h3>{q}</h3><p>{a}</p>" for q, a in faq)}</div>
<div class="cta"><a class="btn" href="{A(s, "predsednicki-mapa")}">{t("Otvori predsedničke izbore na sajtu →", "Open the presidential election on the site →")}</a><a class="btn ghost" href="/predsednicki/opstine/{SFX[s]}">{t("Sve opštine", "All municipalities")}</a></div>
<p class="note">{t("Neslužbeni prikaz; važe samo podaci koje objavi RIK.", "Unofficial presentation; only data published by RIK are authoritative.")} <a href="{A(s, "metodologija")}">{t("O sajtu i metodologija", "About and methodology")}</a></p>
</main>{footer_html(s, True, (rez or {}).get("vreme", ""))}</body>"""
    return f"""<!doctype html>
<html lang="{html_lang(s)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head_js(s)}
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">{alt_links(path)}
<script type="application/ld+json">{ld}</script>
<meta property="og:type" content="website"><meta property="og:site_name" content="izbori26.rs"><meta property="og:locale" content="{t('sr_RS', 'en_US')}">
<meta property="og:url" content="{url}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{BASE}{OGP}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{BASE}{OGP}">
<meta name="theme-color" content="#16294d"><link rel="icon" type="image/png" href="/ikona.png"><link rel="apple-touch-icon" href="/ikona.png">
{fonts}
<style>{css}
.stp{{max-width:1120px;margin:0 auto;padding:22px 14px 60px}} @media(max-width:720px){{.stp{{padding:16px 12px 50px}}}} .stp .cta{{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}}
.stp a.btn{{text-decoration:none}} .stp ol,.stp ul{{padding-left:22px}} .stp li{{margin:8px 0}} .stp h3{{margin:14px 0 4px;font-size:1rem}} .stp .block>h3+p{{max-width:70ch}}
{MENU_CSS}
</style></head>
""", body + "</html>"


def main():
    from playwright.sync_api import sync_playwright
    idx = (SITE / "index.html").read_text(encoding="utf-8")
    global BUILD_SAJT
    app_js = "".join(f.read_text(encoding="utf-8") for f in [*SITE.glob("app.*.js"), *SITE.glob("podaci.*.js")])  # kod je u posebnom fajlu (podeli_sajt.py)
    mb = re.search(r'const BUILD=\{"sajt":"([^"]*)', idx + app_js)
    BUILD_SAJT = mb.group(1) if mb else ""
    css = "\n".join(re.findall(r"<style>(.*?)</style>", idx, re.S))
    fl = re.findall(r'<link rel="(?:preconnect|stylesheet)"[^>]*fonts\.g[^>]*>', idx)
    pre = [x for x in fl if "preconnect" in x]
    sty = [x for x in fl if "stylesheet" in x]
    # stylesheet se učitava bez blokiranja (media=print), a ona u <noscript> ne sme da ostane gola u <head>
    fonts = "\n".join(pre + sty[:1] + (["<noscript>" + re.sub(r' media="print"[^>]*>', ">", sty[0]) + "</noscript>"] if sty else []))

    class Tih(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Tih, directory=str(SITE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ops = []  # (latinica, ćirilica, engleski)
    card_dir = SITE / "opstina"
    try:
        with sync_playwright() as p:
            try:
                b = p.chromium.launch(channel="chrome")
            except Exception:
                b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1280, "height": 900})
            pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/index.html#pregled")
            pg.wait_for_function("typeof OP!=='undefined'&&cur==='pregled'", timeout=60000)
            pg.evaluate("setScript('lat')")
            pg.evaluate("loadLazy('prethodni')")  # poređenje sa 2023. za sažetak
            for s in SFX:
                OBAV[s] = pg.evaluate("s=>{const p=script;script=s;obavFill('pred');const h=document.querySelector('#obav').outerHTML;script=p;obavFill();return h}", s) + (
                    '<script>if(Date.now()>=Date.parse("2027-01-10T20:00:00+01:00"))document.getElementById("obav").hidden=true</script>')
            snap = pg.evaluate("fmtSnap()")
            snap_iso = str(pg.evaluate("DATA.snapshot") or "")[:10]  # datum poslednjeg unosa rezultata (za lastmod)
            pred_iso = str(pg.evaluate("PRED_REZ&&PRED_REZ.vreme||\"\"") or "")[:10]  # datum poslednjih rezultata predsedničkih izbora (za lastmod)
            snap_en = pg.evaluate("(()=>{script='en';const s=fmtSnap();script='lat';return s})()")
            n = pg.evaluate("OP.length")
            for i in range(n):
                pg.evaluate("script='lat'")
                op = pg.evaluate(JS_OP, i)
                if not op["n"]:
                    continue
                pg.evaluate(f"go('opstina/{op['slug']}')")
                try:  # mapa sela (nema je za zatvore i deo opština na Kosovu)
                    pg.wait_for_selector("#opMap svg", timeout=3000)
                except Exception:
                    pass
                map_svg = pg.evaluate("(()=>{const s=document.querySelector('#opMap .mapsvg');return s?s.outerHTML:''})()")
                legend = pg.evaluate("(()=>{const l=document.querySelector('#opMap .maplgd');return l?l.innerHTML:''})()")
                pg.evaluate("script='en'")  # isti podaci na engleskom (nazivi latinicom)
                ope = pg.evaluate(JS_OP, i)
                pg.evaluate("script='cyr'")  # isti podaci, nazivi iz podataka na ćirilici
                opc = pg.evaluate(JS_OP, i)
                d = card_dir / op["slug"]
                d.mkdir(parents=True, exist_ok=True)
                op["_map"], op["_lgd"] = map_svg, legend
                # slika za pregled linka (ćirilica, kao podrazumevana stranica): naziv, prve liste i mapa sela
                pg.evaluate("""([op,svg])=>{let c=document.getElementById('ogcard');if(c)c.remove();c=document.createElement('div');c.id='ogcard';
                  c.style.cssText='position:fixed;left:0;top:0;width:1200px;height:630px;background:#fff;color:#101826;z-index:9999;display:flex;font-family:"Source Sans 3",Arial,sans-serif;box-sizing:border-box;padding:48px 52px;gap:36px';
                  const bars=op.top.map(t=>`<div style="margin:14px 0"><div style="display:flex;justify-content:space-between;font-size:30px"><span>${t.n}</span><b>${t.ps}</b></div><div style="height:16px;background:#e3e7ee;border-radius:3px;margin-top:6px"><div style="width:${Math.max(1,t.p*100)}%;height:100%;background:${t.c};border-radius:3px"></div></div></div>`).join('');
                  c.innerHTML=`<div style="flex:1 1 55%;display:flex;flex-direction:column"><div style="font:700 26px Literata,Georgia,serif;color:#16294d">Избори 2026 · резултати</div>
                    <div style="font:700 64px/1.05 Literata,Georgia,serif;margin:14px 0 4px">${op.name}</div><div style="font-size:26px;color:#566175">${op.okrug} · излазност ${op.turn}</div>
                    <div style="margin-top:22px">${bars}</div><div class="keep" style="margin-top:auto;font-size:26px;color:#16294d;font-weight:700">izbori26.rs</div></div>
                    <div style="flex:1 1 45%;display:flex;align-items:center;justify-content:center">${svg}</div>`;
                  const s=c.querySelector('svg');if(s){s.style.maxWidth='100%';s.style.maxHeight='530px';s.style.width='100%';s.style.height='auto'}
                  document.body.appendChild(c)}""", [opc, map_svg])
                pg.locator("#ogcard").screenshot(path=str(d / "og.png"))
                pg.evaluate("document.getElementById('ogcard').remove()")
                ops.append((op, opc, ope))

            # stranice; na dnu linkovi na ostale opštine iz istog okruga (lakše obilaženje za Google i posetioce)
            by = {}
            for trio in ops:
                by.setdefault(trio[0]["okrug"], []).append(trio)
            for v in by.values():
                v.sort(key=lambda x: x[0]["name"])
            VER = (("lat", 0, snap), ("cyr", 1, snap), ("en", 2, snap_en))
            for trio in ops:
                opl = trio[0]
                sib = [x for x in by[opl["okrug"]] if x[0] is not opl]
                d = card_dir / opl["slug"]
                for s, j, sn in VER:
                    o = trio[j]
                    hd, body = page(o, s, css, fonts, sn, opl["_map"], opl["_lgd"], okr_block(o, [x[j] for x in sib], s, slug(opl["okrug"])))
                    if s == "cyr":
                        body = "<body>" + pg.evaluate(JS_CYR, body[6:-len("</body></html>")]) + "</body></html>"
                    out = d / SFX[s]
                    out.mkdir(parents=True, exist_ok=True)
                    (out / "index.html").write_text(hd + body, encoding="utf-8")

            # spisak svih opština, po okruzima (sidro #<okrug> za linkove sa stranica opština)
            for s, j, _ in VER:
                groups = [(k, v[0][j]["okrug"], [x[j] for x in v]) for k, v in by.items()]
                hd, body = index_page(groups, s, css, fonts)
                if s == "cyr":
                    body = "<body>" + pg.evaluate(JS_CYR, body[6:-len("</body></html>")]) + "</body></html>"
                out = card_dir / SFX[s]
                out.mkdir(parents=True, exist_ok=True)
                (out / "index.html").write_text(hd + body, encoding="utf-8")
            # spisak opština za predsedničke izbore (/predsednicki/opstine/, lat/, en/)
            for s, j, _ in VER:
                groups = [(k, v[0][j]["okrug"], [x[j] for x in v]) for k, v in by.items()]
                hd, body = index_page(groups, s, css, fonts, pred=True)
                if s == "cyr":
                    body = "<body>" + pg.evaluate(JS_CYR, body[6:-len("</body></html>")]) + "</body></html>"
                out = SITE / "predsednicki" / "opstine" / SFX[s]
                out.mkdir(parents=True, exist_ok=True)
                (out / "index.html").write_text(hd + body, encoding="utf-8")
            # stranica predsedničkih izbora 27. 12. (/predsednicki/, lat/, en/): tekst bez JavaScripta, meta podaci, FAQ i JSON-LD
            PT = {"lat": ("Predsednički izbori 2026: rezultati i kandidati | izbori26.rs",
                          "Izbori za predsednika Srbije 27. 12. 2026: kandidati, broj biračkih mesta, promene u odnosu na parlamentarne izbore i rezultati po opštinama."),
                  "en": ("Serbia presidential election 2026: results and candidates | izbori26.rs",
                         "Serbia's presidential election on 27 Dec 2026: candidates, number of polling stations, changes since the parliamentary election, and results by municipality.")}
            PT["cyr"] = tuple(pg.evaluate("x=>cyr(x)", x).replace("избори26.рс", "izbori26.rs") for x in PT["lat"])  # adresa sajta ostaje latinicom
            for s, j, sn in VER:
                pg.evaluate("script='en'" if s == "en" else "script='lat'")  # ćirilica: latinični tekst se preslovljava ispod
                dd = pg.evaluate(JS_PRED)
                hd, body = pred_page(s, css, fonts, sn, dd, *PT[s], cyr=(lambda x: pg.evaluate("x=>cyr(x)", x)) if s == "cyr" else None,
                                     ops=sorted((x[j] for v in by.values() for x in v), key=lambda o: o["name"]))
                if s == "cyr":
                    body = "<body>" + pg.evaluate(JS_CYR, body[6:-len("</body></html>")]) + "</body></html>"
                out = SITE / "predsednicki" / SFX[s]
                out.mkdir(parents=True, exist_ok=True)
                (out / "index.html").write_text(hd + body, encoding="utf-8")
            pg.evaluate("script='lat'")
            # slika za pregled linka (ćirilica, latinica, engleski), pravi se pri svakom osvežavanju
            for s, _, _ in VER:
                og_pred(pg, s, SITE / OG_PRED[s])
            pg.evaluate("script='lat'")
            b.close()
    finally:
        srv.shutdown()

    today = date.today().isoformat()
    try:  # lastmod: opštine i početna menjaju se samo kad se unesu novi rezultati; predsednička strana kad se sajt menja
        d_rez = date.fromisoformat(snap_iso)
    except Exception:
        d_rez = date.today()
    try:
        import subprocess
        g = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "izbori2026.html", "stranice_opstina.py"], capture_output=True, text=True, cwd=Path(__file__).parent, timeout=20).stdout.strip()
        d_sajt = max(d_rez, date.fromisoformat(g)) if g else date.today()
    except Exception:
        d_sajt = date.today()
    paths = ["/opstina/", "/predsednicki/", "/predsednicki/opstine/"] + [f"/opstina/{o[0]['slug']}/" for o in ops]
    urls = [f"{BASE}/"] + [BASE + x + sfx for x in paths for sfx in SFX.values()]
    try:
        d_pred = max(d_sajt, date.fromisoformat(pred_iso))
    except Exception:
        d_pred = d_sajt
    lm = lambda u: (d_pred if "/predsednicki/" in u else d_sajt if u == f"{BASE}/" else d_rez).isoformat()
    (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{u}</loc><lastmod>{lm(u)}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    print(f"Stranice opština: {len(ops)} (ćirilica, latinica i engleski), sitemap {len(urls)} adresa")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # objava ide dalje i bez ovih stranica
        print("Stranice opština nisu napravljene:", e, file=sys.stderr)

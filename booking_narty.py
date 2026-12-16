"""
Wyszukiwarka noclegów narciarskich na Booking.com - Włochy i Austria.

Przeszukuje Booking.com dla głównych miejscowości 12 rejonów Dolomiti Superski
oraz pozostałych ośrodków we Włoszech i Austrii (osrodki_osm.json), zbiera oferty (cena, ocena gości 1-10, odległość od
wyciągu podana przez Booking), tworzy ranking i generuje lokalną stronę
ranking.html.

Użycie:
    python booking_narty.py                 # pełne wyszukiwanie + strona
    python booking_narty.py --widoczna      # z widocznym oknem przeglądarki
    python booking_narty.py --tylko-strona  # tylko przebuduj stronę z zapisanych danych
    python booking_narty.py --miejscowosci Canazei "Selva di Val Gardena"
    python booking_narty.py --dolacz        # tylko ośrodki spoza Dolomiti, dołączone do zapisanych danych
"""

import argparse
import asyncio
import json
import math
import random
import re
import sys
import webbrowser
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode

# ---------------------------------------------------------------- KONFIGURACJA
CHECKIN = "2027-01-16"
CHECKOUT = "2027-01-23"
ADULTS = 7
ROOMS = 1
CURRENCY = "EUR"

# Rejony Dolomiti Superski -> miejscowości (przybliżone współrzędne centrum),
# w których szukamy noclegów. Ofertę przypisujemy do najbliższej miejscowości.
DESTINATIONS = {
    "Cortina d'Ampezzo": {"Cortina d'Ampezzo": (46.538, 12.137)},
    "Kronplatz / Plan de Corones": {
        "Brunico": (46.796, 11.936), "San Vigilio di Marebbe": (46.698, 11.932), "Valdaora": (46.760, 12.030),
        "Riscone": (46.777, 11.960), "Rasun Anterselva": (46.776, 12.048), "Chienes": (46.805, 11.837)},
    "Alta Badia": {
        "Corvara in Badia": (46.551, 11.874), "Colfosco": (46.555, 11.857), "La Villa": (46.587, 11.900),
        "San Cassiano": (46.570, 11.932), "Badia": (46.605, 11.892)},
    "Val Gardena / Alpe di Siusi": {
        "Selva di Val Gardena": (46.556, 11.758), "Santa Cristina Val Gardena": (46.560, 11.721),
        "Ortisei": (46.575, 11.672), "Castelrotto": (46.567, 11.560), "Siusi allo Sciliar": (46.545, 11.565),
        "Alpe di Siusi": (46.542, 11.625)},
    "Val di Fassa / Carezza": {
        "Canazei": (46.477, 11.770), "Campitello di Fassa": (46.475, 11.740), "Pozza di Fassa": (46.430, 11.690),
        "Vigo di Fassa": (46.420, 11.673), "Mazzin": (46.457, 11.703), "Nova Levante": (46.430, 11.538),
        "Carezza": (46.410, 11.580)},
    "Arabba / Marmolada": {
        "Arabba": (46.497, 11.874), "Livinallongo del Col di Lana": (46.482, 11.947),
        "Rocca Pietore": (46.433, 11.976), "Malga Ciapela": (46.425, 11.920)},
    "3 Zinnen Dolomites": {
        "Sesto": (46.703, 12.349), "San Candido": (46.733, 12.282), "Dobbiaco": (46.735, 12.222),
        "Moso": (46.697, 12.360)},
    "Val di Fiemme / Obereggen": {
        "Cavalese": (46.290, 11.460), "Predazzo": (46.311, 11.601), "Tesero": (46.291, 11.510),
        "Obereggen": (46.380, 11.527), "Ziano di Fiemme": (46.287, 11.563), "Nova Ponente": (46.415, 11.425)},
    "San Martino di Castrozza / Passo Rolle": {
        "San Martino di Castrozza": (46.262, 11.801), "Fiera di Primiero": (46.176, 11.829),
        "Tonadico": (46.180, 11.840)},
    "Rio Pusteria / Bressanone": {
        "Bressanone": (46.716, 11.657), "Rio di Pusteria": (46.797, 11.667), "Maranza": (46.811, 11.688),
        "Valles": (46.840, 11.630), "Sant'Andrea in Monte": (46.700, 11.703)},
    "Alpe Lusia / San Pellegrino": {
        "Moena": (46.377, 11.660), "Falcade": (46.357, 11.871), "Passo San Pellegrino": (46.378, 11.787),
        "Bellamonte": (46.318, 11.669)},
    "Civetta": {
        "Alleghe": (46.406, 12.020), "Selva di Cadore": (46.448, 12.035), "Val di Zoldo": (46.380, 12.160),
        "Palafavera": (46.420, 12.120)},
}

DOLOMITI_AREAS = list(DESTINATIONS)
# Nazwy rejonów Dolomiti dostają prefiks kraju, jak pozostałe ośrodki ("IT · ...", "AT · ...")
DESTINATIONS = {f"IT · Dolomiti – {a}": t for a, t in DESTINATIONS.items()}
TOWN_COUNTRY = {}   # miejscowość -> kraj do wyszukiwania w Bookingu (domyślnie Italy)

ROOT = Path(__file__).resolve().parent
RESORTS_FILE = ROOT / "osrodki_osm.json"
# Pozostałe ośrodki we Włoszech i Austrii (>= 5 wyciągów), wyznaczone z OpenStreetMap:
# wyciągi pogrupowane w ośrodki, do każdego dobrane miejscowości pokrywające jego wyciągi.
if RESORTS_FILE.exists():
    for _a in json.loads(RESORTS_FILE.read_text(encoding="utf-8")):
        DESTINATIONS[_a["area"]] = {t["name"]: (t["lat"], t["lng"]) for t in _a["towns"]}
        for t in _a["towns"]:
            TOWN_COUNTRY[t["name"]] = t["country"]
# Ośrodki dodane ręcznie (spoza listy z OSM): rejon -> {miejscowość: (lat, lng, kraj)}
EXTRA_DESTINATIONS = {
    "FR · Val Thorens": {"Val Thorens": (45.2977, 6.5800, "France")},
}
for _a, _towns in EXTRA_DESTINATIONS.items():
    DESTINATIONS[_a] = {t: (lat, lng) for t, (lat, lng, _) in _towns.items()}
    for t, (_, _, c) in _towns.items():
        TOWN_COUNTRY[t] = c
# Trasy/wyciągi pobierane dodatkowo poza Włochami i Austrią (bbox: płd, zach, płn, wsch)
EXTRA_SKI_BBOXES = ["45.22,6.40,45.48,6.72"]   # Les 3 Vallées (Val Thorens)
COUNTRY_PL = {"Italy": "Włochy", "Austria": "Austria", "France": "Francja"}

# Ile miejscowości przeszukiwać równocześnie (osobne karty przeglądarki)
PARALLEL = 3

# Oferty dalej niż tyle km od najbliższej z powyższych miejscowości są odrzucane
MAX_KM_FROM_TOWN = 8.0

# Typy obiektów Booking (accommodationTypeId) -> nazwa, czy cały lokal (wynajem)
ACC_TYPES = {
    201: ("Apartament", True), 219: ("Apartamenty / Residence", True), 220: ("Dom wakacyjny", True),
    213: ("Willa", True), 228: ("Chalet", True), 212: ("Park wakacyjny", True),
    204: ("Hotel", False), 208: ("B&B", False), 216: ("Pensjonat", False),
    210: ("Agroturystyka", False), 203: ("Hostel", False), 206: ("Resort", False),
    222: ("Kwatera prywatna", False), 205: ("Motel", False),
}

DATA_FILE = ROOT / "dane_booking.json"
HTML_FILE = ROOT / "ranking.html"

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


# ---------------------------------------------------------------- PARSOWANIE
def find_properties(obj):
    """Rekurencyjnie wyszukuje obiekty SearchResultProperty w JSON-ie Bookinga."""
    if isinstance(obj, dict):
        if obj.get("__typename") == "SearchResultProperty":
            yield obj
        for v in obj.values():
            yield from find_properties(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from find_properties(v)


def find_total(obj):
    if isinstance(obj, dict):
        p = obj.get("pagination")
        if isinstance(p, dict) and "nbResultsTotal" in p:
            return p["nbResultsTotal"]
        for v in obj.values():
            t = find_total(v)
            if t is not None:
                return t
    elif isinstance(obj, list):
        for v in obj:
            t = find_total(v)
            if t is not None:
                return t
    return None


def parse_distance_m(text):
    """'500 m from ski lift' / '1.2 km from ski lift' -> metry."""
    if not text:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(km|m)\b", text)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    return int(round(val * 1000 if m.group(2) == "km" else val))


def g(obj, *path, default=None):
    for p in path:
        if isinstance(obj, dict):
            obj = obj.get(p)
        elif isinstance(obj, list) and isinstance(p, int) and len(obj) > p:
            obj = obj[p]
        else:
            return default
        if obj is None:
            return default
    return obj


def property_url(country, page_name):
    q = urlencode({"checkin": CHECKIN, "checkout": CHECKOUT, "group_adults": ADULTS,
                   "no_rooms": ROOMS, "group_children": 0, "selected_currency": CURRENCY})
    return f"https://www.booking.com/hotel/{country}/{page_name}.pl.html?{q}"


def extract(rec, area, town):
    bp = rec.get("basicPropertyData") or {}
    loc = bp.get("location") or {}
    if not bp.get("id") or not bp.get("pageName"):
        return None
    if g(rec, "soldOutInfo", "isSoldOut"):
        return None

    price_info = rec.get("priceDisplayInfoIrene") or {}
    price = g(price_info, "displayPrice", "amountPerStay", "amountUnformatted")
    if not price:
        return None
    excluded = g(price_info, "excludedCharges", "excludeChargesAggregated", "amountPerStay",
                 "amountUnformatted", default=0) or 0
    before = g(price_info, "priceBeforeDiscount", "amountPerStay", "amountUnformatted", default=0) or 0
    discounts = [g(d, "name", "translation", default="") for d in (price_info.get("discounts") or [])]
    currency = g(price_info, "displayPrice", "amountPerStay", "currency", default=CURRENCY)

    ski_text = g(rec, "location", "skiLiftDistance")
    ski_m = parse_distance_m(ski_text)
    ski_to_door = bool(g(rec, "customBadges", "showSkiToDoor"))
    if ski_to_door and ski_m is None:
        ski_m = 0

    # SSR używa "reviews.totalScore", GraphQL (kolejne strony) "reviewScore.score"
    rev = bp.get("reviews") or bp.get("reviewScore") or {}
    score = rev.get("totalScore") or rev.get("score")
    if not rev.get("showScore", True):
        score = None
    n_reviews = rev.get("reviewsCount") or rev.get("reviewCount") or 0
    cfg = g(rec, "matchingUnitConfigurations", "commonConfiguration") or {}
    unit_names = [g(u, "translation", default="") for u in (cfg.get("unitTypeNames") or [])]
    unit_cfgs = g(rec, "matchingUnitConfigurations", "unitConfigurations", default=[]) or []
    first_unit = " + ".join(u.get("name") or "" for u in unit_cfgs if u.get("name"))
    type_id = bp.get("accommodationTypeId")
    type_name, whole = ACC_TYPES.get(type_id, ("Inny", False))
    if any("entire" in (n or "").lower() for n in unit_names):
        whole = True
    photo = (g(bp, "photos", "main", "highResJpegUrl", "relativeUrl")
             or g(bp, "photos", "main", "highResUrl", "relativeUrl")
             or g(bp, "photos", "main", "lowResUrl", "relativeUrl"))

    return {
        "id": bp["id"],
        "name": g(rec, "displayName", "text", default=bp["pageName"]),
        "url": property_url(loc.get("countryCode") or "it", bp["pageName"]),
        "area": area,
        "town": town,
        "city": loc.get("city") or g(rec, "location", "displayLocation", default=""),
        "address": loc.get("address") or "",
        "lat": loc.get("latitude"),
        "lng": loc.get("longitude"),
        "price": round(float(price) + float(excluded), 2),
        "price_excluded_charges": round(float(excluded), 2),
        "price_before_discount": round(float(before), 2) if before else None,
        "discounts": [d for d in discounts if d],
        "currency": currency,
        "rating": float(score) if score else None,
        "reviews": n_reviews,
        "rating_label": g(rev, "totalScoreTextTag", "translation", default=""),
        "stars": g(bp, "starRating", "value"),
        "type": type_name,
        "whole": whole,
        "ski_text": ski_text or ("Ski-to-door" if ski_to_door else ""),
        "ski_m": ski_m,
        "ski_to_door": ski_to_door,
        "centre": g(rec, "location", "mainDistance", default=""),
        "units": cfg.get("nbUnits") or 1,
        "unit_desc": ", ".join(n for n in unit_names if n),
        "unit_name": first_unit or "",
        "bedrooms": cfg.get("nbBedrooms"),
        "bathrooms": cfg.get("nbBathrooms"),
        "beds": cfg.get("nbAllBeds"),
        "photo": ("https://cf.bstatic.com" + photo) if photo else "",
        "free_cancel": bool(g(rec, "policies", "showFreeCancellation")),
    }


def haversine_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def nearest_town(lat, lng):
    """Zwraca (rejon, miejscowość, km) najbliższej przeszukiwanej miejscowości."""
    best = None
    for area, towns in DESTINATIONS.items():
        for town, coords in towns.items():
            d = haversine_km((lat, lng), coords)
            if best is None or d < best[2]:
                best = (area, town, d)
    return best


# ---------------------------------------------------------------- SCRAPING
def search_url(town):
    q = urlencode({"ss": f"{town}, {TOWN_COUNTRY.get(town, 'Italy')}", "checkin": CHECKIN, "checkout": CHECKOUT,
                   "group_adults": ADULTS, "no_rooms": ROOMS, "group_children": 0,
                   "selected_currency": CURRENCY, "order": "popularity"})
    return f"https://www.booking.com/searchresults.en-gb.html?{q}"


async def dismiss_popups(page):
    for sel in ["#onetrust-accept-btn-handler",
                'button[aria-label="Dismiss sign-in info."]',
                'button[aria-label="Dismiss sign in information."]']:
        try:
            btn = await page.query_selector(sel)
            if btn and await btn.is_visible():
                await btn.click(timeout=2000)
        except Exception:
            pass


async def scrape_town(ctx, area, town, log):
    page = await ctx.new_page()
    collected = {}
    total_holder = {"total": None}

    def add(rec):
        # Ten sam obiekt przychodzi kilka razy (dane strony, zapytania w tle), czasem bez ceny -
        # zachowujemy pierwszą wersję, z której da się odczytać pełną ofertę.
        bid = g(rec, "basicPropertyData", "id")
        if bid and (bid not in collected or extract(collected[bid], area, town) is None):
            collected[bid] = rec

    async def on_response(resp):
        if "graphql" not in resp.url:
            return
        try:
            data = await resp.json()
        except Exception:
            return
        for rec in find_properties(data):
            add(rec)
        t = find_total(data)
        if t is not None:
            total_holder["total"] = t

    page.on("response", on_response)
    try:
        await page.goto(search_url(town), wait_until="domcontentloaded", timeout=90000)
        try:
            await page.wait_for_selector('[data-testid="property-card"], [data-testid="no-results-message"]',
                                         timeout=60000)
        except Exception:
            log(f"   ! brak wyników / blokada dla: {town}")
            return []
        # strona musi się "uruchomić" (skrypty Bookinga), inaczej przewijanie nie doładowuje wyników
        await page.wait_for_timeout(2500)
        await dismiss_popups(page)

        raw = await page.evaluate(
            "() => document.querySelector('script[data-capla-store-data=\"apollo\"]')?.textContent || ''")
        if raw:
            data = json.loads(raw)
            for rec in find_properties(data):
                add(rec)
            total_holder["total"] = find_total(data)
        h1 = await page.evaluate("() => document.querySelector('h1')?.innerText || ''")
        log(f"   {town}: {h1.strip()}")
        # Liczba z nagłówka = oferty w samej miejscowości; dalej Booking dokleja "okolicę",
        # którą i tak pokrywają wyszukiwania sąsiednich miejscowości.
        m = re.search(r"([\d,.]+)\s+propert", h1)
        h1_count = int(re.sub(r"[^\d]", "", m.group(1))) if m else None

        stale = 0
        while True:
            total = total_holder["total"] or 0
            if h1_count is not None:
                total = min(total, h1_count + 5) if total else h1_count
            if total and len(collected) >= total:
                break
            before = len(collected)
            # Booking doładowuje wyniki, gdy ostatnia karta pojawi się na ekranie
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(1200)
            try:
                await page.locator('[data-testid="property-card"]').last.scroll_into_view_if_needed(timeout=5000)
            except Exception:
                pass
            await page.wait_for_timeout(1200)
            await dismiss_popups(page)
            btn = page.locator("button:has-text('Load more results')")
            if await btn.count() > 0:
                try:
                    await btn.first.scroll_into_view_if_needed(timeout=3000)
                    await btn.first.click(timeout=5000)
                except Exception:
                    pass
            await page.wait_for_timeout(2500 + random.randint(0, 1000))
            stale = stale + 1 if len(collected) == before else 0
            if stale >= 3 or len(collected) >= 1000:
                break

        out = [extract(r, area, town) for r in collected.values()]
        out = [p for p in out if p]
        log(f"   -> zebrano {len(out)} ofert z ceną (Booking podaje: {total_holder['total']})")
        return out
    finally:
        await page.close()


def place_prop(prop):
    """Przypisuje ofertę do najbliższej przeszukiwanej miejscowości; False = za daleko od wszystkich."""
    if prop["lat"] is not None and prop["lng"] is not None:
        area_n, town_n, km = nearest_town(prop["lat"], prop["lng"])
        if km > MAX_KM_FROM_TOWN:
            return False
        prop["area"], prop["town"], prop["town_km"] = area_n, town_n, round(km, 1)
    prop["country"] = COUNTRY_PL.get(TOWN_COUNTRY.get(prop["town"], "Italy"), "Włochy")
    return True


def merge(results, props):
    for prop in props:
        if not place_prop(prop):
            continue
        old = results.get(prop["id"])
        if old is None or prop["price"] < old["price"]:
            results[prop["id"]] = prop


async def scrape_all(towns_filter=None, headless=True, areas=None):
    from playwright.async_api import async_playwright

    results = {}
    log = lambda s: print(s, flush=True)
    jobs = [(area, town) for area, towns in DESTINATIONS.items() if areas is None or area in areas
            for town in towns if not towns_filter or town.lower() in towns_filter]
    done = [0]
    sem = asyncio.Semaphore(PARALLEL)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless,
                                          args=["--disable-blink-features=AutomationControlled"])
        ctx = await browser.new_context(locale="en-GB", user_agent=USER_AGENT,
                                        viewport={"width": 1400, "height": 900})
        await ctx.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")

        async def job(i, area, town):
            async with sem:
                await asyncio.sleep(i % PARALLEL * 3)   # rozłożenie startów kart w czasie
                props = []
                for attempt in range(2):
                    try:
                        props = await scrape_town(ctx, area, town, log)
                        break
                    except Exception as e:
                        log(f"   ! błąd przy {town} ({e.__class__.__name__}: {e}); ponawiam...")
                        await asyncio.sleep(5)
                merge(results, props)
                done[0] += 1
                log(f"[{done[0]}/{len(jobs)} = {100 * done[0] // len(jobs)}%] [{area}] {town}: "
                    f"{len(props)} ofert, razem unikalnych {len(results)}")
                await asyncio.sleep(random.uniform(2, 4))

        await asyncio.gather(*(job(i, a, t) for i, (a, t) in enumerate(jobs)))
        await browser.close()
    return list(results.values())


# ---------------------------------------------------------------- TRASY I WYCIĄGI (OSM)
SKI_MAP_FILE = ROOT / "mapa_narciarska_osm.json"
LIFT_TYPES = "cable_car|gondola|mixed_lift|chair_lift|drag_lift|t-bar|j-bar|platter|rope_tow|magic_carpet"
def _overpass_query(region):
    return f"""[out:json][timeout:900][maxsize:2000000000];
{region}
( way["aerialway"~"^({LIFT_TYPES})$"](%s);
  way["piste:type"="downhill"](%s);
  relation["piste:type"="downhill"](%s); );
out geom;"""


def _overpass(query):
    import time
    import requests
    for attempt in range(5):
        try:
            r = requests.post("https://overpass-api.de/api/interpreter", data={"data": query},
                              headers={"User-Agent": "booking-narty-ranking/1.0"}, timeout=1000)
            r.raise_for_status()
            return r.json()["elements"]
        except Exception as e:
            if attempt == 4:
                raise
            print(f"   serwer Overpass zajęty ({e}); ponawiam za {30 * 2 ** attempt} s")
            time.sleep(30 * 2 ** attempt)


OVERPASS_QUERY = _overpass_query(
    '(area["ISO3166-1"="IT"][admin_level=2]; area["ISO3166-1"="AT"][admin_level=2];)->.c;') % (("area.c",) * 3)


def extra_ski_map(bbox):
    """Trasy i wyciągi z prostokąta poza Włochami/Austrią (EXTRA_SKI_BBOXES)."""
    return ski_map_from_osm(_overpass(_overpass_query("") % ((bbox,) * 3)))


def _simplify(pts, tol=0.00005):
    """Douglas-Peucker (stopnie, ~5 m) - zmniejsza rozmiar strony."""
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy) or 1e-12
    dmax, idx = 0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * (pts[i][0] - x1) - dx * (pts[i][1] - y1)) / norm
        if d > dmax:
            dmax, idx = d, i
    if dmax <= tol:
        return [pts[0], pts[-1]]
    return _simplify(pts[:idx + 1], tol)[:-1] + _simplify(pts[idx:], tol)


def ski_map_from_osm(elements):
    """Odpowiedź Overpass -> {"lifts": [[nazwa, typ, punkty]], "pistes": [[nazwa, trudność, punkty]]}."""
    def line(geom):
        pts = [(round(p["lat"], 5), round(p["lon"], 5)) for p in geom if p]
        return [list(p) for p in _simplify(pts)]

    lifts, pistes, seen = [], [], set()
    for e in elements:
        t = e.get("tags", {})
        if e["type"] == "way" and e.get("geometry"):
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            if t.get("aerialway"):
                lifts.append([t.get("name", ""), t["aerialway"], line(e["geometry"])])
            else:
                pistes.append([t.get("piste:name") or t.get("name", ""), t.get("piste:difficulty", ""),
                               line(e["geometry"])])
        elif e["type"] == "relation":
            for m in e.get("members", []):
                if m.get("type") == "way" and m.get("geometry") and m.get("ref") not in seen:
                    seen.add(m.get("ref"))
                    pistes.append([t.get("piste:name") or t.get("name", ""), t.get("piste:difficulty", ""),
                                   line(m["geometry"])])
    return {"lifts": lifts, "pistes": pistes}


def fetch_ski_map():
    """Wyciągi i trasy zjazdowe (z trudnością) we Włoszech i Austrii z OpenStreetMap,
    cache w mapa_narciarska_osm.json. Usuń ten plik, żeby pobrać świeże dane."""
    data = json.loads(SKI_MAP_FILE.read_text(encoding="utf-8")) if SKI_MAP_FILE.exists() else None
    if data is None:
        print("Pobieram wyciągi i trasy z OpenStreetMap (Włochy + Austria, kilka minut)...")
        data = ski_map_from_osm(_overpass(OVERPASS_QUERY))
        data["bboxes"] = []
    # dodatkowe obszary (np. Francja) - dociągane raz i dopisywane do pliku
    missing = [b for b in EXTRA_SKI_BBOXES if b not in data.get("bboxes", [])]
    if not missing and SKI_MAP_FILE.exists():
        return data
    for bbox in missing:
        print(f"Pobieram wyciągi i trasy z OpenStreetMap dla obszaru {bbox}...")
        extra = extra_ski_map(bbox)
        data["lifts"] += extra["lifts"]
        data["pistes"] += extra["pistes"]
        data.setdefault("bboxes", []).append(bbox)
    SKI_MAP_FILE.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wyciągi: {len(data['lifts'])}, odcinki tras: {len(data['pistes'])}")
    return data


def fill_ski_distance(props, ski_map):
    """Booking podaje odległość od wyciągu tylko dla części ofert. Brakujące uzupełniamy
    odległością w linii prostej do najbliższego końca wyciągu (OSM) - ta sama metoda daje
    medianę różnicy ok. 20 m względem wartości Bookinga."""
    grid = {}
    C = 0.05   # ok. 5 km
    for _, typ, pts in (ski_map or {}).get("lifts", []):
        if typ == "magic_carpet" or not pts:
            continue
        for q in (pts[0], pts[-1]):
            grid.setdefault((int(q[0] / C), int(q[1] / C)), []).append(q)
    n = 0
    for p in props:
        if p.get("ski_src") == "osm":
            p["ski_m"] = None
        if p["ski_m"] is not None:
            p["ski_src"] = "booking"
            continue
        p["ski_src"] = None
        if not grid or p["lat"] is None:
            continue
        gx, gy = int(p["lat"] / C), int(p["lng"] / C)
        near = [q for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in grid.get((gx + dx, gy + dy), [])]
        if near:
            d = min(haversine_km((p["lat"], p["lng"]), q) for q in near) * 1000
            p["ski_m"] = int(round(d / 10) * 10)
            p["ski_src"] = "osm"
            n += 1
    print(f"Odległość od wyciągu: z Bookinga {sum(p['ski_src'] == 'booking' for p in props)}, "
          f"oszacowana z mapy {n}, brak {sum(p['ski_src'] is None for p in props)}")


# ---------------------------------------------------------------- KURS PLN
def eur_pln_rate(meta):
    """Średni kurs EUR/PLN z NBP (tabela A). Przy braku sieci zostaje poprzedni kurs z danych."""
    try:
        import requests
        r = requests.get("https://api.nbp.pl/api/exchangerates/rates/a/eur/?format=json", timeout=15)
        r.raise_for_status()
        rate = r.json()["rates"][0]
        meta["pln_rate"], meta["pln_date"] = rate["mid"], rate["effectiveDate"]
        print(f"Kurs EUR/PLN (NBP, {rate['effectiveDate']}): {rate['mid']}")
    except Exception as e:
        print(f"! Nie udało się pobrać kursu z NBP ({e}); kurs: {meta.get('pln_rate', 'brak')}")


# ---------------------------------------------------------------- STRONA HTML
def build_html(props, meta, ski):
    template = (ROOT / "szablon.html").read_text(encoding="utf-8")
    payload = json.dumps({"meta": meta, "props": props, "ski": ski}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    return template.replace("/*__DATA__*/null", payload)


def main():
    ap = argparse.ArgumentParser(description="Ranking noclegów narciarskich z Booking.com - Włochy i Austria")
    ap.add_argument("--widoczna", action="store_true", help="pokaż okno przeglądarki")
    ap.add_argument("--tylko-strona", action="store_true", help="nie pobieraj, tylko zbuduj stronę z dane_booking.json")
    ap.add_argument("--miejscowosci", nargs="*", help="przeszukaj tylko wybrane miejscowości")
    ap.add_argument("--dolacz", action="store_true",
                    help="przeszukaj tylko ośrodki spoza Dolomiti Superski i dołącz do zapisanych danych")
    ap.add_argument("--nie-otwieraj", action="store_true", help="nie otwieraj strony w przeglądarce")
    args = ap.parse_args()

    saved = json.loads(DATA_FILE.read_text(encoding="utf-8")) if DATA_FILE.exists() else None
    if args.tylko_strona:
        props, meta = saved["props"], saved["meta"]
    else:
        meta = {"checkin": CHECKIN, "checkout": CHECKOUT, "adults": ADULTS,
                "nights": (date.fromisoformat(CHECKOUT) - date.fromisoformat(CHECKIN)).days,
                "currency": CURRENCY, "generated": datetime.now().strftime("%Y-%m-%d %H:%M")}
        tf = {t.lower() for t in args.miejscowosci} if args.miejscowosci else None
        areas = None
        if args.dolacz:
            if not saved or (saved["meta"]["checkin"], saved["meta"]["checkout"]) != (CHECKIN, CHECKOUT):
                print("--dolacz: zapisane dane są z innego terminu (albo ich brak) - uruchom pełne wyszukiwanie.")
                sys.exit(1)
            areas = {a for a in DESTINATIONS if not a.startswith("IT · Dolomiti")}
        props = asyncio.run(scrape_all(tf, headless=not args.widoczna, areas=areas))
        if not props:
            print("Nie zebrano żadnych ofert - spróbuj z opcją --widoczna (możliwa blokada anty-bot).")
            sys.exit(1)
        if args.dolacz:
            props = saved["props"] + props
            meta["generated_first"] = saved["meta"].get("generated_first", saved["meta"]["generated"])

    # przypisanie do najbliższej miejscowości (też dla starszych danych) i usunięcie duplikatów
    results = {}
    merge(results, props)
    props = list(results.values())

    ski = None
    try:
        ski = fetch_ski_map()
    except Exception as e:
        print(f"! Nie udało się pobrać mapy tras z OSM ({e}) - mapa bez tras, odległości tylko z Bookinga.")
    fill_ski_distance(props, ski)
    if meta.get("currency") == "EUR":
        eur_pln_rate(meta)
    DATA_FILE.write_text(json.dumps({"meta": meta, "props": props}, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    print(f"\nZapisano {len(props)} unikalnych ofert -> {DATA_FILE.name}")
    HTML_FILE.write_text(build_html(props, meta, ski), encoding="utf-8")
    print(f"Strona z rankingiem: {HTML_FILE}")
    pub = ROOT / "do_publikacji"
    pub.mkdir(exist_ok=True)
    (pub / "index.html").write_text(HTML_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Kopia do GitHub Pages: {pub / 'index.html'}")
    if not args.nie_otwieraj:
        webbrowser.open(HTML_FILE.as_uri())


if __name__ == "__main__":
    main()

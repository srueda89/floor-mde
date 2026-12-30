"""Arriendos MDE: junta avisos de arriendo de varios portales, filtra por criterios
y arma un reporte HTML con lo nuevo desde la última corrida.

Uso:
    python arriendos.py              # corre todo y guarda estado
    python arriendos.py --abrir      # abre el reporte al terminar
    python arriendos.py --solo fincaraiz --sin-guardar   # prueba una fuente sin tocar el estado

Solo stdlib. Config en config.json; marcas (descartados/favoritos/notas) en data/marcas.json.
"""
import argparse
import base64
import csv
import datetime as dt
import html
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
REPORTES = os.path.join(BASE, "reportes")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36"
PAUSA = 0.8  # segundos entre requests al mismo sitio

PAUSAS = {"www.metrocuadrado.com": 2.5}  # 24/12: responde 429 con el ritmo normal

LOG = []
INCOMPLETAS = set()  # fuentes que no se leyeron completas en esta corrida (tope de tiempo)


def log(msg):
    LOG.append(msg)
    print(msg, flush=True)


# ---------------------------------------------------------------- HTTP

def http_get(url, headers=None, intentos=3, encoding=None, con_url=False):
    """Texto de la página. Con con_url=True devuelve (texto, url_final tras redirecciones)."""
    h = {"User-Agent": UA, "Accept-Language": "es-CO,es;q=0.9"}
    h.update(headers or {})
    url = urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]")  # tildes en la URL (antes: UnicodeEncodeError)
    for i in range(intentos):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=40)
            cuerpo = r.read()
            time.sleep(PAUSAS.get(urllib.parse.urlsplit(url).netloc, PAUSA))
            texto = cuerpo.decode(encoding or r.headers.get_content_charset() or "utf-8", "replace")
            return (texto, r.geturl()) if con_url else texto
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429 or i == intentos - 1:  # 404 y compañía no mejoran reintentando
                raise
            if e.code == 429:  # el portal pide bajar el ritmo: respetar Retry-After o esperar 1, 2… min
                ra = e.headers.get("Retry-After") or ""
                time.sleep(min(int(ra) if ra.isdigit() else 60 * (i + 1), 300))
            else:
                time.sleep(10 * (i + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))  # conexión cortada por el portal: esperar antes de volver


# ---------------------------------------------------------------- texto

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def to_int(v):
    try:
        if v in (None, ""):
            return None
        return int(float(str(v).replace(",", ".")))
    except ValueError:
        return None


def to_float(v):
    try:
        if v in (None, ""):
            return None
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


FEATURES = {
    "piscina": ["piscina"],
    "gimnasio": ["gimnasio", " gym", "gym "],
    "parqueadero": ["parqueadero", "garaje", "parqueo"],
    "ascensor": ["ascensor"],
    "balcón": ["balcon", "terraza"],
    "unidad cerrada": ["unidad cerrada", "conjunto cerrado", "urbanizacion cerrada", "enconjuntocerrado",
                       "unidad residencial", "conjunto residencial", "en conjunto", "dentro de unidad", "dentro del conjunto",
                       "en unidad con", "unidad con piscina", "unidad con porteria"],
    "piso alto": ["piso alto", "pisos altos", "excelente vista", "vista panoramica", "vista a la ciudad"],
    "remodelado": ["remodelad", "remodelacion", "renovad", "renovacion", "actualizad", "modernizad", "moderno", "moderna",
                   "modernos", "modernas", "para estrenar", "a estrenar", "estrenar", "recien construid", "obra nueva",
                   "construccion nueva", "apartamento nuevo", "edificio nuevo", "como nuevo", "acabados de lujo",
                   "acabados modernos", "acabados de primera", "acabados de alta", "diseno moderno", "diseno contemporaneo"],
    "tranquilo": ["tranquil", "silencios", "sector residencial", "zona residencial"],
    "sobre vía principal": ["sobre via principal", "sobre la avenida", "sobre avenida"],
    "corto plazo": ["corto plazo", "contrato flexible", "por meses", "minimo 3 meses", "3 meses", "tres meses",
                    "6 meses", "seis meses"],
    "servicios incluidos": ["servicios incluidos", "incluye servicios", "incluidos los servicios", "internet incluido"],
    "portería 24h": ["porteria 24", "vigilancia 24", "vigilancia las 24", "24 horas", "24hrs"],
    "lavadora": ["lavadora"],
    "nevera": ["nevera", "refrigerador"],
    "zona de ropas": ["zona de ropas", "lavanderia"],
    "mascotas": ["mascota", "pet friendly", "petfriendly"],
    "aire acondicionado": ["aire acondicionado", "aireacondicionado"],
    "agua caliente": ["calentador", "agua caliente"],
    "gas": ["gas natural", "red de gas", "instalacion de gas", "instalaciongas"],
}
NEGACIONES = {
    "parqueadero": ["sin parqueadero", "no tiene parqueadero", "no cuenta con parqueadero", "no incluye parqueadero"],
    "ascensor": ["sin ascensor", "no tiene ascensor"],
    "mascotas": ["no se permiten mascotas", "no mascotas", "sin mascotas", "no acepta mascotas", "no se aceptan mascotas",
                 "no se admiten mascotas", "no admite mascotas", "no permite mascotas", "no pets", "prohibido mascotas",
                 "prohibidas las mascotas", "no recibimos mascotas"],
}
# Cuando el aviso niega algo explícitamente queda como chip propio (lo usa el filtro de obligatorios).
NEG_LABEL = {"parqueadero": "sin parqueadero", "ascensor": "sin ascensor", "mascotas": "no admite mascotas"}
RE_AMOBLADO = re.compile(r"amoblad|amueblad|furnished|amoblamiento completo")
RE_NO_AMOBLADO = re.compile(r"sin amoblar|no amoblad|sin amueblar|no amueblad|sin muebles|unfurnished|no esta amoblad")


RE_PARQ_COMUN = re.compile(r"(parqueaderos?|parqueos?|garajes?)\s+(comun(es|al|ales)?|de visitantes?|para visitantes?|visitantes?)")


def detectar_features(texto, extra=()):
    t = " " + norm(texto) + " "
    out = []
    # "parqueadero común/comunal/de visitantes" no es parqueadero propio: se saca del texto antes de buscar
    sin_comun = RE_PARQ_COMUN.sub(" ", t)
    if sin_comun != t and not any(k in sin_comun for k in FEATURES["parqueadero"]) and "parqueadero" not in extra:
        out.append("parqueadero común")
    t = sin_comun
    for f, kws in FEATURES.items():
        if any(n in t for n in NEGACIONES.get(f, [])):
            if f not in extra:  # el dato estructurado del portal manda sobre el texto
                out.append(NEG_LABEL[f])
        elif any(k in t for k in kws):
            out.append(f)
    for f in extra:
        if f and f not in out:
            out.append(f)
    return out


def es_amoblado(texto):
    t = norm(texto)
    return bool(RE_AMOBLADO.search(t)) and not RE_NO_AMOBLADO.search(t)


def tipo_norm(s):
    t = norm(s)
    if "estudio" in t:
        return "apartaestudio"
    if "casa" in t:
        return "casa"
    if "apartamento" in t or "apto" in t:
        return "apartamento"
    return t or "?"


def cel(n):
    """Celular colombiano para wa.me (57 + 3xxxxxxxxx) o None. Descarta placeholders tipo 3100000000."""
    d = re.sub(r"\D", "", str(n or ""))
    if d.startswith("57") and len(d) == 12:
        d = d[2:]
    if len(d) != 10 or d[0] != "3" or re.fullmatch(r"3\d0{7,}", d):
        return None
    return "57" + d


def registro(**kw):
    base = dict(id=None, fuente=None, url=None, titulo="", tipo="?", zona="", barrio="", comuna="",
                canon=None, admin=None, total=None, area=None, habs=None, banos=None, parqueaderos=None,
                estrato=None, lat=None, lon=None, img=None, publicado=None, descripcion="", features=[],
                amoblado=False, admin_nota="", contacto="", whatsapp=None, telefono=None, wa_en_aviso=False,
                direccion="", piso=None, dist_km=None, dist_aprox=False, wa_origen=None, vigilada=None)
    base.update(kw)
    if base["estrato"] is not None and not 1 <= base["estrato"] <= 6:  # 0, 110… = sin dato
        base["estrato"] = None
    if base["area"] is not None and base["area"] > 1000:  # lotes o errores de digitación
        base["area"] = None
    if base["admin"] and base["admin"] <= 12000 and base["fuente"] != "airbnb":  # $1, $100: relleno del anunciante
        base["admin"] = None
    if base["total"] is None and base["canon"]:
        base["total"] = base["canon"] + (base["admin"] or 0)
    return base


# ---------------------------------------------------------------- fuentes

def fuente_fincaraiz(cfg, crit):
    sufijo = f"/hasta-{crit['precio_max']}" + ("/incluyendo-expensas" if crit["precio_max_incluye_admin"] else "")
    for zona, zpaths in cfg["zonas"].items():
        for zpath, tipo in ((z, t) for z in (zpaths if isinstance(zpaths, list) else [zpaths]) for t in crit["tipos"]):
            tslug = cfg["tipos"].get(tipo)  # una zona puede ser una lista de rutas (Centro = Boston + Colón + Prado)
            if not tslug:
                continue
            pagina, ultima = 1, 1
            while pagina <= ultima:
                pag = f"/pagina{pagina}" if pagina > 1 else ""
                url = f"https://www.fincaraiz.com.co/arriendo/{tslug}/{zpath}{sufijo}{pag}?IDmoneda=4"
                h = http_get(url)
                m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
                if not m:
                    log(f"  fincaraiz {zona}/{tipo}: sin __NEXT_DATA__ (¿bloqueo o cambio de página?)")
                    break
                sf = json.loads(m.group(1))["props"]["pageProps"].get("fetchResult", {}).get("searchFast") or {}
                info = sf.get("paginatorInfo") or {}
                ultima = min(info.get("lastPage") or 1, cfg.get("max_paginas", 400))  # 24/12: antes 30 (≈630 avisos por búsqueda)
                if pagina == 1:
                    log(f"  fincaraiz {zona}/{tipo}" + (f" ({zpath})" if isinstance(zpaths, list) else "") + f": {info.get('total', 0)} avisos")
                for it in sf.get("data") or []:
                    yield _fr_item(it, zona)
                pagina += 1


def _fr_item(it, zona):
    price = it.get("price") or {}
    canon = to_int(price.get("amount"))
    admin = to_int((it.get("commonExpenses") or {}).get("amount")) or None
    total = to_int(price.get("admin_included")) or None
    locs = it.get("locations") or {}
    barrio = ((locs.get("location_main") or {}).get("name") or "")
    comuna = ((locs.get("commune") or [{}])[0] or {}).get("name", "") if locs.get("commune") else ""
    facil = [f.get("name", "") for f in (it.get("facilities") or [])]
    desc = it.get("description") or ""
    texto = " ".join([it.get("title") or "", desc, " ".join(facil)])
    ptype = it.get("property_type")
    ptype = ptype.get("name") if isinstance(ptype, dict) else ptype
    area = to_float(it.get("m2apto")) or to_float(it.get("m2Built")) or to_float(it.get("m2"))
    owner = it.get("owner") or {}
    return registro(
        contacto=owner.get("name") or "", whatsapp=owner.get("whatsapp_phone") or None,
        wa_en_aviso=bool(owner.get("has_whatsapp")), direccion=(it.get("address") or "") if it.get("showAddress") else "",
        piso=to_int(it.get("floor")) or None,
        id=f"fincaraiz:{it.get('id')}", fuente="fincaraiz", url="https://www.fincaraiz.com.co" + (it.get("link") or ""),
        titulo=it.get("title") or "", tipo=tipo_norm(ptype), zona=zona, barrio=barrio.title(), comuna=comuna.title(),
        canon=canon, admin=admin, total=total, area=area, habs=to_int(it.get("rooms") or it.get("bedrooms")),
        admin_nota="" if admin else "precio con admin (portal)",
        banos=to_int(it.get("bathrooms")), parqueaderos=to_int(it.get("garage")), estrato=to_int(it.get("stratum")),
        lat=to_float(it.get("latitude")), lon=to_float(it.get("longitude")), img=it.get("img"),
        publicado=it.get("created_at"), descripcion=desc,
        features=detectar_features(texto, ["unidad cerrada"] if it.get("condominium") else []),
        amoblado=es_amoblado(texto) or any("amoblad" in norm(f) for f in facil))


def _m2_initial_results(h):
    partes = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', h)
    s = "".join(json.loads('"' + p + '"') for p in partes)
    i = s.find('"initialResults":')
    if i < 0:
        return None
    obj, _ = json.JSONDecoder().raw_decode(s[i + len('"initialResults":'):])
    return obj


def _partir_precio(lo, hi):
    """Parte [lo, hi] por el precio redondo más cercano al centro (50k, luego 10k) o por la mitad."""
    if hi - lo >= 100000:
        mid = (lo + hi) // 2 // 50000 * 50000
        if lo < mid < hi:
            return [(lo, mid), (mid + 1, hi)]
    c = (lo + hi) // 2
    for paso in (50000, 10000):
        ms = range(-(-lo // paso) * paso, hi + 1, paso)
        if len(ms):
            m = min(ms, key=lambda x: abs(x - c))
            return [t for t in ((lo, m - 1), (m, m), (m + 1, hi)) if t[0] <= t[1]]
    return [(lo, c), (c + 1, hi)]


def fuente_metrocuadrado(cfg, crit):
    """24/12: el portal ignora &from= (siempre devuelve la primera página, ~50): se parte por precio y, si un precio
    exacto no cabe en una página, por área."""
    fallas = 0  # seguidas: si el portal no responde se para y se conserva lo de la corrida anterior
    for zona, zpaths in cfg["zonas"].items():
        for zpath, tipo in ((z, t) for z in (zpaths if isinstance(zpaths, list) else [zpaths]) for t in crit["tipos"]):
            tslug = cfg["tipos"].get(tipo)  # una zona puede ser una lista de rutas
            if not tslug:
                continue
            pila, ids, total0, consultas, cortados = [(0, crit["precio_max"], None)], set(), None, 0, 0
            while pila:
                lo, hi, ar = pila.pop()
                url = (f"https://www.metrocuadrado.com/{tslug}/arriendo/{zpath}/?search=save&leaseRange={lo},{hi}"
                       + (f"&areaRange={ar[0]},{ar[1]}" if ar else ""))
                consultas += 1
                try:
                    d = _m2_initial_results(http_get(url))
                except Exception as e:
                    d = None
                    log(f"  metrocuadrado {zona}/{tipo} {lo}-{hi} {ar or ''}: {type(e).__name__}: {str(e)[:60]}")
                if not d:
                    INCOMPLETAS.add("metrocuadrado")
                    fallas += 1
                    if fallas >= 5:
                        log("  metrocuadrado: 5 consultas seguidas sin datos; se para aquí")
                        return
                    continue
                fallas = 0
                total, res = d.get("totalHits") or 0, d.get("results") or []
                if total0 is None:
                    total0 = total
                for r in res:
                    if r.get("midinmueble") not in ids:
                        ids.add(r.get("midinmueble"))
                        yield _m2_item(r, zona)
                if total > len(res) and res:
                    if lo < hi:
                        pila += [(a, b, None) for a, b in _partir_precio(lo, hi)]
                        continue
                    a, b = ar or (0, 1000)
                    if b - a > 1:
                        m = (a + b) // 2 if ar else 60
                        pila += [(lo, hi, (a, m)), (lo, hi, (m, b))]
                    else:
                        cortados += total - len(res)
            log(f"  metrocuadrado {zona}/{tipo}" + (f" ({zpath})" if isinstance(zpaths, list) else "")
                + f": {len(ids)} leídos de {total0} en {consultas} consultas"
                + (f" (≈{cortados} sin leer)" if cortados else ""))


def _m2_item(r, zona):
    data = r.get("data") or {}
    canon = to_int(r.get("mvalorarriendo"))
    admin = to_int(data.get("mvaloradministracion")) or None
    featured = " ".join(x.strip() for x in (r.get("featured") or []))
    feat_txt = re.sub(r"([a-z])([A-Z])", r"\1 \2", featured).replace(":S", "")
    desc = r.get("comment") or ""
    texto = " ".join([r.get("title") or "", desc, feat_txt])
    loc = r.get("localizacion") or {}
    return registro(
        contacto=data.get("mnombrevisitor") or r.get("OwnerType") or "", whatsapp=cel(r.get("whatsapp")) or cel(r.get("contactPhone")),
        telefono=r.get("contactPhone") or None,
        id=f"metrocuadrado:{r.get('midinmueble')}", fuente="metrocuadrado", url="https://www.metrocuadrado.com" + (r.get("link") or ""),
        titulo=r.get("title") or "", tipo=tipo_norm((r.get("mtipoinmueble") or {}).get("nombre")), zona=zona,
        # 03/11: varios avisos traen mbarrio "NA": el barrio real va en mnombrecomunbarrio
        barrio=((r.get("mbarrio") or "") if norm(r.get("mbarrio") or "") not in ("na", "n a", "n/a", "") else (r.get("mnombrecomunbarrio") or "")).title(),
        comuna=(r.get("mnombrecomunbarrio") or "").title(),
        canon=canon, admin=admin, area=to_float(r.get("areaprivada")) or to_float(r.get("marea")),
        admin_nota="" if admin else "admin no informada",
        habs=to_int(r.get("mnrocuartos")), banos=to_int(r.get("mnrobanos")), parqueaderos=to_int(r.get("mnrogarajes")),
        estrato=to_int(r.get("estrato")), lat=to_float(loc.get("lat")), lon=to_float(loc.get("lon")),
        img=r.get("imageLink"), publicado=None, descripcion=desc,
        features=detectar_features(texto, ["parqueadero"] if (to_int(r.get("mnrogarajes")) or 0) > 0 else []),
        amoblado=es_amoblado(texto) or "amoblado:S" in featured)


def _cc_get(path):
    h = http_get("https://www.ciencuadras.com" + path)
    m = re.search(r'<script id="result-state"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        return None
    s = m.group(1)
    for a, b in [("&q;", '"'), ("&s;", "'"), ("&l;", "<"), ("&g;", ">"), ("&a;", "&")]:
        s = s.replace(a, b)
    for k, v in json.loads(s).items():
        if k.startswith("results-"):
            return v.get("data")
    return None


def fuente_ciencuadras(cfg, crit):
    """24/12: se parte por precio en toda la zona y, si algún precio exacto pasa de 20 avisos, se repite barrio por
    barrio con todo el rango de precio. max_minutos 0 = sin tope."""
    t0 = time.time()
    limite = (cfg.get("max_minutos") or 0) * 60 or float("inf")
    est = {"fallas": 0, "parar": False}

    def consulta(ruta, lo, hi):
        """(resultados dentro del rango, total) o None. Si el rango no tiene avisos, el portal rellena con
        avisos de toda la zona (total = el de la zona): eso cuenta como vacío."""
        if time.time() - t0 > limite or est["fallas"] >= 5:
            if not est["parar"]:
                log(f"  ciencuadras: se para en {ruta} ({'tope de tiempo' if est['fallas'] < 5 else '5 consultas seguidas sin datos'})")
            est["parar"] = True
            INCOMPLETAS.add("ciencuadras")
            return None
        try:
            d = _cc_get(f"/arriendo/{ruta}/desde-{lo}/hasta-{hi}")
        except Exception as e:
            log(f"  ciencuadras {ruta} {lo}-{hi}: {type(e).__name__}")
            d = None
        if not d:
            est["fallas"] += 1
            INCOMPLETAS.add("ciencuadras")
            return None
        est["fallas"] = 0
        res = d.get("results") or []
        dentro = [r for r in res if lo <= (to_int(r.get("rentPrice")) or -1) <= hi]
        if res and not dentro:
            return [], 0
        return dentro, (d.get("total") or 0) if len(dentro) == len(res) else len(dentro)

    for zona, zpath in cfg["zonas"].items():
        for tipo in crit["tipos"]:
            tslug = cfg["tipos"].get(tipo)
            if not tslug:
                continue
            ids, hechos, n, cortados, total0 = set(), set(), 0, 0, None
            cola = [None]  # None = toda la zona; luego, cada barrio que aparezca
            desborde = False
            while cola and not est["parar"]:
                b = cola.pop(0)
                ruta = f"{tslug}/{zpath}" + (f"/{_slug(b)}" if b else "")
                pila = [(cfg.get("precio_desde", 600000), crit["precio_max"])]
                primera = True
                while pila and not est["parar"]:
                    lo, hi = pila.pop()
                    q = consulta(ruta, lo, hi)
                    n += 1
                    if q is None:
                        continue
                    res, total = q
                    if total0 is None:
                        total0 = total
                    for r in res:
                        nb = r.get("neighborhood") or ""
                        if nb and _slug(nb) not in hechos:
                            hechos.add(_slug(nb))
                            cola.append(nb)
                        if r.get("id") not in ids:
                            ids.add(r.get("id"))
                            yield _cc_item(r, zona)
                    if b and primera and not any(_slug(r.get("neighborhood") or "") == _slug(b) for r in res):
                        break  # el portal no reconoce ese barrio y rellena con otra cosa
                    primera = False
                    if total > len(res):
                        if lo < hi:
                            pila += _partir_precio(lo, hi)
                        elif b:
                            cortados += total - len(res)
                        else:
                            desborde = True
                if b is None and not desborde:
                    break  # la zona entera cupo partiendo por precio
            log(f"  ciencuadras {zona}/{tipo}: {len(ids)} leídos de {total0} en {n} consultas, {int((time.time() - t0) / 60)} min"
                + (f" (≈{cortados} sin leer: más de 20 al mismo precio y barrio)" if cortados else ""))
            if est["parar"]:
                return


def _cc_item(r, zona):
    coords = r.get("coordinates") or {}
    extra = []
    if str(r.get("gym")) == "1":
        extra.append("gimnasio")
    if str(r.get("communalPool")) == "1" or str(r.get("privatePool")) == "1":
        extra.append("piscina")
    if (to_int(r.get("garages")) or 0) > 0:
        extra.append("parqueadero")
    tipo = tipo_norm(r.get("realEstateType"))
    renta, admin = to_int(r.get("rentPrice")), to_int(r.get("adminValue")) or None
    if admin and (admin <= 12000 or not renta or admin >= renta):
        admin = None
    canon = renta - admin if admin else renta
    barrio = r.get("neighborhood") or r.get("neighborhoodUser") or ""  # neighborhoodUser lo escribe el anunciante y suele estar mal
    return registro(
        whatsapp=cel(r.get("contactWhatsapp")) or cel(r.get("contactPhone")), telefono=r.get("contactPhone") or None,
        id=f"ciencuadras:{r.get('id')}", fuente="ciencuadras", url="https://www.ciencuadras.com" + (r.get("url") or ""),
        titulo=f"{r.get('realEstateType', '')} en arriendo, {barrio.title()}", tipo=tipo, zona=zona,
        barrio=barrio.title(), comuna=(r.get("locality") or "").title(), canon=canon,
        # 24/12: rentPrice ya trae la admin; antes se sumaba dos veces en el total
        admin=admin, admin_nota="" if admin else "admin incluida (portal)", area=to_float(r.get("privateArea")) or to_float(r.get("area")),
        habs=to_int(r.get("rooms")), banos=to_int(r.get("baths")), parqueaderos=to_int(r.get("garages")),
        estrato=to_int(r.get("stratum")), lat=to_float(coords.get("latitude")), lon=to_float(coords.get("longitude")),
        img=r.get("image"), publicado=(r.get("createdAt") or "")[:10] or None, descripcion="",
        features=detectar_features(r.get("url") or "", extra), amoblado="amoblad" in norm(r.get("url")))


def _hashid(num, salt="PRS.Is.Great.2024*", min_len=8):
    """Hashids mínimo (lo usa Prointegral en las URLs de detalle)."""
    def shuffle(a, s):
        a = list(a)
        if not s:
            return "".join(a)
        acc = v = 0
        for i in range(len(a) - 1, 0, -1):
            v %= len(s)
            n = ord(s[v])
            acc += n
            j = (n + v + acc) % i
            a[i], a[j] = a[j], a[i]
            v += 1
        return "".join(a)
    alpha = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890"
    seps = "".join(c for c in "cfhistuCFHISTU" if c in alpha)
    alpha = "".join(c for c in alpha if c not in seps)
    seps = shuffle(seps, salt)
    if not seps or len(alpha) / len(seps) > 3.5:
        sl = max(2, -(-len(alpha) * 2 // 7))
        if sl > len(seps):
            d = sl - len(seps)
            seps += alpha[:d]
            alpha = alpha[d:]
        else:
            seps = seps[:sl]
    alpha = shuffle(alpha, salt)
    gc = -(-len(alpha) // 12)
    guards, alpha = alpha[:gc], alpha[gc:]
    nid = num % 100
    ret = lot = alpha[nid % len(alpha)]
    alpha = shuffle(alpha, (lot + salt + alpha)[:len(alpha)])
    h, n = "", num
    while True:
        h = alpha[n % len(alpha)] + h
        n //= len(alpha)
        if not n:
            break
    ret += h
    if len(ret) < min_len:
        ret = guards[(nid + ord(ret[0])) % len(guards)] + ret
        if len(ret) < min_len:
            ret += guards[(nid + ord(ret[2])) % len(guards)]
    half = len(alpha) // 2
    while len(ret) < min_len:
        alpha = shuffle(alpha, alpha)
        ret = alpha[half:] + ret + alpha[:half]
        ex = len(ret) - min_len
        if ex > 0:
            ret = ret[ex // 2:ex // 2 + min_len]
    return ret


def _slug(s):
    return re.sub(r"[^a-z0-9-]", "", norm(s).replace(" ", "-"))


def _si(v):
    return v not in (None, "", "0", 0, "false", False, "F", "N", "No")


def fuente_prointegral(cfg, crit):
    """Plataforma de Prointegral (API JSON; la URL pública lleva hashids). La usan varias inmobiliarias: cada una en
    cfg["inmobiliarias"] con su web, su API y su prefijo de id (prointegral:…, cabal:…). Un 404 es 'sin resultados'."""
    inmos = cfg.get("inmobiliarias") or {"prointegral": {"web": "https://www.prointegral.com", "api": "https://admin.prointegral.com",
                                                         "contacto": "Prointegral", "municipios": cfg["municipios"]}}
    for pref, inm in inmos.items():
        yield from _prointegral_inmo(pref, inm, cfg, crit)


def _prointegral_inmo(pref, inm, cfg, crit):
    for zona, mun in inm["municipios"].items():
        for tipo in crit["tipos"]:
            tid = cfg["tipos"].get(tipo)
            if not tid:
                continue
            offset, total = 0, 1
            while offset < total:
                q = urllib.parse.urlencode({"operation_type_id": 1, "department_id": 2, "municipality_id": mun,
                                            "property_types[]": tid, "price_max": crit["precio_max"], "area_min": crit["area_min"],
                                            "offset": offset, "limit": 50})
                try:
                    d = json.loads(http_get(inm["api"] + "/api/properties/search?" + q,
                                            {"Origin": inm["web"], "Accept": "application/json"}, intentos=1))
                except urllib.error.HTTPError as e:
                    if e.code == 404:  # sin resultados
                        log(f"  {pref} {zona}/{tipo}: 0 avisos")
                        break
                    raise
                total = d.get("total") or 0
                props = d.get("properties") or []
                if offset == 0:
                    log(f"  {pref} {zona}/{tipo}: {total} avisos")
                if not props:
                    break
                for p in props:
                    f = {x["name"]: x.get("feat_value") for x in p.get("features") or []}
                    mun_n = (p.get("municipality") or {}).get("name", "")
                    sec = (p.get("sector") or {}).get("name") or p.get("other_sector") or ""
                    ptn = (p.get("property_type") or {}).get("name", "")
                    extra = [n for k, n in (("swimming_pool", "piscina"), ("gym", "gimnasio"), ("elevators", "ascensor"))
                             if _si(f.get(k))] + (["parqueadero"] if _si(f.get("parking")) else [])
                    desc = p.get("description") or ""
                    admin = to_int(p.get("admin_price")) or None
                    tels = [x.get("number") for x in ((p.get("customer") or {}).get("phones") or [])]
                    z = _zona_mde(mun_n, sec)
                    yield registro(
                        contacto=inm["contacto"], telefono=p.get("realtor_phone") or next(iter(tels), None),
                        whatsapp=cel(p.get("realtor_whatsapp")) or next((cel(t) for t in tels if cel(t)), None) or cel(inm.get("whatsapp")),
                        id=f"{pref}:{p['id']}", fuente=pref,
                        url=f"{inm['web']}/property/{_slug(ptn)}-en-arriendo/{_slug(mun_n)}/{_slug(sec)}/{_hashid(p['id'])}/ot/{_hashid(1)}/{p.get('code')}",
                        titulo=f"{ptn} en arriendo en {sec}", tipo=tipo_norm(ptn), zona=zona if z == "Otra" else z,
                        barrio=sec.title(), comuna=mun_n,
                        canon=to_int(p.get("rent_price")), admin=admin, admin_nota="" if admin else "admin no informada",
                        area=to_float(p.get("build_area")), habs=to_int(f.get("alcoves")), banos=to_int(f.get("bathrooms")),
                        parqueaderos=to_int(f.get("parking")), estrato=to_int(p.get("stratum")),
                        lat=to_float(p.get("lat")), lon=to_float(p.get("lng")), img=p.get("photo"),
                        publicado=(p.get("published_at") or "")[:10] or None, descripcion=desc,
                        features=detectar_features(desc, extra), amoblado=_si(f.get("furnished")) or es_amoblado(desc))
                offset += len(props)


def fuente_albertoalvarez(cfg, crit):
    for zona, q0 in cfg["consultas"].items():
        for tipo in crit["tipos"]:
            tslug = cfg["tipos"].get(tipo)
            if not tslug:
                continue
            pagina, ultima, n = 1, 1, 0
            while pagina <= min(ultima, 40):
                q = dict(q0, type=tslug, o=2, page=pagina)  # o=2: precio ascendente
                d = json.loads(http_get("https://backend.albertoalvarez.com/api/mobilia/properties/search?" + urllib.parse.urlencode(q),
                                        {"Accept": "application/json"}))["body"]["Properties"]
                ultima = d.get("last_page") or 1
                caro = False
                for p in d.get("data") or []:
                    precio = to_int(p.get("Price")) or 0
                    if precio > crit["precio_max"]:
                        caro = True
                        break
                    n += 1
                    cf, hf = p.get("CondominiumFeatures") or {}, p.get("HouseholdFeatures") or {}
                    flags = norm(" ".join(k for k, v in {**cf, **hf}.items() if _si(v)))
                    extra = [n_ for k, n_ in (("pool", "piscina"), ("gym", "gimnasio"), ("elevator", "ascensor"),
                                              ("balcon", "balcón"), ("washer", "lavadora"), ("fridge", "nevera")) if k in flags]
                    if (to_int(p.get("Parking")) or 0) > 0:
                        extra.append("parqueadero")
                    desc = p.get("Description") or ""
                    city = q0.get("city", "")
                    yield registro(
                        contacto="Alberto Álvarez" + (f" · {p['AgentFullname'].title()}" if p.get("AgentFullname") else ""),
                        whatsapp=cel(p.get("PortalPhone")) or cel(p.get("BranchPhone")), telefono=p.get("BranchPhone") or None,
                        id=f"albertoalvarez:{p['PropertyId']}", fuente="albertoalvarez",
                        url=f"https://albertoalvarez.com/inmuebles/detalle/arrendamientos/{tslug}/{p['PropertyId']}/{q0.get('zone') or city}-{city}",
                        titulo=f"{(p.get('PropertyType') or '').title()} en arriendo {(p.get('Neighborhood') or '').title()}",
                        tipo=tipo_norm(p.get("PropertyType") or tslug), zona=zona, barrio=(p.get("Neighborhood") or "").title(),
                        comuna=(p.get("Zone") or "").title(), canon=precio, admin=None, admin_nota="admin no informada",
                        area=to_float(p.get("BuiltArea")), habs=to_int(p.get("Rooms")), banos=to_int(p.get("Bathrooms")),
                        parqueaderos=to_int(p.get("Parking")), estrato=to_int(p.get("Stratum")),
                        lat=to_float(p.get("Latitude")), lon=to_float(p.get("Longitude")),
                        img=((p.get("PropertyPhoto") or [{}])[0] or {}).get("PhotoName"),
                        publicado=(p.get("CreatedAt") or "")[:10] or None, descripcion=desc,
                        features=detectar_features(desc, extra), amoblado=es_amoblado(desc))
                if caro:
                    break
                pagina += 1
            log(f"  albertoalvarez {zona}/{tipo}: {n} hasta el tope de precio")


def fuente_espaciourbano(cfg, crit):
    for zona, spec in cfg["consultas"].items():
        for tipo in crit["tipos"]:
            tid = cfg["tipos"].get(tipo)
            if not tid:
                continue
            barrios = spec.get("barrios") or [None]
            n = 0
            for barrio in barrios:
                offset = 0
                while offset < 2000:
                    params = {"pCiudad": spec["pCiudad"], "pTipoInmueble": tid, "nCiudad": spec["nCiudad"]}
                    if barrio:
                        params["nBarrio"] = barrio
                    params["offset"] = offset
                    pagina = "resumen_barrio_arriendos.asp" if barrio else "resumen_ciudad_arriendos.asp"
                    s = http_get(f"https://www.espaciourbano.com/{pagina}?" + urllib.parse.urlencode(params, encoding="latin-1"),
                                 encoding="latin-1")
                    bloques = re.split(r'<div class="row" align="center">', s)[1:]
                    ids_pag, nuevos_pag = 0, 0
                    for blk in bloques:
                        m = re.search(r'Anuncio (\d+) - ([^<]*)</p>\s*<h3>([^<]*)</h3>', blk)
                        if not m:
                            continue
                        ids_pag += 1
                        rid = f"espaciourbano:{m.group(1)}"
                        if rid not in VISTOS_PREVIOS:
                            nuevos_pag += 1
                        nums = re.findall(r'font-size:20px;color:gray">\s*([\d.,]+)', blk)
                        precio = re.search(r'Precio \$([\d,\.]+)', blk)
                        desc_m = re.search(r'</h3></p>\s*<p>(.*?)</p>', blk, re.S)
                        img = re.search(r'<img src="([^"]+fotos[^"]+)"', blk)
                        desc = html.unescape(re.sub(r"<[^>]+>", " ", desc_m.group(1))).strip() if desc_m else ""
                        titulo = html.unescape(m.group(3)).strip()
                        n += 1
                        yield registro(
                            id=rid, fuente="espaciourbano", url=f"https://www.espaciourbano.com/Ficha.asp?xId={m.group(1)}",
                            titulo=titulo, tipo=tipo, zona=zona, barrio=html.unescape(m.group(2)).strip().title(),
                            canon=to_int(re.sub(r"\D", "", precio.group(1))) if precio else None,
                            admin=None, admin_nota="admin no informada",
                            habs=to_int(nums[0]) if nums else None, banos=to_int(nums[1]) if len(nums) > 1 else None,
                            parqueaderos=to_int(nums[2]) if len(nums) > 2 else None,
                            area=to_float(nums[3]) if len(nums) > 3 else None,
                            img=urllib.parse.urljoin("https://www.espaciourbano.com/", img.group(1)) if img else None,
                            descripcion=desc, features=detectar_features(titulo + " " + desc),
                            amoblado=es_amoblado(titulo + " " + desc))
                    # avisos de más reciente a más viejo: si la página ya era toda conocida, no seguir
                    if ids_pag < 50 or (VISTOS_PREVIOS and nuevos_pag == 0):
                        break
                    offset += 50
            log(f"  espaciourbano {zona}/{tipo}: {n} leídos")


def fuente_houm(cfg, crit):
    for zona in cfg["comunas"]:
        pagina, n = 1, 0
        while pagina and pagina < 20:
            q = urllib.parse.urlencode({"for_rental": "true", "mode": "rent", "country": "Colombia", "region": "Antioquia",
                                        "comuna": zona, "min_m_terreno": crit["area_min"], "page": pagina})
            d = json.loads(http_get("https://apis.houm.com/backend/properties/marketplace/?" + q, {"Accept": "application/json"}))
            for p in d.get("results") or []:
                pd = (p.get("property_details") or [{}])[0] or {}
                nb = p.get("neighborhood") or {}
                precios = p.get("price") or [{}]
                canon = to_int(next((x.get("value") for x in precios if x.get("default")), precios[0].get("value")))
                gc = to_int(pd.get("gc")) or None
                incluida = bool(pd.get("is_common_expenses_included"))
                n += 1
                yield registro(
                    id=f"houm:{p['id']}", fuente="houm",
                    url=f"https://houm.com/co/arriendo-{p.get('type')}-antioquia/{urllib.parse.quote((p.get('comuna') or '').lower())}/{p['id']}",
                    titulo=f"{p.get('type')} en {nb.get('neighborhood')}", tipo=tipo_norm("apartamento" if p.get("type") == "departamento" else p.get("type")),
                    zona=zona, barrio=(nb.get("neighborhood") or "").title(), canon=canon,
                    admin=None if incluida else gc, admin_nota="admin incluida (portal)" if incluida else ("" if gc else "admin no informada"),
                    area=to_float(pd.get("m_construidos")), habs=to_int(pd.get("dormitorios")), banos=to_int(pd.get("banos")),
                    parqueaderos=to_int(pd.get("estacionamientos")), lat=to_float(pd.get("latitud")), lon=to_float(pd.get("longitud")),
                    img=((p.get("photos") or [{}])[0] or {}).get("url"), publicado=(p.get("last_publication_date") or "")[:10] or None,
                    features=["parqueadero"] if (to_int(pd.get("estacionamientos")) or 0) > 0 else [],
                    amoblado=_si(pd.get("amoblado")))
            pagina = pagina + 1 if d.get("next") else None
        log(f"  houm {zona}: {n} leídos")


def fuente_santafe(cfg, crit):
    """Arrendamientos Santa Fe. Desde nov-2026 la web es Next.js y carga los avisos de /apisf/properties (JSON, 12 por
    página, con lat/lng). Trae todos los arriendos y filtra acá tipo, precio y zona (sin admin: está en la ficha)."""
    pagina, n, vistos = 1, 0, set()
    while pagina <= cfg.get("max_paginas", 200):
        d = json.loads(http_get(f"https://arrendamientossantafe.com/apisf/properties?page={pagina}&oferta=Arriendo"))
        for it in d.get("results") or []:
            ref = it.get("codigo") or it.get("id")
            if not ref or ref in vistos:
                continue
            vistos.add(ref)
            t = it.get("type") or ""
            if re.search(r"local|oficina|bodega|consultorio|lote|finca|habitaci", norm(t)):
                continue
            tipo = tipo_norm(t)
            if tipo not in crit["tipos"]:
                continue
            canon = to_int(it.get("price_raw"))
            if not canon or canon > crit["precio_max"]:
                continue
            lat, lon = to_float(it.get("lat")), to_float(it.get("lng"))
            barrio, ciudad = it.get("location") or "", it.get("ciudad") or ""
            if not _en_zona(ciudad, barrio, lat, lon):
                continue
            n += 1
            yield registro(
                contacto="Arrendamientos Santa Fe", whatsapp=cel(cfg.get("whatsapp")),
                id=f"santafe:{ref}", fuente="santafe", url=f"https://arrendamientossantafe.com/propiedad/{ref}",
                titulo=f"{t} en arriendo, {barrio}", tipo=tipo, zona=_zona_mde(ciudad, barrio),
                barrio=barrio, comuna=ciudad, canon=canon, admin=None, admin_nota="admin no informada",
                area=to_float(re.sub(r"[^\d.,]", "", it.get("size") or "").replace(",", ".") or None),
                habs=to_int(it.get("bedrooms")), banos=to_int(it.get("bathrooms")), lat=lat, lon=lon,
                img=it.get("image"), features=detectar_features(t))
        if not d.get("has_more"):
            break
        pagina += 1
    log(f"  santafe: {n} en zona y rango de {len(vistos)} leídos ({pagina} páginas)")


def _zona_por_texto(texto, mapa):
    t = norm(texto)
    for clave, zona in mapa.items():
        if norm(clave) in t:
            return zona
    return "Otra"


# Barrio de Medellín → zona, para las fuentes que solo traen barrio. Lo más específico primero (gana la primera clave).
# El mismo mapeo está documentado en config.json → zona.nota_zonas.
ZONA_POR_BARRIO_MDE = {
    "alto de las palmas": "El Poblado", "via las palmas": "El Poblado",  # la loma de Las Palmas no es el barrio Las Palmas
    "san diego": "San Diego", "las palmas": "San Diego", "asomadera": "San Diego",
    # 03/11: zonas nuevas (Laureles, La América, Robledo, Buenos Aires)
    "malibu": "Belén",
    "laureles": "Laureles / Estadio", "estadio": "Laureles / Estadio", "conquistadores": "Laureles / Estadio",
    "san joaquin": "Laureles / Estadio", "carlos e": "Laureles / Estadio", "bolivariana": "Laureles / Estadio",
    "los colores": "Laureles / Estadio", "suramericana": "Laureles / Estadio", "velodromo": "Laureles / Estadio",
    "castellana": "Laureles / Estadio", "acacias": "Laureles / Estadio", "florida nueva": "Laureles / Estadio",
    "naranjal": "Laureles / Estadio", "las mercedes": "Laureles / Estadio", "lorena": "Laureles / Estadio",
    "la america": "La América / Floresta", "floresta": "La América / Floresta", "santa lucia": "La América / Floresta",
    "calasanz": "La América / Floresta", "simon bolivar": "La América / Floresta", "santa monica": "La América / Floresta",
    "el danubio": "La América / Floresta", "santa teresita": "La América / Floresta", "los pinos": "La América / Floresta",
    "ferrini": "La América / Floresta", "ferreni": "La América / Floresta",
    "pilarica": "Robledo / Pilarica", "robledo": "Robledo / Pilarica", "cordoba": "Robledo / Pilarica",
    "san german": "Robledo / Pilarica", "altamira": "Robledo / Pilarica", "bello horizonte": "Robledo / Pilarica",
    "buenos aires": "Buenos Aires", "miraflores": "Buenos Aires", "loreto": "Buenos Aires", "gerona": "Buenos Aires",
    "el salvador": "Buenos Aires", "alejandro echavarria": "Buenos Aires",
    "barrio colombia": "Barrio Colombia / Cerro Nutibara", "santa fe": "Barrio Colombia / Cerro Nutibara",
    "campo amor": "Barrio Colombia / Cerro Nutibara", "villa carlota": "Barrio Colombia / Cerro Nutibara",
    "nutibara": "Barrio Colombia / Cerro Nutibara", "trinidad": "Barrio Colombia / Cerro Nutibara",
    "rodeo alto": "Belén", "belen": "Belén", "fatima": "Belén", "rosales": "Belén", "diego echavarria": "Belén",
    "las playas": "Belén", "los bernal": "Belén", "hondonada": "Belén", "la mota": "Belén", "los alpes": "Belén",
    "granada": "Belén", "la gloria": "Belén", "el rincon": "Belén", "nueva villa": "Belén", "san bernardo": "Belén",
    "guayabal": "Guayabal", "cristo rey": "Guayabal", "cristorey": "Guayabal", "la colina": "Guayabal",
    "el rodeo": "Guayabal", "tenche": "Guayabal", "manzanares": "Guayabal",
    "la candelaria": "Centro", "candelaria": "Centro", "colon": "Centro", "corazon de jesus": "Centro",
    "perpetuo socorro": "Centro", "guayaquil": "Centro", "calle nueva": "Centro", "boston": "Centro",
    "prado": "Centro", "bombona": "Centro", "san benito": "Centro", "estacion villa": "Centro",
    "poblado": "El Poblado", "aguacatala": "El Poblado", "castropol": "El Poblado", "alejandria": "El Poblado",
    "astorga": "El Poblado", "ciudad del rio": "El Poblado", "campestre": "El Poblado", "castillo": "El Poblado",
    "diamante": "El Poblado", "tesoro": "El Poblado", "la florida": "El Poblado", "lalinde": "El Poblado",
    "las lomas": "El Poblado", "las santas": "El Poblado", "encierro": "El Poblado", "gonzalez": "El Poblado",
    "loma del indio": "El Poblado", "balsos": "El Poblado", "naranjos": "El Poblado", "los parra": "El Poblado",
    "manila": "El Poblado", "milla de oro": "El Poblado", "patio bonito": "El Poblado", "provenza": "El Poblado",
    "san lucas": "El Poblado", "santa maria de los angeles": "El Poblado", "transversal": "El Poblado",
    "vizcaya": "El Poblado", "intercontinental": "El Poblado", "san julian": "El Poblado",
    "centro": "Centro",  # al final: "Centro" de Medellín (Envigado e Itagüí ya salieron por municipio)
}
_ZONA_CFG = None


def _zona_cfg():
    """Sección zona de config.json (caja y barrios_ok): las fuentes nuevas la usan para no pedir fichas de lo que evaluar() descarta."""
    global _ZONA_CFG
    if _ZONA_CFG is None:
        _ZONA_CFG = (cargar_config() or {}).get("zona", {})
    return _ZONA_CFG


def _zona_mde(municipio, barrio):
    """Envigado e Itagüí enteros son zona (el tope de minutos en carro filtra el sur de Itagüí); en Medellín decide
    el barrio ('Otra' si no se reconoce)."""
    if "envigado" in norm(municipio):
        return "Envigado"
    if "itagui" in norm(municipio):
        return "Itagüí"
    if "sabaneta" in norm(municipio):
        return "Sabaneta"
    if "bello" in norm(municipio) and "horizonte" not in norm(municipio):
        return "Bello"
    return _zona_por_texto(barrio, ZONA_POR_BARRIO_MDE)


def _en_zona(municipio, barrio, lat=None, lon=None):
    """Mismo criterio que evaluar(): coordenadas contra la caja; sin ellas, zona conocida o barrio de barrios_ok."""
    z = _zona_cfg()
    if lat and lon and "lat_min" in z:
        return z["lat_min"] <= lat <= z["lat_max"] and z["lon_min"] <= lon <= z["lon_max"]
    if _zona_mde(municipio, barrio) != "Otra":
        return True
    b = norm(f"{barrio} {municipio}")
    return any(k in b for k in z.get("barrios_ok", []))


def _cache_ruta(nombre):
    return os.path.join(DATA, f"cache_{nombre}.json")


def _cache_fresco(e, dias):
    """La entrada del caché se leyó hace menos de `dias` días."""
    try:
        return (dt.date.today() - dt.date.fromisoformat(e["leido"])).days < dias
    except (KeyError, TypeError, ValueError):
        return False


def _num(v):
    """Primer número de un texto ('85 m2' → 85.0, '$1.200.000' → 1200000 si se le quitan los puntos antes)."""
    m = re.search(r"\d+(?:[.,]\d+)?", str(v or ""))
    return to_float(m.group(0)) if m else None


def _ld_json(h, tipo=None):
    """Bloques JSON-LD de la página; con `tipo`, el primero de ese @type (o {})."""
    out = []
    for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        try:
            out.append(json.loads(b))
        except ValueError:
            continue
    if tipo is None:
        return out
    return next((d for d in out if isinstance(d, dict) and norm(d.get("@type")) == norm(tipo)), {})


def _aenv_similar(o):
    """Objeto de 'similares' (payload de Next en la ficha) → datos del caché. Trae coordenadas, cosa que la ficha principal no."""
    return dict(tipo=o.get("tipo"), municipio=o.get("municipio") or "", barrio=o.get("barrio") or "",
                titulo=f"{o.get('tipo')} en arriendo · {o.get('ubicacion') or ''}", area=to_float(o.get("area")),
                habs=to_int(o.get("habitaciones")), banos=to_int(o.get("banos")), garajes=to_int(o.get("garajes")),
                precio=to_int(o.get("precio")), admin=to_int(o.get("administracion")) or None,  # suele venir "$undefined"
                estrato=to_int(o.get("estrato")), lat=to_float(o.get("lat")), lon=to_float(o.get("lng")),
                img=o.get("imagen"), descripcion=o.get("descripcion") or "", amoblado=bool(o.get("amoblado")),
                unidad=bool(o.get("unidadCerrada")))


def _aenv_ficha(h):
    """Ficha de arrendamientosenvigadosa.com.co: (datos del inmueble, lista de similares en arriendo)."""
    ld = _ld_json(h, "Product")
    # pares etiqueta/valor que el servidor ya rinde: "Área construida 85 m²", "Estrato 5", "Piso 12", "Unidad cerrada"…
    pares = {norm(k).strip(): re.sub(r"<[^>]+>", "", v) for k, v in
             re.findall(r'<span class="flex-1">([^<]*)</span><span class="font-medium">(.*?)</span>', h)}
    pares.update({norm(k).strip(): v for k, v in re.findall(r'<dt[^>]*>([^<]*)</dt><dd[^>]*>([^<]*)</dd>', h)})
    amen = re.findall(r'<li class="flex items-start gap-2">(?:(?!</li>).)*?<span>([^<]+)</span></li>', h, re.S)
    p = lambda pref: next((v for k, v in pares.items() if k.startswith(pref)), None)
    adm = p("administracion")
    nombre = ld.get("name") or ""
    ubic = nombre.split("·")[-1].strip() if "·" in nombre else ""
    imgs = ld.get("image") or []
    datos = dict(tipo=nombre.split(" en ")[0], municipio=ubic.split(",")[0].strip(),
                 barrio=ubic.split(",", 1)[1].strip() if "," in ubic else "", titulo=nombre,
                 area=_num(p("area")), habs=to_int(_num(p("habitaciones"))), banos=to_int(_num(p("banos"))),
                 garajes=to_int(_num(p("parqueadero"))), precio=to_int((ld.get("offers") or {}).get("price")),
                 admin=to_int(re.sub(r"\D", "", adm)) or None if adm else None, estrato=to_int(_num(p("estrato"))),
                 piso=to_int(_num(p("piso"))), img=imgs[0] if isinstance(imgs, list) and imgs else imgs or None,
                 descripcion=html.unescape(ld.get("description") or ""), amenidades=", ".join(html.unescape(a) for a in amen),
                 unidad="cerrad" in norm(p("unidad")), amoblado=False)
    similares = []
    try:
        partes = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', h)
        s = "".join(json.loads('"' + x + '"') for x in partes)
        i = s.find('"similares":')
        if i >= 0:
            similares, _ = json.JSONDecoder().raw_decode(s[i + len('"similares":'):])
    except ValueError:
        pass
    return datos, [o for o in similares if isinstance(o, dict) and o.get("modo") == "arriendo"]


def fuente_arrendamientosenvigado(cfg, crit):
    """Arrendamientos Envigado S.A.S. El listado se arma en el navegador: se sacan los inmuebles del sitemap y los datos
    de cada ficha. Las fichas se guardan en data/cache_arrendamientosenvigado.json y no se vuelven a pedir mientras el
    lastmod del sitemap no cambie (o el aviso ya se haya visto) y tengan menos de refrescar_dias."""
    base = cfg.get("base", "https://arrendamientosenvigadosa.com.co")
    sm = http_get(base + "/sitemap.xml")
    rx = re.compile(r"/inmueble/(apartamento|apartaestudio|casa(?:-campestre)?)-arriendo-(" + "|".join(cfg["municipios"])
                    + r")-([a-z0-9-]+)-(\d+)$")
    cands, fuera, lastmod_de = [], 0, {}
    for loc, lastmod in re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]*)</lastmod>", sm):
        m = rx.search(loc)
        if not m:
            continue
        tipo, mun, bslug, code = m.groups()
        lastmod_de[code] = lastmod
        if tipo_norm(tipo) not in crit["tipos"] or not _en_zona(mun, bslug.replace("-", " ")):
            fuera += 1  # barrio de Medellín fuera de zona: ni se pide la ficha
            continue
        cands.append((code, loc, lastmod))
    log(f"  arrendamientosenvigado: {len(cands)} en el sitemap dentro de zona ({fuera} fuera de zona o tipo)")
    ruta = _cache_ruta("arrendamientosenvigado")
    cache = cargar(ruta, {})
    hoy, dias = dt.date.today().isoformat(), cfg.get("refrescar_dias", 7)
    fichas, sin_ficha, no_disp, n = 0, 0, 0, 0
    try:
        for code, loc, lastmod in cands:
            e = cache.get(code)
            rid = f"arrendamientosenvigado:{code}"
            fresco = e and _cache_fresco(e, dias) and (e.get("lastmod") == lastmod or rid in VISTOS_PREVIOS)
            if not fresco:
                if fichas >= cfg.get("max_fichas_por_corrida", 350):
                    sin_ficha += 1
                    if not e:
                        continue
                else:
                    fichas += 1
                    try:
                        datos, similares = _aenv_ficha(http_get(loc))
                    except urllib.error.HTTPError as err:
                        if err.code in (404, 410):  # retirado aunque siga en el sitemap
                            cache.pop(code, None)
                            continue
                        raise
                    for o in similares:  # vienen completos: se guardan para no pedir sus fichas
                        sc = str(o.get("code") or "")
                        if sc and sc in lastmod_de:
                            prev = (cache.get(sc) or {}).get("datos") or {}
                            nuevos = {k: v for k, v in _aenv_similar(o).items() if v not in (None, "")}
                            cache[sc] = {"lastmod": lastmod_de[sc], "leido": hoy, "datos": dict(prev, **nuevos)}
                    prev = (cache.get(code) or {}).get("datos") or {}
                    cache[code] = {"lastmod": lastmod, "leido": hoy,
                                   "datos": dict(prev, **{k: v for k, v in datos.items() if v not in (None, "")})}
                    e = cache[code]
                    if not datos.get("precio"):
                        no_disp += 1  # "Inmueble no disponible" (200) aunque siga en el sitemap
            d = e["datos"]
            if not d.get("precio") or d["precio"] > crit["precio_max"]:
                continue
            extra = (["parqueadero"] if (d.get("garajes") or 0) > 0 else []) + (["unidad cerrada"] if d.get("unidad") else [])
            texto = " ".join([d.get("titulo") or "", d.get("descripcion") or "", d.get("amenidades") or ""])
            n += 1
            yield registro(
                contacto=cfg.get("contacto", "Arrendamientos Envigado"), whatsapp=cel(cfg.get("whatsapp")),
                telefono=cfg.get("telefono"), id=rid, fuente="arrendamientosenvigado", url=loc,
                titulo=d.get("titulo") or "", tipo=tipo_norm(d.get("tipo")), zona=_zona_mde(d.get("municipio"), d.get("barrio")),
                barrio=(d.get("barrio") or "").title(), comuna=d.get("municipio") or "", canon=d["precio"],
                admin=d.get("admin"), admin_nota="" if d.get("admin") else "admin no informada", area=d.get("area"),
                habs=d.get("habs"), banos=d.get("banos"), parqueaderos=d.get("garajes"), estrato=d.get("estrato"),
                lat=d.get("lat"), lon=d.get("lon"), img=d.get("img"), descripcion=d.get("descripcion") or "",
                piso=d.get("piso"), features=detectar_features(texto, extra),
                amoblado=bool(d.get("amoblado")) or es_amoblado(texto))
    finally:
        vigentes = set(lastmod_de)
        guardar(ruta, {k: v for k, v in cache.items() if k in vigentes})  # lo que salió del sitemap se olvida
    log(f"  arrendamientosenvigado: {n} hasta el tope de precio · {fichas} fichas pedidas"
        + (f" · {no_disp} no disponibles" if no_disp else "")
        + (f" · {sin_ficha} pendientes por tope de fichas" if sin_ficha else ""))


def _wasi_ficha(f):
    """Ficha Wasi: estrato, piso, barrio real, coordenadas, WhatsApp y descripción."""
    pares = {norm(k).strip(): html.unescape(v).strip() for k, v in re.findall(r'<strong>([^<:]+):</strong>\s*([^<]*)</li>', f)}
    ld = next((d for d in _ld_json(f) if isinstance(d, dict) and d.get("geo")), {})
    geo = ld.get("geo") or {}
    lat = re.search(r"var latitude\s*=\s*'(-?[\d.]+)'", f)
    lon = re.search(r"var longitude\s*=\s*'(-?[\d.]+)'", f)
    wa = re.search(r"wa\.me/(\d+)", f)
    adm = next((v for k, v in pares.items() if "administracion" in k), None)
    if adm is None:
        m = re.search(r"[Aa]dministraci[oó]n[^$0-9<]{0,40}\$\s*([\d.,]{5,})", f)
        adm = m.group(1) if m else None
    desc = ld.get("description") or (re.search(r'<meta name="description" content="([^"]*)"', f) or [None, ""])[1]
    tels = re.findall(r"\+?\d{10,12}", str(ld.get("telephone") or ""))
    return dict(estrato=to_int(_num(pares.get("estrato"))), piso=to_int(_num(pares.get("piso"))),
                barrio=pares.get("zona / barrio") or "", admin=to_int(re.sub(r"\D", "", adm)) or None if adm else None,
                lat=to_float(geo.get("latitude")) or (to_float(lat.group(1)) if lat else None),
                lon=to_float(geo.get("longitude")) or (to_float(lon.group(1)) if lon else None),
                whatsapp=cel(wa.group(1)) if wa else next((cel(t) for t in tels if cel(t)), None),
                telefono=tels[0] if tels else None, descripcion=html.unescape(desc or ""),
                amenidades=", ".join(html.unescape(a) for a in re.findall(r'<li class="col-sm-4">([^<]*)</li>', f)))


def fuente_wasi(cfg, crit):
    """Inmobiliarias sobre la plataforma Wasi (mismo HTML en todas). Listado con filtro de precio en el servidor;
    la ficha (estrato, coordenadas, WhatsApp) solo para lo que está en zona y no está en data/cache_wasi.json."""
    ruta = _cache_ruta("wasi")
    cache = cargar(ruta, {})
    hoy, fichas, max_f = dt.date.today().isoformat(), 0, cfg.get("max_fichas_por_corrida", 150)
    try:
        for dominio, nombre in cfg["inmobiliarias"].items():
            corto = dominio.split(".")[0].replace("inmobiliaria", "") or dominio
            for tipo in crit["tipos"]:
                spec = cfg["tipos"].get(tipo)
                if not spec:
                    continue
                tslug, tid = spec
                pagina, ultima, n, fuera = 1, 1, 0, 0
                while pagina <= min(ultima, cfg.get("max_paginas", 200)):
                    h = http_get(f"https://{dominio}/s/{tslug}/alquiler?id_property_type={tid}&business_type%5B0%5D=for_rent"
                                 f"&min_price=0&max_price={crit['precio_max']}&order_by=min_price&order=asc&page={pagina}")
                    ultima = max([ultima] + [int(x) for x in re.findall(r"[?&;]page=(\d+)", h)])
                    cards = h.split('<div class="item ')[1:]
                    if not cards:
                        break
                    for c in cards:
                        m = re.search(r'href="(https?://[^"/]+/([a-z]+)-(?:alquiler|arriendo)-([a-z0-9-]+)/(\d+))"', c)
                        if not m:
                            continue
                        url, ptipo, slug, pid = m.groups()
                        mun = next((x for x in cfg["municipios"] if slug == x or slug.endswith("-" + x)), None)
                        precio = re.search(r"\$\s*([\d.,]+)\s*<small>", c)
                        canon = to_int(re.sub(r"\D", "", precio.group(1))) if precio else None
                        if not mun or (canon or 0) > crit["precio_max"]:
                            fuera += 1  # Sabaneta, Itagüí, Bello… o caro: ni se mira
                            continue
                        barrio = slug[:-len(mun) - 1].replace("-", " ") if slug != mun else ""
                        nums = {norm(k).strip(): to_int(v) for v, k in re.findall(r"<strong>(\d+)</strong>\s*([^<]+)", c)}
                        g = lambda *pref: next((v for k, v in nums.items() if k.startswith(pref)), None)
                        rid = f"wasi:{corto}:{pid}"
                        d = (cache.get(rid) or {}).get("datos")
                        if (d is None and fichas < max_f and tipo_norm(ptipo) in crit["tipos"]
                                and _en_zona(mun, barrio) and rid not in VISTOS_PREVIOS):
                            fichas += 1
                            try:
                                d = _wasi_ficha(http_get(url))
                                cache[rid] = {"leido": hoy, "datos": d}
                            except urllib.error.HTTPError as e:
                                log(f"  ficha {rid}: HTTP {e.code}")
                        d = d or {}
                        if d.get("barrio"):
                            barrio = d["barrio"]
                        garajes = g("garaje", "parqueadero")
                        titulo = html.unescape(re.sub(r"<[^>]+>", "", (re.search(r'class="t8-title link">(.*?)</a>', c, re.S)
                                                                        or [None, ""])[1])).strip()
                        img = re.search(r'src="(https://image\.wasi\.co/[^"]+)"', c)
                        texto = " ".join([titulo, d.get("descripcion") or "", d.get("amenidades") or ""])
                        n += 1
                        yield registro(
                            contacto=nombre, whatsapp=d.get("whatsapp"), telefono=d.get("telefono"),
                            id=rid, fuente="wasi", url=url, titulo=titulo, tipo=tipo_norm(ptipo),
                            zona=_zona_mde(mun, barrio), barrio=barrio.title(),
                            comuna={"envigado": "Envigado", "itagui": "Itagüí"}.get(mun, "Medellín"), canon=canon,
                            admin=d.get("admin"), admin_nota="" if d.get("admin") else "admin no informada",
                            area=to_float(g("area")), habs=g("alcoba", "habitacion"), banos=g("bano"),
                            parqueaderos=garajes, estrato=d.get("estrato"), piso=d.get("piso"),
                            lat=d.get("lat"), lon=d.get("lon"), img=img.group(1) if img else None,
                            descripcion=d.get("descripcion") or "",
                            features=detectar_features(texto, ["parqueadero"] if (garajes or 0) > 0 else []),
                            amoblado=es_amoblado(texto))
                    pagina += 1
                log(f"  wasi {nombre}/{tipo}: {n} leídos" + (f" ({fuera} de otros municipios o caros)" if fuera else ""))
    finally:
        guardar(ruta, cache)
    if fichas:
        log(f"  wasi: {fichas} fichas pedidas")


_PALABRAS_NUM = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6}


def _num_palabra(s):
    """'2 Alcobas' → 2, 'Una Alcoba' → 1, 'Dos Baños' → 2 (Ábaco escribe algunos números en letras)."""
    t = norm(html.unescape(s or "")).strip()
    m = re.match(r"(\d+)", t)
    if m:
        return int(m.group(1))
    return _PALABRAS_NUM.get(t.split(" ")[0]) if t else None


def _simi_tarjetas(h, base):
    """Tarjetas de un listado SIMI. Hay dos plantillas: 'listing-item' (Ábaco, Colonia) y 'property_item' (Garantía).
    Devuelve dicts con code, url, tipo, mun, barrio, canon, area, habs, banos, img, desc."""
    out = []
    if "listing-item" in h:
        for c in re.split(r"<div class='listing-item", h)[1:]:
            g = lambda rx: (re.search(rx, c, re.S) or [None, None])[1]
            code = g(r"href='/inmueble/(\d+)/Arriendo")
            if not code:
                continue
            ubic = html.unescape(g(r"fa-map-marker'></i>([^<]+)<") or "").strip()
            mun, _, barrio = (x.strip() for x in ubic.partition(","))
            lis = re.findall(r"<li>(.*?)</li>", g(r"<ul class='listing-details'>(.*?)</ul>") or "", re.S)
            det = [html.unescape(re.sub(r"<[^>]+>", " ", x)).strip() for x in lis]
            img = g(r"src='(//[^']+/fotos/[^']+)'")
            out.append(dict(code=code, url=f"{base}/inmueble/{code}/Arriendo/",
                            tipo=html.unescape(g(r"<span id='titulo\d+'>([^<]+)</span>") or "").split(" - ")[0],
                            mun=mun, barrio=barrio, canon=to_int(re.sub(r"\D", "", g(r"<span id='precio\d+'>\$?([\d,.]+)") or "")),
                            area=next((_num(x) for x in det if re.search(r"m\s*2", x)), None),
                            habs=next((_num_palabra(x) for x in det if "alcoba" in norm(x)), None),
                            banos=next((_num_palabra(x) for x in det if "bano" in norm(x)), None),
                            img=("https:" + img) if img else None, desc=""))
    else:
        for c in h.split('<div class="property_item">')[1:]:
            g = lambda rx: (re.search(rx, c, re.S) or [None, None])[1]
            m = re.search(r'href="(/inmueble/(\d+)-[^"]*)"', c)
            if not m:
                continue
            # 'San Jose, Envigado': en esta plantilla el barrio va primero
            barrio, _, mun = (x.strip() for x in html.unescape(g(r"<h4>\s*([^<]+)</h4>") or "").rpartition(","))
            img = g(r'<img src="(//[^"]+/fotos/[^"]+)"')
            ruta = urllib.parse.quote(html.unescape(m.group(1)), safe="/-")
            out.append(dict(code=m.group(2), url=base + ruta,
                            tipo=html.unescape(g(r'<h3 class="captlize"><a[^>]*>([^<]+)</a>') or "").split(" - ")[0],
                            mun=mun, barrio=barrio, canon=to_int(re.sub(r"\D", "", g(r'<p class="pull-md-left">\$?([\d,.]+)') or "")),
                            area=_num(g(r"([\d.,]+)\s*m<sup>2")), habs=to_int(g(r'icon-bed"></i>\s*(\d+)')),
                            banos=to_int(_num(g(r'icon-safety-shower"></i>\s*([\d.]+)'))),
                            img=("https:" + img) if img else None,
                            desc=html.unescape(re.sub(r"<[^>]+>", " ", g(r'<div class="proerty_text">.*?<p>(.*?)</p>') or "")).strip()))
    return out


def _simi_ficha(f):
    """Ficha SIMI (las dos plantillas): garajes, estrato, comodidades, descripción y asesor con WhatsApp."""
    sin_tags = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", s or "", flags=re.S))).strip()
    com = re.findall(r'<ul class="(?:property-features[^"]*|bloques[^"]*)">(.*?)</ul>', f, re.S)
    comodidades = ", ".join(sin_tags(x) for blq in com for x in re.findall(r"<li>(.*?)</li>", blq, re.S))
    desc = (re.search(r'id="lbldescripcionpropiedad">.*?</h3>(.*?)<!-- Property Description / End -->', f, re.S)
            or re.search(r"<h4>DESCRIPCI[ÓO]N:</h4>(.*?)</div>", f, re.S))
    ase = re.search(r"<h4>([^<]+)</h4>\s*<br\s*/?>\s*<span><i class=\"fa fa fa-whatsapp\"></i>\s*(\d+)", f)
    wa = re.search(r"api\.whatsapp\.com/send\?phone=(\d+)", f)
    est = (re.search(r"<b>Estrato</b></td>\s*<td[^>]*>\s*([1-6])\b", f) or re.search(r"[Ee]strato\D{0,30}?([1-6])\b", f))
    gar = (re.search(r"Garajes\s*<span>\s*(\d+)", f) or re.search(r"(?:Garajes?|Parqueaderos?)\s*:\s*(\d+)", comodidades))
    return dict(garajes=to_int(gar.group(1)) if gar else None, estrato=int(est.group(1)) if est else None,
                comodidades=comodidades, descripcion=sin_tags(desc.group(1)) if desc else "",
                asesor=html.unescape(ase.group(1)).strip().title() if ase else "",
                whatsapp=cel(wa.group(1)) if wa else (cel(ase.group(2)) if ase else None))


def fuente_simi(cfg, crit):
    """Inmobiliarias sobre SIMI (Ábaco, Garantía, Colonia). Listado HTML paginado; la ficha (garajes, estrato,
    comodidades, asesor con WhatsApp) se pide una vez por inmueble y queda en data/cache_<prefijo>.json.
    Los ids llevan el prefijo de cada inmobiliaria (abaco:…, garantia:…) y ese prefijo es también la 'fuente'."""
    for pref, inm in cfg["inmobiliarias"].items():
        base, ruta = inm["base"], _cache_ruta(pref)
        cache = cargar(ruta, {})
        hoy, fichas, max_f = dt.date.today().isoformat(), 0, inm.get("max_fichas_por_corrida", cfg.get("max_fichas_por_corrida", 120))
        try:
            for nombre_c, path in inm["consultas"].items():
                url0 = base + path.format(precio_max=crit["precio_max"])
                url, paginas, n, vistos = url0, 0, 0, set()
                while url and paginas < cfg.get("max_paginas", 200):
                    try:
                        h = http_get(url)
                    except urllib.error.HTTPError as e:  # una consulta caída no tumba las otras inmobiliarias
                        log(f"  ERROR {pref} {nombre_c}: HTTP {e.code} en {url}")
                        break
                    paginas += 1
                    tarjetas = _simi_tarjetas(h, base)
                    nuevas = 0
                    for t in tarjetas:
                        if t["code"] in vistos:
                            continue
                        vistos.add(t["code"])
                        nuevas += 1
                        tipo = tipo_norm(t["tipo"])
                        if (not t["canon"] or t["canon"] > crit["precio_max"] or tipo not in crit["tipos"]
                                or norm(t["mun"]) not in cfg["municipios"]):
                            continue  # consultas sin filtro de precio, clase o municipio en la URL
                        rid = f"{pref}:{t['code']}"
                        lugar = f"{t['barrio']} {t['mun']}"  # Colonia pone 'Belen' como municipio
                        d = (cache.get(rid) or {}).get("datos")
                        if d is None and fichas < max_f and _en_zona(t["mun"], lugar) and rid not in VISTOS_PREVIOS:
                            fichas += 1
                            d = _simi_ficha(http_get(t["url"]))
                            cache[rid] = {"leido": hoy, "datos": d}
                        d = d or {}
                        texto = " ".join([t["tipo"], t["desc"], d.get("comodidades") or "", d.get("descripcion") or ""])
                        n += 1
                        yield registro(
                            contacto=inm["nombre"] + (f" · {d['asesor']}" if d.get("asesor") else ""),
                            whatsapp=d.get("whatsapp") or cel(inm.get("whatsapp")), telefono=inm.get("telefono"),
                            id=rid, fuente=pref, url=t["url"], titulo=f"{t['tipo']} en arriendo, {t['barrio'].title()}",
                            tipo=tipo, zona=_zona_mde(t["mun"], lugar), barrio=t["barrio"].title(), comuna=t["mun"],
                            canon=t["canon"], admin=None, admin_nota="admin no informada", area=t["area"], habs=t["habs"],
                            banos=t["banos"], parqueaderos=d.get("garajes"), estrato=d.get("estrato"), img=t["img"],
                            descripcion=d.get("descripcion") or t["desc"],
                            features=detectar_features(texto, ["parqueadero"] if (d.get("garajes") or 0) > 0 else []),
                            amoblado=es_amoblado(texto))
                    # paginación: Ábaco/Colonia traen enlace 'next'; Garantía solo el total ('17 Encontrados', 16 por página)
                    sig = re.search(r'<a href="([^"]+)" class="next"', h)
                    tot = re.search(r"(\d+)\s+Encontrados", h)
                    if sig:
                        url = urllib.parse.urljoin(base, html.unescape(sig.group(1)))
                    elif tot and nuevas and len(vistos) < int(tot.group(1)):
                        url = url0 + ("" if url0.endswith("/") else "/") + str(paginas + 1)
                    else:
                        url = None
                log(f"  {pref} {nombre_c}: {n} leídos en {paginas} páginas")
        finally:
            guardar(ruta, cache)
        if fichas:
            log(f"  {pref}: {fichas} fichas pedidas")


def fuente_spa_domus(cfg, crit):
    """Inmobiliarias con la web de Domus (misma API JSON pública): Uribienes y Arrendamientos Las Vegas. El listado ya
    trae canon, admin, estrato, coordenadas y descripción, así que no se piden fichas. robots.txt solo cierra las
    páginas /inmuebles/…; la API no."""
    for dominio, inm in cfg["inmobiliarias"].items():
        for mun, city in cfg["ciudades"].items():
            pagina, ultima, n, total = 1, 1, 0, 0
            while pagina <= min(ultima, cfg.get("max_paginas", 200)):
                d = json.loads(http_get(f"https://{dominio}/api/properties?biz=1&city={city}&pcmin=0"
                                        f"&pcmax={crit['precio_max']}&page={pagina}", {"Accept": "application/json"}))
                ultima, total = d.get("last_page") or 1, d.get("total") or 0
                for p in d.get("data") or []:
                    tipo = tipo_norm(p.get("type"))
                    if tipo not in crit["tipos"]:
                        continue
                    desc = p.get("description") or ""
                    barrio = (p.get("neighborhood") or "").strip()
                    admin = to_int(p.get("administration")) or None
                    garajes = to_int(p.get("parking"))
                    tel_aviso = re.search(r"(?<!\d)(3\d{9})(?!\d)", re.sub(r"(?<=\d)[ .-](?=\d)", "", desc))
                    n += 1
                    yield registro(
                        contacto=p.get("real_state_name") or inm["nombre"],
                        whatsapp=(cel(tel_aviso.group(1)) if tel_aviso else None) or cel(inm.get("whatsapp")),
                        telefono=inm.get("telefono"), id=f"{inm['prefijo']}:{p.get('codpro')}", fuente=inm["prefijo"],
                        url=f"https://{dominio}/inmuebles/{p.get('codpro')}",
                        titulo=f"{(p.get('type') or '').title()} en arriendo, {barrio.title()}", tipo=tipo,
                        zona=_zona_mde(mun, barrio), barrio=barrio.title(), comuna=(p.get("city") or mun).strip(),
                        canon=to_int(p.get("rent")) or to_int(p.get("price")), admin=admin,
                        admin_nota="" if admin else "admin no informada", area=to_float(p.get("area_cons")) or None,
                        habs=to_int(p.get("bedrooms")), banos=to_int(p.get("bathrooms")), parqueaderos=garajes,
                        estrato=to_int(p.get("stratum")), lat=to_float(p.get("latitude")) or None,
                        lon=to_float(p.get("longitude")) or None, img=p.get("image1"),
                        publicado=(p.get("consignation_date") or "")[:10] or None, descripcion=desc,
                        features=detectar_features(desc, ["parqueadero"] if (garajes or 0) > 0 else []),
                        amoblado=es_amoblado(desc))
                pagina += 1
            log(f"  {inm['prefijo']} {mun}: {n} de {total} avisos")


def _pares_strong(f):
    """Pares '<strong>Etiqueta:</strong> valor' de una ficha (Wasi, Duque Giraldo) → {etiqueta normalizada: valor}."""
    return {norm(k).strip(): html.unescape(v).strip() for k, v in re.findall(r"<strong>([^<:]+):</strong>\s*([^<]*)</li>", f)}


def fuente_bemsa(cfg, crit):
    """Bemsa (HTML propio). Listado con filtro de precio, 12 por página y el total en `var cantidad`; la ficha
    (estrato, admin, comodidades, asesor) una vez por inmueble en data/cache_bemsa.json. Sin coordenadas."""
    base, ruta = "https://bemsa.com.co", _cache_ruta("bemsa")
    cache = cargar(ruta, {})
    hoy, fichas, max_f = dt.date.today().isoformat(), 0, cfg.get("max_fichas_por_corrida", 120)
    try:
        for mun, ciudad in cfg["ciudades"].items():
            for tipo in crit["tipos"]:
                tid = cfg["tipos"].get(tipo)
                if not tid:
                    continue
                pagina, total, n = 1, 1, 0
                while (pagina - 1) * 12 < total and pagina <= cfg.get("max_paginas", 200):
                    h = http_get(f"{base}/arriendos.php?page={pagina}&tipo={tid}&departamento=0&ciudad={ciudad}&barrio=0"
                                 f"&pdesde=0&phasta={crit['precio_max']}&adesde=&ahasta=")
                    total = to_int((re.search(r"var cantidad\s*=\s*'(\d+)'", h) or [None, "0"])[1]) or 0
                    for c in h.split('<div class="item">')[1:]:
                        g = lambda rx: (re.search(rx, c, re.S) or [None, None])[1]
                        code = g(r"detail-property\.php\?codigo=([\w-]+)")
                        if not code:
                            continue
                        canon = to_int(re.sub(r"\D", "", g(r'<div class="item-price">\$?([\d,.]+)') or ""))
                        barrio = html.unescape(g(r'fa-map-marker"></i>\s*([^<]+)<') or "").strip()
                        tit = html.unescape(g(r'<h4 class="item-title"><b>([^<]+)</b>') or "")  # 'Apartamento-Envigado'
                        if not canon or canon > crit["precio_max"]:
                            continue
                        rid = f"bemsa:{code}"
                        d = (cache.get(rid) or {}).get("datos")
                        if d is None and fichas < max_f and _en_zona(mun, barrio) and rid not in VISTOS_PREVIOS:
                            fichas += 1
                            f = http_get(f"{base}/detail-property.php?codigo={code}")
                            pares = {norm(k).strip(): v for k, v in
                                     re.findall(r"<strong>(?:<i[^>]*></i>)?\s*([^<:]+):\s*</strong>\s*<span>([^<]*)</span>", f)}
                            desc = re.search(r'id="resp-tab1">(.*?)<div class="tab-pane', f, re.S)
                            d = dict(estrato=to_int(pares.get("estrato")), admin=to_int(re.sub(r"\D", "", pares.get("valor administracion") or "")) or None,
                                     asesor=html.unescape(re.sub(r"\s+", " ", (re.search(r'ASESOR</h4>.*?<h4[^>]*>(?:<[^>]+>)*([^<]+)<', f, re.S) or [None, ""])[1])).strip().title(),
                                     whatsapp=cel(pares.get("celular")),
                                     comodidades=", ".join(x.strip() for x in re.findall(r'<i class="fa fa-check"></i>\s*([^<]+)<', f)),
                                     descripcion=re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", desc.group(1)))).strip() if desc else "")
                            cache[rid] = {"leido": hoy, "datos": d}
                        d = d or {}
                        nums = re.findall(r'data-original-title="[^"]*">\s*([\d.,]+)\s*<', c)
                        texto = " ".join([tit, d.get("descripcion") or "", d.get("comodidades") or ""])
                        img = g(r'<img src="([^"]+?)\s*"')
                        n += 1
                        yield registro(
                            contacto="Bemsa" + (f" · {d['asesor']}" if d.get("asesor") else ""),
                            whatsapp=d.get("whatsapp") or cel(cfg.get("whatsapp")), telefono=cfg.get("telefono"),
                            id=rid, fuente="bemsa", url=f"{base}/detail-property.php?codigo={code}",
                            titulo=f"{tit.split('-')[0]} en arriendo, {barrio.title()}", tipo=tipo_norm(tit.split("-")[0]) or tipo,
                            zona=_zona_mde(mun, barrio), barrio=barrio.title(), comuna=mun, canon=canon,
                            admin=d.get("admin"), admin_nota="" if d.get("admin") else "admin no informada",
                            habs=to_int(nums[0]) if nums else None, banos=to_int(nums[1]) if len(nums) > 1 else None,
                            area=_num(nums[2]) if len(nums) > 2 else None, estrato=d.get("estrato"), img=img,
                            descripcion=d.get("descripcion") or "", features=detectar_features(texto),
                            amoblado=es_amoblado(texto))
                    pagina += 1
                log(f"  bemsa {mun}/{tipo}: {n} de {total} avisos")
    finally:
        guardar(ruta, cache)
    if fichas:
        log(f"  bemsa: {fichas} fichas pedidas")


def fuente_duquegiraldo(cfg, crit):
    """Duque Giraldo (HTML propio). Listado con filtro de precio y paginación ?page=N; la tarjeta trae área, alcobas,
    baños y garajes. La ficha (estrato, barrio, descripción) una vez por inmueble en data/cache_duquegiraldo.json.
    Su sitemap está viejo: no se usa."""
    base, ruta = "https://duquegiraldo.com", _cache_ruta("duquegiraldo")
    cache = cargar(ruta, {})
    hoy, fichas, max_f = dt.date.today().isoformat(), 0, cfg.get("max_fichas_por_corrida", 120)
    try:
        for mun, c_id in cfg["ciudades"].items():
            for tipo in crit["tipos"]:
                clase = cfg["clases"].get(tipo)
                if not clase:
                    continue
                pagina, ultima, n = 1, 1, 0
                while pagina <= min(ultima, cfg.get("max_paginas", 200)):
                    h = http_get(f"{base}/propiedades/arriendo?clase={clase}&c={c_id}&price_f=0&price_t={crit['precio_max']}&page={pagina}")
                    ultima = max([ultima] + [int(x) for x in re.findall(r"[?&;]page=(\d+)", h)])
                    for c in h.split('<div class="property-card">')[1:]:
                        g = lambda rx: (re.search(rx, c, re.S) or [None, None])[1]
                        code = g(r'<div class="property-code">(\d+)</div>')
                        if not code:
                            continue
                        m = re.search(r'href="(' + re.escape(base) + r'/propiedad/[a-z0-9-]*-' + code + r')"', h)  # el enlace va antes de la tarjeta
                        url = m.group(1) if m else f"{base}/propiedad/{code}"
                        canon = to_int(re.sub(r"\D", "", g(r'<div class="bottom-card">\s*<label>\$?([\d.,]+)') or ""))
                        if not canon or canon > crit["precio_max"]:
                            continue
                        vals = dict(re.findall(r'feature-icon (\w+)"></span>\s*<span class="feature-value">([^<]*)<', c))
                        slug = url.rsplit("/", 1)[-1]
                        sm = re.match(r"[a-z]+-en-arriendo-(.+)-" + re.escape(norm(mun).replace(" ", "-")) + r"-\d+$", slug)
                        barrio = sm.group(1).replace("-", " ") if sm else ""
                        rid = f"duquegiraldo:{code}"
                        d = (cache.get(rid) or {}).get("datos")
                        if d is None and fichas < max_f and _en_zona(mun, barrio) and rid not in VISTOS_PREVIOS:
                            fichas += 1
                            f = http_get(url)
                            pares = _pares_strong(f)
                            desc = re.search(r'<div class="property-description">(.*?)</div>', f, re.S)
                            wa = re.search(r"api\.whatsapp\.com/send\?phone=(\d+)", f)
                            d = dict(estrato=to_int(_num(pares.get("estrato"))), barrio=pares.get("barrio") or "",
                                     admin=to_int(re.sub(r"\D", "", next((v for k, v in pares.items() if "administracion" in k), "") or "")) or None,
                                     whatsapp=cel(wa.group(1)) if wa else None,
                                     caracteristicas=", ".join(f"{k}: {v}" for k, v in pares.items()),
                                     descripcion=re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", desc.group(1)))).strip() if desc else "")
                            cache[rid] = {"leido": hoy, "datos": d}
                        d = d or {}
                        barrio = d.get("barrio") or barrio
                        garajes = to_int(vals.get("garage"))
                        titulo = html.unescape(g(r'<span class="property-title">([^<]+)</span>') or "")
                        texto = " ".join([titulo, g(r'<p class="property-description">([^<]*)</p>') or "",
                                          d.get("descripcion") or "", d.get("caracteristicas") or ""])
                        n += 1
                        yield registro(
                            contacto="Duque Giraldo", whatsapp=d.get("whatsapp") or cel(cfg.get("whatsapp")),
                            id=rid, fuente="duquegiraldo", url=url, titulo=f"{titulo.split(' - ')[0]} en arriendo, {barrio.title()}",
                            tipo=tipo_norm(titulo.split(" - ")[0]) or tipo, zona=_zona_mde(mun, barrio), barrio=barrio.title(),
                            comuna=mun, canon=canon, admin=d.get("admin"), admin_nota="" if d.get("admin") else "admin no informada",
                            area=_num(vals.get("area")), habs=to_int(vals.get("bed")), banos=to_int(vals.get("bath")),
                            parqueaderos=garajes, estrato=d.get("estrato"), img=g(r'<img src="([^"]+)"'),
                            descripcion=d.get("descripcion") or "",
                            features=detectar_features(texto, ["parqueadero"] if (garajes or 0) > 0 else []),
                            amoblado=es_amoblado(texto))
                    pagina += 1
                log(f"  duquegiraldo {mun}/{tipo}: {n} leídos")
    finally:
        guardar(ruta, cache)
    if fichas:
        log(f"  duquegiraldo: {fichas} fichas pedidas")


def fuente_escala(cfg, crit):
    """Escala Inmobiliaria (API JSON propia sobre Wasi). La API no filtra precio: se filtra acá. El listado ya trae
    estrato, admin y coordenadas; la ficha (asesor y características) solo para lo que pasa precio y zona, con caché."""
    base, ruta = "https://escalainmobiliaria.com.co", _cache_ruta("escala")
    cache = cargar(ruta, {})
    hoy, fichas, max_f = dt.date.today().isoformat(), 0, cfg.get("max_fichas_por_corrida", 120)
    try:
        for mun, ciudad in cfg["ciudades"].items():
            for tipo in crit["tipos"]:
                tid = cfg["tipos"].get(tipo)
                if not tid:
                    continue
                pagina, total, n, vistos = 1, 1, 0, 0
                while vistos < total and pagina <= cfg.get("max_paginas", 200):
                    d = json.loads(http_get(f"{base}/api/v2/propiedades?tipOper=Arriendo&ciudad={ciudad}&tipoInm={tid}"
                                            f"&limite=50&pagina={pagina}", {"Accept": "application/json"}))
                    total, props = d.get("total") or 0, d.get("propiedades") or []
                    if not props:
                        break
                    vistos += len(props)
                    for p in props:
                        canon, admin = to_int(p.get("precio")), to_int(p.get("administracion")) or None
                        if not canon or canon + (admin or 0) > crit["precio_max"]:
                            continue
                        co = p.get("coordenadas") or {}
                        lat, lon = to_float(co.get("lat")) or None, to_float(co.get("lng")) or None
                        barrio = (p.get("barrio") or "").strip()
                        rid = f"escala:{p['id']}"
                        f = (cache.get(rid) or {}).get("datos")
                        if f is None and fichas < max_f and _en_zona(mun, barrio, lat, lon) and rid not in VISTOS_PREVIOS:
                            fichas += 1
                            x = json.loads(http_get(f"{base}/api/v2/propiedad/{p['id']}", {"Accept": "application/json"}))
                            x = x.get("propiedad", x)
                            ag = x.get("agente") or {}
                            f = dict(asesor=(ag.get("nombre") or "").title(), whatsapp=cel(ag.get("telefono")), piso=to_int(x.get("piso")),
                                     caracteristicas=", ".join(x.get("caracteristicas") or []), descripcion=x.get("descripcion") or "")
                            cache[rid] = {"leido": hoy, "datos": f}
                        f = f or {}
                        desc = f.get("descripcion") or html.unescape(re.sub(r"<[^>]+>", " ", p.get("descripcion") or ""))
                        garajes = to_int(p.get("parqueadero"))
                        texto = " ".join([p.get("_titulo") or "", desc, f.get("caracteristicas") or ""])
                        n += 1
                        yield registro(
                            contacto="Escala Inmobiliaria" + (f" · {f['asesor']}" if f.get("asesor") else ""),
                            whatsapp=f.get("whatsapp") or cel(cfg.get("whatsapp")), id=rid, fuente="escala",
                            url=f"{base}/propiedad/{p['id']}", titulo=p.get("_titulo") or "", tipo=tipo_norm(p.get("tipo")),
                            zona=_zona_mde(mun, barrio), barrio=barrio.title(), comuna=p.get("ciudad") or mun, canon=canon,
                            admin=admin, admin_nota="" if admin else "admin no informada", area=to_float(p.get("area")) or None,
                            habs=to_int(p.get("habitaciones")), banos=to_int(p.get("banos")), parqueaderos=garajes,
                            estrato=to_int(p.get("estrato")), lat=lat, lon=lon, img=p.get("imagen"), piso=f.get("piso"),
                            direccion=p.get("direccion") or "", descripcion=desc,
                            features=detectar_features(texto, ["parqueadero"] if (garajes or 0) > 0 else []),
                            amoblado=es_amoblado(texto))
                    pagina += 1
                log(f"  escala {mun}/{tipo}: {n} de {total} hasta el tope de precio")
    finally:
        guardar(ruta, cache)
    if fichas:
        log(f"  escala: {fichas} fichas pedidas")


def fuente_puntopropiedad(cfg, crit):
    """Puntopropiedad (agregador). A PRUEBA: solo listado (sin ficha). En Medellín se queda con lo que cae en la caja de zona."""
    total, fuera, sin_parq = 0, 0, 0
    vistos = set()
    for zona, loc in cfg["consultas"].items():
        pagina, ultima, n = 1, 1, 0
        while pagina <= min(ultima, cfg.get("max_paginas", 200)):
            url = (f"https://www.puntopropiedad.com/arriendo/{cfg['tipos']}/{loc}/f_0-{crit['precio_max']}-precio,"
                   f"{cfg.get('area_min', crit['area_min'])}-m2" + (f"/p_{pagina}" if pagina > 1 else ""))
            h = http_get(url)
            cards = h.split('<li class="serp-snippet')[1:]
            if not cards:
                if "captcha" in h.lower():
                    log(f"  puntopropiedad {zona}: captcha (¿bloqueo?)")
                break
            tp = re.search(r'data-tp="(\d+)"', h)
            ultima = int(tp.group(1)) if tp else 1
            if pagina == 1:
                tit = re.search(r"<h1[^>]*>\s*([\d.]+)", h)
                log(f"  puntopropiedad {zona}: {tit.group(1) if tit else '?'} avisos en {ultima} páginas")
            for c in cards:
                g = lambda rx: (re.search(rx, c, re.S) or [None, None])[1]
                link = g(r'href="(/inmueble/[^"]+)"')
                if not link or link in vistos:
                    continue
                vistos.add(link)
                lat, lon = to_float(g(r'itemprop="latitude" content="([^"]+)"')), to_float(g(r'itemprop="longitude" content="([^"]+)"'))
                lugar = html.unescape(g(r'itemprop="addressLocality" content="([^"]*)"') or "")
                partes = [x.strip() for x in lugar.split(",") if x.strip()]
                barrio = next((x for x in partes if not norm(x).startswith("comuna")), "")
                mun = partes[-1] if partes else ""
                canon = to_int(re.sub(r"\D", "", g(r'<div class="price">\s*([\d.,]+)') or ""))
                if not _en_zona(mun, barrio, lat, lon) or (canon or 0) > crit["precio_max"]:
                    fuera += 1
                    continue
                titulo = html.unescape(re.sub(r"<[^>]+>", "", g(r'<h2 itemprop="name"[^>]*>(.*?)</h2>') or "")).strip()
                desc = html.unescape(g(r'<p itemprop="description"[^>]*>(.*?)</p>') or "").strip()
                feats = detectar_features(titulo + " " + desc)
                # sin ficha no hay dato de parqueadero: si el criterio lo exige y el texto no lo nombra, filtros_finales
                # lo descartaría igual; se corta acá para no calcularle ruta a cientos de avisos cada día
                if cfg.get("cortar_sin_parqueadero", True) and crit.get("requiere_parqueadero") and "parqueadero" not in feats:
                    sin_parq += 1
                    continue
                anunciante = html.unescape(g(r'data-partner="([^"]*)"') or "")
                img = g(r'data-lazy="([^"]+)"')
                n += 1
                yield registro(
                    contacto=anunciante, id=f"puntopropiedad:{link.rsplit('/', 1)[-1]}", fuente="puntopropiedad",
                    url="https://www.puntopropiedad.com" + link, titulo=titulo, tipo=tipo_norm(titulo.split(" en ")[0]),
                    zona="Envigado" if "envigado" in norm(lugar) else _zona_por_texto(lugar, ZONA_POR_BARRIO_MDE),
                    barrio=barrio.title(), comuna=mun, canon=canon,
                    admin=None, admin_nota="admin no informada", area=_num(g(r'class="areaBuilt">([^<]*)<')),
                    habs=to_int(g(r'class="rooms">(\d+)')), banos=to_int(g(r'class="bathrooms">(\d+)')),
                    lat=lat, lon=lon, img=img, descripcion=desc, features=feats,
                    amoblado=es_amoblado(titulo + " " + desc))
            pagina += 1
        total += n
    log(f"  puntopropiedad: {total} registros devueltos ({fuera} fuera de zona o caros, {sin_parq} sin parqueadero en el texto)")


VISTOS_PREVIOS = set()

AB_BASE = "https://www.airbnb.com.co"
RE_AB_EMPRESA = re.compile(r"concierge|rental|stays?\b|suites?\b|living|apartments|apartamentos|homes\b|hosting|property|"
                           r"properties|management|group|\bsas\b|s\.a\.s|inmobiliaria|hotel|hospedaje|alojamientos|\bteam\b|equipo")


def _ab_fechas(cfg):
    """Entrada fija (config o el 1.º del mes siguiente) para que el precio mensual no cambie de un día a otro."""
    if cfg.get("entrada"):
        ini = dt.date.fromisoformat(cfg["entrada"])
    else:
        hoy = dt.date.today()
        ini = dt.date(hoy.year + hoy.month // 12, hoy.month % 12 + 1, 1)
    return ini.isoformat(), (ini + dt.timedelta(days=cfg.get("noches", 30))).isoformat()


def _ab_estado(h):
    """JSON que Airbnb deja en la página (data-deferred-state-0)."""
    m = re.search(r'<script id="data-deferred-state-0"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        raise ValueError("sin data-deferred-state (¿bloqueo o cambio de página?)")
    return json.loads(m.group(1))


def _ab_buscar(o, clave):
    if isinstance(o, dict):
        if clave in o:
            yield o[clave]
        for v in o.values():
            yield from _ab_buscar(v, clave)
    elif isinstance(o, list):
        for v in o:
            yield from _ab_buscar(v, clave)


def _ab_pesos(s):
    """'$3,851,775 COP' o '$6,110,000.00 COP' → pesos enteros."""
    d = re.sub(r"\D", "", re.sub(r"\.\d{2}(?!\d)", "", s or ""))
    return to_int(d) if d else None


def fuente_airbnb(cfg, crit):
    """Airbnb para un mes de prueba: búsqueda por mapa (la caja de zona partida en cuadros) con estadía de `noches`,
    precio mensual con descuento y tope `precio_max`. Lo que no trae el listado (parqueadero, anfitrión, m²) lo
    completa fichas_airbnb() después de los filtros. Coordenadas aproximadas (Airbnb las corre unos cientos de metros)."""
    z = _zona_cfg()
    entrada, salida = _ab_fechas(cfg)
    paso = cfg.get("cuadro_grados", 0.03)
    vistos, n_pags = set(), 0
    lat = z["lat_min"]
    while lat < z["lat_max"]:
        lon = z["lon_min"]
        while lon < z["lon_max"]:
            caja = dict(sw_lat=round(lat, 4), sw_lng=round(lon, 4), ne_lat=round(min(lat + paso, z["lat_max"]), 4),
                        ne_lng=round(min(lon + paso, z["lon_max"]), 4))
            cursores, i = [None], 0
            while i < len(cursores) and i < cfg.get("max_paginas", 15):
                q = dict(caja, checkin=entrada, checkout=salida, adults=1, currency="COP", search_by_map="true",
                         search_type="user_map_move", zoom_level=15, price_filter_num_nights=cfg.get("noches", 30),
                         price_max=cfg.get("precio_max", crit["precio_max"]), min_bedrooms=cfg.get("min_habitaciones", 1))
                q["room_types[]"] = "Entire home/apt"
                if cursores[i]:
                    q["cursor"] = cursores[i]
                d = _ab_estado(http_get(f"{AB_BASE}/s/Medell%C3%ADn--Antioquia/homes?" + urllib.parse.urlencode(q)))
                n_pags += 1
                if i == 0:
                    cursores += (next(_ab_buscar(d, "paginationInfo"), None) or {}).get("pageCursors", [])[1:]
                i += 1
                for it in next(_ab_buscar(d, "searchResults"), []) or []:
                    r = _ab_item(it, entrada, salida)
                    if r and r["id"] not in vistos:
                        vistos.add(r["id"])
                        yield r
            lon += paso
        lat += paso
    log(f"  airbnb: {len(vistos)} leídos en {n_pags} páginas (entrada {entrada}, {cfg.get('noches', 30)} noches)")


def _ab_item(it, entrada, salida):
    ls = it.get("demandStayListing") or {}
    try:
        lid = base64.b64decode(ls.get("id") or "").decode().split(":")[-1]
    except ValueError:
        return None
    if not lid.isdigit():
        return None
    pl = (it.get("structuredDisplayPrice") or {}).get("primaryLine") or {}
    precio = _ab_pesos(pl.get("discountedPrice") or pl.get("price"))
    antes = _ab_pesos(pl.get("originalPrice"))
    if pl.get("qualifier") not in (None, "mensual", "por mes", "month"):
        return None  # precio por noche o total sin mensualizar: no es comparable
    nombre = (ls.get("description") or {}).get("name", {}).get("localizedStringWithTranslationPreference") or it.get("subtitle") or ""
    habs = banos = None
    for m in (it.get("structuredContent") or {}).get("primaryLine") or []:
        b = norm(m.get("body"))
        if m.get("type") == "BEDINFO" and "habitacion" in b:
            habs = to_int(re.match(r"\d+", b).group()) if re.match(r"\d+", b) else habs
        elif m.get("type") == "BATHROOMINFO" and re.match(r"[\d,.]+", b):
            banos = to_int(re.match(r"[\d,.]+", b).group())
    lugar = re.sub(r"^.* en ", "", it.get("eyebrowLocation") or it.get("title") or "")
    estudio = re.search(r"\b(studio|estudio|aparta ?estudio|monoambiente|loft)\b", norm(f"{it.get('title')} {nombre}"))
    if estudio and (habs or 0) <= 1:
        habs = 0
    coord = (ls.get("location") or {}).get("coordinate") or {}
    desc_pct = round(100 * (1 - precio / antes)) if precio and antes and antes > precio else 0
    rating = it.get("avgRatingLocalized") or ""
    fotos = it.get("contextualPictures") or [{}]
    return registro(
        id=f"airbnb:{lid}", fuente="airbnb", url=f"{AB_BASE}/rooms/{lid}?check_in={entrada}&check_out={salida}&adults=1",
        titulo=f"{it.get('title') or ''} · {nombre}".strip(" ·"), tipo="apartaestudio" if habs == 0 else "apartamento",
        zona=_zona_mde(lugar, lugar), barrio=lugar, canon=precio, admin=0, area=None, habs=habs, banos=banos,
        lat=to_float(coord.get("latitude")), lon=to_float(coord.get("longitude")), img=fotos[0].get("picture"),
        admin_nota=("mes de Airbnb, todo incluido" + (f" · {desc_pct} % de descuento mensual (sin él {pesos(antes)})" if desc_pct else "")
                    + (f" · ★ {rating}" if rating else "")),
        features=["Airbnb · mes de prueba"] + (["descuento mensual"] if desc_pct >= 10 else []),
        amoblado=True, contacto="Anfitrión de Airbnb (mensajes en la plataforma)", descripcion=nombre,
        ab_descuento=desc_pct, ab_rating=rating)


def fichas_airbnb(avisos, cfg):
    """Completa los de Airbnb que pasaron los filtros con la ficha: parqueadero y demás comodidades, m² de la
    descripción, anfitrión (particular o empresa) y si habla de largo plazo. Caché en data/cache_airbnb.json (30 días).
    Zona 'Otra' (Airbnb dice solo 'Medellín'): la del aviso con coordenadas más cercano. Devuelve (pasan, descartes)."""
    fcfg = cfg["fuentes"].get("airbnb", {})
    ruta = _cache_ruta("airbnb")
    cache, leidas = cargar(ruta, {}), 0
    ref = [(r["lat"], r["lon"], r["zona"]) for r in avisos if r["fuente"] != "airbnb" and r["lat"] and r["zona"] != "Otra"]
    pasan, descartes = [], {}
    for r in avisos:
        if r["fuente"] != "airbnb":
            pasan.append(r)
            continue
        if r["zona"] == "Otra" and ref and r["lat"]:
            r["zona"] = min(ref, key=lambda x: distancia_km(r["lat"], r["lon"], x[0], x[1]))[2]
        f = cache.get(r["id"])
        if not _cache_fresco(f, 30) and leidas < fcfg.get("max_fichas", 80):
            leidas += 1
            try:
                f = dict(_ab_ficha(http_get(r["url"])), leido=dt.date.today().isoformat())
                cache[r["id"]] = f
            except Exception as e:
                log(f"  ficha {r['id']}: {type(e).__name__}: {str(e)[:60]}")
        if f:
            r["area"] = r["area"] or f.get("area")
            r["features"] += [x for x in f["features"] if x not in r["features"]]
            r["parqueaderos"] = 1 if "parqueadero" in f["features"] else None
            r["contacto"] = f.get("anfitrion") or r["contacto"]
            r["resumen"] = f.get("resumen") or r.get("resumen")
        if r["area"] and r["area"] < cfg["criterios"].get("area_min_duro", 0):
            descartes["área (ficha de Airbnb)"] = descartes.get("área (ficha de Airbnb)", 0) + 1
            continue
        pasan.append(r)
    if leidas:
        guardar(ruta, cache)
        log(f"  fichas de Airbnb leídas: {leidas}")
    return pasan, descartes


def _ab_ficha(h):
    d = _ab_estado(h)
    n = next(_ab_buscar(d, "pdpPresentation"))
    disp = [norm(a["title"]) for g in (n.get("amenities") or {}).get("seeAllAmenitiesGroups") or []
            for a in g.get("amenities") or [] if a.get("available")]
    desc = (n.get("descriptions") or {}).get("longDescriptionHtml") or {}
    desc = html.unescape(re.sub(r"<[^>]+>", " ", desc.get("localizedStringWithTranslationPreference") or ""))
    texto = norm(desc)
    reglas = [x.get("type", "") + " " + (x.get("icon") or "") for g in (n.get("rules") or {}).get("groupItems") or []
              for x in g.get("items") or []]
    feats = [f for f in detectar_features(desc) if f not in ("parqueadero", "sin parqueadero", "mascotas", "no admite mascotas")]
    # solo cuenta el parqueadero dentro del edificio; "estacionamiento gratuito en la calle" no
    if any("estacionamiento" in a and re.search(r"instalaciones|propiedad|garaje|cochera", a) for a in disp):
        feats.append("parqueadero")
    for f, claves in (("lavadora", ["lavadora"]), ("nevera", ["refrigerador", "nevera"]), ("ascensor", ["ascensor"]),
                      ("piscina", ["piscina"]), ("gimnasio", ["gimnasio"]), ("aire acondicionado", ["aire acondicionado"])):
        if f not in feats and any(any(c in a for c in claves) for a in disp):
            feats.append(f)
    if any("SYSTEM_PETS" in x for x in reglas) or any("se admiten mascotas" in a for a in disp):
        feats.append("mascotas")
    if re.search(r"largo plazo|long[- ]term|largas? estadias?|varios meses|contrato|monthly|mensual(es)?\b", texto):
        feats.append("habla de largo plazo")
    m2 = [to_float(x) for x in re.findall(r"(\d{2,3}(?:[.,]\d+)?)\s*(?:m2|m²|mts2?\b|metros cuadrados|sq ?m\b|square met)", desc, re.I)]
    m2 = [x for x in m2 if x and 20 <= x <= 400]
    hi = n.get("hostInfo") or {}
    pa = hi.get("passportData") or {}
    cohosts = [c.get("displayFirstName") or "" for c in next(_ab_buscar(d, "cohosts"), None) or []]
    nombres = [pa.get("name") or ""] + cohosts
    empresa = bool(RE_AB_EMPRESA.search(norm(" ".join(nombres)))) or (pa.get("ratingCount") or 0) >= 300 or bool(hi.get("isAirbnbManaged"))
    feats.append("anfitrión empresa" if empresa else "anfitrión particular")
    anios = (pa.get("timeAsHost") or {}).get("years")
    anfitrion = (f"Anfitrión: {pa.get('name') or '?'}" + (f" (+ {', '.join(c for c in cohosts if c)})" if any(cohosts) else "")
                 + f" · {'empresa' if empresa else 'particular'}" + (f" · {anios} años" if anios else "")
                 + (f" · {pa['ratingCount']} reseñas" if pa.get("ratingCount") else "") + (" · superanfitrión" if pa.get("isSuperhost") else ""))
    return {"features": feats, "area": max(m2) if m2 else None, "anfitrion": anfitrion,
            "resumen": re.sub(r"\s+", " ", desc).strip()[:400]}


def fuente_garantia(cfg, crit):
    """Garantía Inmobiliaria. Desde nov-2026 su web ya no es SIMI: /propiedades/ trae todas las tarjetas en una página
    (alquiler y venta juntas). Se toman las de 'Alquiler' y se filtra tipo, precio y zona acá."""
    h = http_get("https://www.garantiainmobiliaria.com.co/propiedades/?transaccion=arriendo")
    vistos, n = set(), 0
    for p in re.split(r'(?=<a[^>]+href="/propiedad/)', h)[1:]:
        u = re.match(r'<a[^>]+href="(/propiedad/[^"]+)"', p).group(1)
        t = [x.strip() for x in html.unescape(re.sub(r"<[^>]+>", "\n", p)).split("\n") if x.strip()]
        if u in vistos or len(t) < 8 or t[0] != "Alquiler" or "Código" not in t:
            continue
        vistos.add(u)
        i = t.index("Código")
        code = t[i + 1]
        tipo = tipo_norm(t[1])
        canon = to_int(re.sub(r"\D", "", t[2]))
        if tipo not in crit["tipos"] or not canon or canon > crit["precio_max"]:
            continue
        lugar = next((x for x in t if " · " in x), "")
        barrio, _, mun = lugar.partition(" · ")
        if not _en_zona(mun, f"{barrio} {mun}"):
            continue
        nums = t[i + 2:i + 6]
        area = to_float(re.sub(r"[^\d.,]", "", nums[0]).replace(",", ".")) if nums else None
        habs, banos, parq = (to_int(x) for x in (nums[1:4] + [None] * 3)[:3])
        n += 1
        yield registro(
            contacto="Garantía Inmobiliaria", whatsapp=cel(cfg.get("whatsapp")),
            id=f"garantia:{code}", fuente="garantia", url="https://www.garantiainmobiliaria.com.co" + u,
            titulo=f"{t[1]} en arriendo, {barrio}", tipo=tipo, zona=_zona_mde(mun, f"{barrio} {mun}"), barrio=barrio,
            comuna=mun, canon=canon, admin=None, admin_nota="admin no informada", area=area or None, habs=habs,
            banos=banos, parqueaderos=parq, features=["parqueadero"] if (parq or 0) > 0 else [])
    log(f"  garantia: {n} en zona y rango de {len(vistos)} en alquiler")


FUENTES = {
    "fincaraiz": fuente_fincaraiz,
    "metrocuadrado": fuente_metrocuadrado,
    "ciencuadras": fuente_ciencuadras,
    "albertoalvarez": fuente_albertoalvarez,
    "espaciourbano": fuente_espaciourbano,
    "santafe": fuente_santafe,
    "prointegral": fuente_prointegral,
    "houm": fuente_houm,
    "arrendamientosenvigado": fuente_arrendamientosenvigado,
    "wasi": fuente_wasi,
    "simi": fuente_simi,
    "garantia": fuente_garantia,
    "spa_domus": fuente_spa_domus,
    "bemsa": fuente_bemsa,
    "duquegiraldo": fuente_duquegiraldo,
    "escala": fuente_escala,
    "puntopropiedad": fuente_puntopropiedad,
    "airbnb": fuente_airbnb,
}

# ---------------------------------------------------------------- filtro, puntaje, dedupe


def evaluar(r, cfg):
    """Devuelve None si pasa, o el motivo de descarte."""
    c, z = cfg["criterios"], cfg["zona"]
    if not r["canon"]:
        return "sin precio"
    if r["tipo"] not in c["tipos"]:
        return f"tipo {r['tipo']}"
    precio = r["total"] if c["precio_max_incluye_admin"] else r["canon"]
    if precio > c["precio_max"]:
        return "precio"
    if r["canon"] < 300000:
        return "precio raro"
    if c.get("area_min_duro") and r["area"] is not None and r["area"] < c["area_min_duro"]:
        return "área"
    if c["excluir_amoblados"] and r["amoblado"]:
        return "amoblado"
    # inmobiliarias cuyo inventario real está en su propia web (fuente aparte): en el portal quedan avisos viejos
    if any(n in norm(r["contacto"]) for n in c.get("anunciantes_solo_web_propia", {}).get(r["fuente"], [])):
        return "anunciante con web propia"
    # deseables: por defecto solo puntúan; con descartar_si_dice_no se descarta lo que lo niega explícitamente
    if c.get("descartar_si_dice_no"):
        for f in c.get("deseables", []):
            if NEG_LABEL.get(f) in r["features"] and f not in r["features"]:
                return NEG_LABEL[f]
    if r["lat"] and r["lon"]:
        if not (z["lat_min"] <= r["lat"] <= z["lat_max"] and z["lon_min"] <= r["lon"] <= z["lon_max"]):
            return "fuera de zona"
    elif r["zona"] not in z.get("zonas_ok", []):
        b = norm(r["barrio"] + " " + r["comuna"])
        if not any(k in b for k in z.get("barrios_ok", [])):
            return "fuera de zona"
    return None


def enriquecer(avisos, previos, cfg):
    """WhatsApp que no viene en el listado y zonas vigiladas. Lo ya sabido de corridas anteriores no se vuelve a pedir."""
    directorio = {norm(k): cel(v) for k, v in cfg.get("contacto", {}).get("directorio", {}).items()}
    vigilar = [norm(k) for k in cfg["preferencias"].get("vigilar", [])]
    fichas, max_fichas = 0, cfg.get("contacto", {}).get("max_fichas_por_corrida", 300)
    fallas_m2 = 0  # seguidas: si el portal bloquea, se dejan las fichas que faltan para otra corrida
    for r in avisos:
        prev = previos.get(r["id"]) or {}
        if not r["whatsapp"] and prev.get("whatsapp"):
            r["whatsapp"], r["wa_origen"] = prev["whatsapp"], prev.get("wa_origen", "aviso")
        if not r["whatsapp"] and r["fuente"] == "espaciourbano" and not prev.get("ficha_leida") and fichas < max_fichas:
            fichas += 1
            r["ficha_leida"] = True
            try:
                f = http_get(r["url"], encoding="latin-1")
                m = re.search(r"api\.whatsapp\.com/send\?phone=(\d+)", f) or re.search(r"(?<!\d)(3\d{9})(?!\d)", f)
                r["whatsapp"] = cel(m.group(1)) if m else None
                e = re.search(r"[Ee]strato[^0-9<]{0,10}(?:<[^>]+>\s*)*([1-6])\b", f)
                r["estrato"] = r["estrato"] or (int(e.group(1)) if e else None)
            except Exception as e:
                log(f"  ficha {r['id']}: {type(e).__name__}")
        elif prev.get("ficha_leida"):
            r["ficha_leida"] = True
            r["estrato"] = r["estrato"] or prev.get("estrato")
        # metrocuadrado: la admin casi nunca viene en el listado pero sí en la ficha
        if r["fuente"] == "metrocuadrado" and r["admin"] is None:
            if prev.get("admin_leida"):
                r["admin"], r["admin_leida"] = prev.get("admin"), True
            elif fichas < max_fichas and fallas_m2 < 3:
                fichas += 1
                try:
                    m = re.search(r"[Aa]dministraci[oó]n[^$0-9]{0,40}\$?\s*([\d.,]{5,})", http_get(r["url"]))
                    r["admin"] = to_int(re.sub(r"\D", "", m.group(1))) if m else None
                    if r["admin"] and (r["admin"] <= 12000 or r["admin"] > (r["canon"] or 0)):
                        r["admin"] = None
                    r["admin_leida"], fallas_m2 = True, 0
                except Exception as e:
                    fallas_m2 += 1
                    log(f"  ficha {r['id']}: {type(e).__name__}")
            if r["admin"]:
                r["total"], r["admin_nota"] = r["canon"] + r["admin"], ""
        if not r["whatsapp"] and r["contacto"]:
            k = next((k for k in directorio if k and k in norm(r["contacto"])), None)
            if k and directorio[k]:
                r["whatsapp"], r["wa_origen"] = directorio[k], "inmobiliaria"
        if r["whatsapp"] and not r.get("wa_origen"):
            r["wa_origen"] = "aviso"
        r["resumen"] = re.sub(r"\s+", " ", r.get("descripcion") or "").strip()[:400] or prev.get("resumen", "")
        texto = norm(" ".join([r["titulo"], r["barrio"], r["comuna"], r["direccion"], r["resumen"], r.get("descripcion") or ""]))
        if r["amoblado"] and r["fuente"] != "airbnb" and "amoblado (negociable)" not in r["features"]:
            r["features"].append("amoblado (negociable)")
        r["vigilada"] = next((k for k in vigilar if k in texto), None)
        if r["vigilada"] and "zona vigilada" not in r["features"]:
            r["features"].append("zona vigilada")
    if fichas:
        log(f"  fichas leídas para WhatsApp: {fichas}")


def distancia_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def asignar_distancias(avisos, cfg):
    """Distancia a la referencia. Sin coordenadas: centro de los avisos del mismo barrio (o zona) que sí las traen."""
    ref = cfg["preferencias"]["referencia"]
    por_barrio, por_zona = {}, {}
    for r in avisos:
        if r["lat"] and r["lon"] and norm(r["barrio"]) not in ("", "na", "n a"):
            por_barrio.setdefault((r["zona"], norm(r["barrio"])), []).append((r["lat"], r["lon"]))  # 03/11: por zona y barrio
            por_zona.setdefault(r["zona"], []).append((r["lat"], r["lon"]))
    med = lambda xs: (sorted(x[0] for x in xs)[len(xs) // 2], sorted(x[1] for x in xs)[len(xs) // 2])
    for r in avisos:
        if r["lat"] and r["lon"]:
            punto, aprox = (r["lat"], r["lon"]), False
        elif len(por_barrio.get((r["zona"], norm(r["barrio"])), [])) >= 3:
            punto, aprox = med(por_barrio[(r["zona"], norm(r["barrio"]))]), True
        else:
            r["dist_km"] = None
            continue
        r["dist_km"] = round(distancia_km(punto[0], punto[1], ref["lat"], ref["lon"]), 2)
        r["dist_aprox"] = aprox
        r["punto"] = [round(punto[0], 5), round(punto[1], 5)]


BARRIOS_GENERICOS = {"", "el poblado", "poblado", "envigado", "medellin", "guayabal", "san diego", "otros", "centro",
                     "sur", "itagui", "belen", "na"}


def _municipio(r):
    t = norm(" ".join([r["comuna"], r["url"], r["zona"]]))
    return "Envigado" if "envigado" in t else "Itagüí" if "itagui" in t else "Medellín"


def verificar_ubicacion(avisos, cfg):
    """Marca 'ubicación dudosa' cuando el pin queda lejos del barrio que dice el aviso.

    Referencias del barrio: mediana de los demás avisos con ese barrio (≥ 3) y su geocodificación en OSM
    (data/barrios_geo.json, la misma de validar_ubicacion.py). Si OSM lo ubica a más de 4 km se descarta como
    referencia (suele ser otro lugar con el mismo nombre). El punto del barrio queda en punto_alt para la ruta.
    """
    km, cache_p = cfg["preferencias"].get("ubicacion_dudosa_km", 1.5), os.path.join(DATA, "barrios_geo.json")
    cache, nuevos = cargar(cache_p, {}), 0
    por_barrio = {}
    for r in avisos:
        if r["lat"] and r["lon"]:
            por_barrio.setdefault(norm(r["barrio"]), []).append((r["lat"], r["lon"]))
    med = {b: (sorted(x[0] for x in p)[len(p) // 2], sorted(x[1] for x in p)[len(p) // 2])
           for b, p in por_barrio.items() if len(p) >= 3}
    for r in avisos:
        b = norm(r["barrio"])
        if not (r["lat"] and r["lon"]) or b in BARRIOS_GENERICOS:
            continue
        k = f"{b}|{_municipio(r)}"
        if k not in cache and nuevos < 40:  # Nominatim: 1 req/s; lo que falte se completa en la próxima corrida
            nuevos += 1
            try:
                q = urllib.parse.urlencode({"q": f"{r['barrio']}, {_municipio(r)}, Antioquia, Colombia", "format": "json",
                                            "limit": 1, "viewbox": "-75.65,6.30,-75.50,6.12", "bounded": 1})
                d = json.loads(http_get("https://nominatim.openstreetmap.org/search?" + q,
                                        {"User-Agent": "arriendos-mde-personal/1.0 (uso personal)"}, intentos=2))
                cache[k] = [float(d[0]["lat"]), float(d[0]["lon"]), d[0].get("display_name", "")[:80]] if d else None
                time.sleep(1.1)
            except Exception:
                pass
        refs = []
        if b in med:
            refs.append((distancia_km(r["lat"], r["lon"], *med[b]), med[b]))
        g = cache.get(k)
        if g:
            dg = distancia_km(r["lat"], r["lon"], g[0], g[1])
            if dg <= 4:
                refs.append((dg, (g[0], g[1])))
        if refs and all(d > km for d, _ in refs):
            d, p = min(refs)
            r["ubic_dudosa"] = {"dice": r["barrio"], "km": round(d, 1)}
            r["punto_alt"] = [round(p[0], 5), round(p[1], 5)]
            if "ubicación dudosa" not in r["features"]:
                r["features"].append("ubicación dudosa")
    if nuevos:
        guardar(cache_p, cache)
        log(f"  barrios geocodificados: {nuevos}")


def tiempos_ruta(avisos, previos, cfg):
    """Minutos reales a la referencia por calles (OSRM de openstreetmap.de). Se calcula una vez por punto y se guarda."""
    ref, rt = cfg["preferencias"]["referencia"], cfg["preferencias"].get("rutas", {})
    if not rt.get("activo", True):
        return
    pend, pend_alt = [], []
    for r in avisos:
        prev = previos.get(r["id"]) or {}
        if not r.get("punto"):
            continue
        if prev.get("punto") == r["punto"] and prev.get("min_carro") is not None:
            r["min_carro"], r["min_pie"] = prev.get("min_carro_pin", prev["min_carro"]), prev.get("min_pie")
        else:
            pend.append(r)
        if r.get("punto_alt"):
            if prev.get("punto_alt") == r["punto_alt"] and prev.get("min_carro_alt") is not None:
                r["min_carro_alt"] = prev["min_carro_alt"]
            else:
                pend_alt.append(r)
    for modo, campo, lista, pk in (("car", "min_carro", pend, "punto"), ("foot", "min_pie", pend, "punto"),
                                   ("car", "min_carro_alt", pend_alt, "punto_alt")):
        for i in range(0, len(lista), 80):
            lote = lista[i:i + 80]
            coords = ";".join([f"{ref['lon']},{ref['lat']}"] + [f"{r[pk][1]},{r[pk][0]}" for r in lote])
            try:
                d = json.loads(http_get(f"https://routing.openstreetmap.de/routed-{modo}/table/v1/driving/{coords}"
                                        "?sources=0&annotations=duration", {"Accept": "application/json"}))
                durs = d["durations"][0][1:]
            except Exception as e:
                log(f"  rutas {modo}: {type(e).__name__}: {str(e)[:80]}")
                break
            factor = rt.get("factor_trafico", 1.0) if modo == "car" else 1.0
            for r, s in zip(lote, durs):
                r[campo] = round(s / 60 * factor) if s is not None else None
    # ubicación dudosa: se queda con el peor de los dos puntos (pin y barrio que dice el aviso)
    for r in avisos:
        r["min_carro_pin"] = r.get("min_carro")
        if r.get("min_carro_alt") is not None and r.get("min_carro") is not None:
            r["min_carro"] = max(r["min_carro"], r["min_carro_alt"])
    if pend or pend_alt:
        log(f"  rutas calculadas: {len(pend)} puntos nuevos, {len(pend_alt)} de ubicaciones dudosas")


def aviso_vivo(r):
    """None si el aviso sigue publicado con su precio; si no, el motivo."""
    try:
        h, final = http_get(r["url"], intentos=1, encoding="latin-1" if r["fuente"] == "espaciourbano" else None, con_url=True)
    except urllib.error.HTTPError as e:
        return f"el portal responde {e.code}" if e.code in (404, 410) else f"no abre (HTTP {e.code})"
    except Exception as e:
        return f"no abre ({type(e).__name__}: {str(e)[:60]})"
    # retirado → redirige al listado u otra página: la URL final (o la canónica) ya no lleva el id del aviso
    codigo = r["id"].split(":", 1)[-1]
    if r["fuente"] in ("fincaraiz", "metrocuadrado", "ciencuadras") and codigo:
        canon_url = (re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', h) or [None, ""])[1]
        if codigo not in final and codigo not in canon_url:
            return "redirige a otra página (aviso retirado)"
    plano = re.sub(r"\D", "", h)
    canon = str(r["canon"] or "")
    # albertoalvarez y santafe (Next.js) traen "no está disponible"/"página no encontrada" en la plantilla aunque el aviso
    # esté activo: ahí solo cuenta el precio
    if r["fuente"] not in ("albertoalvarez", "santafe") and re.search(r"inmueble no encontrado|ya fue arrendado|p[aá]gina no encontrada|ya no est[aá] disponible", h, re.I):
        return "el portal dice que ya no está disponible"
    # uribienes y lasvegas (Domus) pintan la ficha con JS: el precio no viene en el HTML, solo se prueba que abra
    if r["fuente"] in ("uribienes", "lasvegas"):
        return None
    # airbnb: el precio depende de las fechas y lo pinta JS; solo se prueba que el anuncio abra
    if r["fuente"] == "airbnb":
        return None if "data-deferred-state" in h and "/rooms/" in h else "Airbnb no mostró el anuncio"
    if canon and canon not in plano and str(r["total"] or "") not in plano:
        return f"no encontré el precio {r['canon']:,} en la página"
    return None


def rescatar_favoritos(unicos, previos, marcas):
    """Favoritos que hoy no salieron en el listado (p. ej. por el límite de páginas del portal) pero siguen publicados:
    se revisan en vivo y vuelven al reporte con lo guardado de la última vez. Devuelve los ids rescatados."""
    hay = {r["id"] for r in unicos} | {t["url"] for r in unicos for t in r.get("tambien_en", [])}
    rescatados = []
    for fid in marcas.get("favoritos", []):
        prev = previos.get(fid)
        if fid in hay or not prev or fid in marcas.get("descartados", []) or prev.get("url") in hay:
            continue
        motivo = aviso_vivo(prev)
        if motivo:
            log(f"  favorito {fid} no salió hoy y no se pudo confirmar: {motivo}")
            continue
        r = registro(**{k: v for k, v in prev.items() if k != "rescatado"})
        r["rescatado"] = dt.datetime.now().strftime("%Y-%m-%d")
        unicos.append(r)
        rescatados.append(fid)
    if rescatados:
        log(f"  favoritos rescatados (siguen publicados, no salieron en el listado): {', '.join(rescatados)}")
    return rescatados


def perfil_y_pico(avisos, cfg):
    """Perfil del barrio (barrios_perfil.json + estrato típico de los avisos) y minutos en hora pico. Solo informa, no descarta."""
    pb = cargar(os.path.join(BASE, "barrios_perfil.json"), {"zonas": {}, "sectores": []})
    rt = cfg["preferencias"].get("rutas", {})
    hp = rt.get("hora_pico", {})
    estratos = {}
    for r in avisos:
        if r.get("estrato"):
            estratos.setdefault((r["zona"], norm(r["barrio"])), []).append(r["estrato"])
    sectores = {(s["zona"], b): s for s in pb.get("sectores", []) for b in s["barrios"]}
    for r in avisos:
        clave = (r["zona"], norm(r["barrio"]))
        p = dict(pb.get("zonas", {}).get(r["zona"], {}))
        p.update({k: v for k, v in sectores.get(clave, {}).items() if k not in ("zona", "barrios")})
        es = sorted(estratos.get(clave, []))
        if len(es) >= 3:
            p["estrato_tipico"], p["n_estrato"] = es[len(es) // 2], len(es)
        r["perfil"] = p or None
        r["min_pico_am"] = r["min_pico_pm"] = None
        if hp and hp.get("activo", True) and r.get("min_carro") is not None:
            libre = r["min_carro"] / rt.get("factor_trafico", 1.0)
            r["min_pico_am"] = round(libre * hp["factor_am"] + p.get("extra_am", 0))
            r["min_pico_pm"] = round(libre * hp["factor_pm"] + p.get("extra_pm", 0))


def sanear_datos(r, c):
    """Datos imposibles en apartamentos y apartaestudios (las casas y Airbnb no se tocan). Devuelve el motivo de
    descarte o None. Un área o un número de habitaciones absurdos se borran (quedan en *_dudosa) para que no sumen
    puntaje; un precio por m² imposible (habitaciones de coliving, precios de relleno como $1.111.111) descarta.
    Umbrales en config.json → criterios: area_max_apto, habs_max_apto, precio_m2_min."""
    if r["fuente"] == "airbnb" or r["tipo"] == "casa":
        return None
    if r.get("area") and r["area"] > c.get("area_max_apto", 400):
        r["area_dudosa"], r["area"] = r["area"], None  # 752 m² por 3,7M: casi siempre un 75,2 mal digitado
    if r.get("habs") and r["habs"] > c.get("habs_max_apto", 8):
        r["habs_dudosa"], r["habs"] = r["habs"], None  # 20, 36, 100 habitaciones: el anunciante puso los m²
    if r.get("area") and r.get("total") and r["total"] / r["area"] < c.get("precio_m2_min", 12000):
        return "precio o área imposible"
    return None


def admin_estimada(avisos, cfg):
    """Sin administración informada el total es solo el canon, y el tope "con admin" queda corto. Se estima la admin
    como un % del canon (config.json → preferencias.admin_estimada_pct; 0,11 = mediana de los avisos que sí la
    traen) y el puntaje usa ese total. No descarta: el tope duro sigue con el precio publicado."""
    pct = cfg["preferencias"].get("admin_estimada_pct", 0)
    for r in avisos:
        r["admin_est"] = r["total_est"] = None
        if pct and r["admin"] is None and r.get("admin_nota") == "admin no informada" and r.get("canon"):
            r["admin_est"] = int(round(r["canon"] * pct, -4))
            r["total_est"] = r["canon"] + r["admin_est"]


ZONAS_MUNICIPIO = ("Envigado", "Itagüí", "Sabaneta", "Bello")


def zona_por_barrio(avisos):
    """La zona del portal sale de la búsqueda (fincaraiz pone un Calasanz en El Poblado). Si el barrio dice otra zona
    de Medellín, o el aviso quedó en 'Otra' con un municipio conocido como barrio, manda el barrio. Los municipios
    (Envigado, Itagüí, Sabaneta, Bello) y Airbnb se dejan como vienen. La zona del portal queda en zona_portal.
    Devuelve cuántos cambiaron."""
    n = 0
    for r in avisos:
        if r["fuente"] == "airbnb" or r.get("zona") in ZONAS_MUNICIPIO:
            continue
        b = r.get("barrio") or ""
        zb = _zona_mde(b, b)
        if zb != "Otra" and zb != r.get("zona"):
            r["zona_portal"], r["zona"] = r.get("zona"), zb
            n += 1
    return n


def filtros_finales(avisos, cfg):
    """No negociables que dependen de datos completados después (ruta, texto, parqueadero). Devuelve (pasan, descartes)."""
    c, descartes, pasan = cfg["criterios"], {}, []
    for r in avisos:
        motivo = sanear_datos(r, c)
        if motivo:
            descartes[motivo] = descartes.get(motivo, 0) + 1
            continue
        texto = norm(" ".join([r["titulo"], r["barrio"], r["comuna"], r.get("direccion") or "", r["url"]]))
        texto_largo = texto + " " + norm(r.get("resumen") or r.get("descripcion") or "")
        f = set(r["features"])
        motivo = None
        muni_desc = [m for m in c.get("excluir_municipios", [])
                     if re.search(rf"\b(en|municipio de|sector de|ubicad[oa] en|queda en)\s+(el\s+)?{re.escape(m)}\b", texto_largo)
                     and not re.search(rf"\b(cerca|a \d+ ?min\w*|limite|frontera|via)\s+(de|a|con)?\s*(la\s+)?{re.escape(m)}\b", texto_largo)]
        if any(m in texto for m in c.get("excluir_municipios", [])) or muni_desc:
            motivo = "municipio excluido"
        elif c.get("solo_doble_ambiente") and (r["tipo"] == "apartaestudio" or r["habs"] == 0
                                               or re.search(r"\bloft\b|apartaestudio|aparta estudio|monoambiente", texto_largo)):
            motivo = "no es doble ambiente"
        elif (c.get("requiere_parqueadero") and r["fuente"] not in c.get("parqueadero_opcional", [])
              and not ("parqueadero" in f or (r["parqueaderos"] or 0) > 0)):
            motivo = "sin parqueadero confirmado"
        elif c.get("max_min_carro") and (r.get("min_carro") is None or r["min_carro"] > c["max_min_carro"]):
            motivo = f"más de {c['max_min_carro']} min en carro" if r.get("min_carro") is not None else "sin ruta calculable"
        elif c.get("estrato_min") and r.get("estrato") and r["estrato"] < c["estrato_min"]:
            motivo = "estrato bajo"
        elif any(b in norm(f"{r['barrio']} {r['comuna']}") for b in c.get("excluir_barrios", [])):
            motivo = "barrio excluido"
        if motivo:
            descartes[motivo] = descartes.get(motivo, 0) + 1
        else:
            pasan.append(r)
    return pasan, descartes


def asignar_estrellas(avisos):
    """1 a 5 estrellas según el puesto por puntaje: top 5 % = 5, siguiente 10 % = 4, 20 % = 3, 30 % = 2, resto = 1.
    Airbnb se rankea aparte: su precio es de mes amoblado con todo incluido y no compite con los arriendos."""
    ab = [r for r in avisos if r["fuente"] == "airbnb"]
    if ab and len(ab) < len(avisos):
        asignar_estrellas(ab)
        return asignar_estrellas([r for r in avisos if r["fuente"] != "airbnb"])
    orden = sorted(avisos, key=lambda r: -r["puntaje"])
    n = len(orden) or 1
    for i, r in enumerate(orden):
        p = i / n
        r["estrellas"] = 5 if p < .05 else 4 if p < .15 else 3 if p < .35 else 2 if p < .65 else 1


def puntaje(r, cfg):
    """Suma de preferencias; los pesos están en config.json → preferencias.pesos."""
    pr, w = cfg["preferencias"], cfg["preferencias"]["pesos"]
    f = set(r["features"])
    s = 0.0
    area = r["area"]
    tot = r.get("total_est") or r["total"]  # sin admin informada: canon + admin estimada (admin_estimada)
    if area is None:
        s += w["area_sin_dato"]
    elif area >= pr["area_ideal"]:
        s += w["area_ideal"]
    elif area < pr["area_min"]:
        s += w["area_chica"]
    if tot:
        s += w["precio_ideal"] if tot <= pr["precio_ideal"] else -w["precio_por_100k_extra"] * (tot - pr["precio_ideal"]) / 100000
    d, ref, rt = r.get("dist_km"), pr["referencia"], pr.get("rutas", {})
    if r.get("min_carro") is not None:  # tiempos reales por calles
        if r.get("min_pie") is not None and r["min_pie"] <= rt.get("pie_max_min", 20):
            s += w["a_pie"]
        else:
            s += w["en_carro"] if r["min_carro"] <= rt.get("carro_max_min", 15) else w["lejos"]
    elif d is not None:
        s += w["a_pie"] if d <= ref["a_pie_km"] else w["en_carro"] if d <= ref["carro_km"] else w["lejos"]
    if r.get("min_carro") is not None:  # 21/12: lo principal es lo cerca, resta por minuto
        s -= w.get("por_minuto_carro", 0) * r["min_carro"]
    if r.get("estrato"):  # 21/12: prioriza estrato 4+; sin dato no suma ni resta
        s += w.get("estrato_4_mas", 0) if r["estrato"] >= 4 else w.get("estrato_3", 0) if r["estrato"] == 3 else 0
    if d is not None and d <= ref.get("cercania_km", 0):
        s += w.get("cercania_especial", 0)  # cercanía especial: ≤ cercania_km en línea recta a la referencia
    if r["zona"] in pr.get("zonas_preferidas", []):
        s += w["zona_preferida"]
    if "piso alto" not in f and (r.get("piso") or 0) >= pr.get("piso_alto_desde", 99):
        s += w.get("piso_alto", 0)  # piso numérico del portal (fincaraiz); el texto ya suma por features
    for feat, peso in w["features"].items():
        if feat in f:
            s += peso
    for feat in pr.get("deseables_sin_dato_resta", []):
        if feat not in f:
            s += w["deseable_sin_dato"]
    if r["admin"] is not None:
        s += w["admin_informada"]
    if r["tipo"] == "apartaestudio" or r["habs"] == 0:
        s += w.get("no_doble_ambiente", 0)  # 03/11: ya no descarta, resta
    if pr.get("tope_suave") and tot and tot > pr["tope_suave"]:
        s -= w.get("sobre_tope_por_100k", 0) * (tot - pr["tope_suave"]) / 100000
    if tot and area:
        s += max(0.0, min(1.5, (60000 - tot / area) / 20000))  # bonus por buen precio/m²
    return round(s, 1)


def clave_dup(r):
    """Claves para unir el mismo inmueble publicado varias veces: por coordenadas y, sin ellas, por barrio + m² + canon + habs."""
    if not r["area"]:
        return []
    ks = []
    if r["lat"] and r["lon"]:
        ks.append(("geo", round(r["canon"] or 0, -4), int(r["area"]), round(r["lat"], 3), round(r["lon"], 3)))
    b = norm(r["barrio"])
    if b and b not in ("el poblado", "envigado", "medellin", "otros"):  # barrio genérico no alcanza para unir
        ks.append(("barrio", b, int(r["area"]), round(r["canon"] or 0, -4), r["habs"]))
    return ks


# ---------------------------------------------------------------- estado


def cargar(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def _mezclar(base, extra):
    for k, v in extra.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _mezclar(base[k], v)
        else:
            base[k] = v
    return base


def cargar_config():
    """config.json + config.local.json (valores personales que no van al repo, p. ej. la clave de CARTO)."""
    return _mezclar(cargar(os.path.join(BASE, "config.json"), None), cargar(os.path.join(BASE, "config.local.json"), {}))


def guardar(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------------------------------------------------------------- reporte

def pesos(n):
    return "—" if n is None else "$" + f"{int(n):,}".replace(",", ".")


def escribir_reporte(vigentes, nuevos_ids, bajas_ids, meta, ruta):
    validacion = cargar(os.path.join(DATA, "validacion.json"), {})  # auditar.py --todos
    datos = []
    for r in vigentes:
        d = {k: r.get(k) for k in ("id", "fuente", "url", "titulo", "tipo", "zona", "barrio", "comuna", "canon", "admin",
                                   "total", "area", "habs", "banos", "parqueaderos", "estrato", "img", "publicado", "admin_nota",
                                   "features", "puntaje", "primer_visto", "tambien_en", "precio_hist", "favorito", "nota",
                                   "contacto", "whatsapp", "telefono", "wa_en_aviso", "direccion", "piso", "dist_km",
                                   "dist_aprox", "wa_origen", "vigilada", "resumen", "punto", "min_carro", "min_pie",
                                   "lat", "lon", "estrellas", "ubic_dudosa", "min_carro_alt", "min_carro_pin",
                                   "min_pico_am", "min_pico_pm", "perfil", "rescatado", "admin_est", "total_est",
                                   "zona_portal", "area_dudosa", "habs_dudosa")}
        d["nuevo"] = r["id"] in nuevos_ids
        d["bajo"] = r["id"] in bajas_ids
        d["valid"] = validacion.get(r["id"])
        datos.append(d)
    payload = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
    meta_json = json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")
    with open(os.path.join(BASE, "plantilla_reporte.html"), encoding="utf-8") as f:
        tpl = f.read()
    out = tpl.replace("/*__DATOS__*/[]", payload).replace("/*__META__*/{}", meta_json)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(out)


def escribir_csv(vigentes, ruta):
    cols = ["id", "fuente", "zona", "barrio", "tipo", "canon", "admin", "total", "area", "habs", "banos",
            "parqueaderos", "estrato", "dist_km", "min_carro", "min_pico_am", "min_pico_pm", "puntaje", "features",
            "contacto", "whatsapp", "telefono", "primer_visto", "publicado", "url"]
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in vigentes:
            w.writerow([", ".join(r[c]) if c == "features" else r.get(c) for c in cols])


# ---------------------------------------------------------------- main

def meta_publica(meta):
    """meta sin valores de config.local.json (la clave de CARTO): data/ultimo.json se sube al repo con git add -f.
    El HTML del reporte sí lleva la clave, porque el navegador la necesita para pedir el mapa."""
    m = dict(meta)
    if isinstance(m.get("mapa"), dict) and "clave" in m["mapa"]:
        m["mapa"] = {k: v for k, v in m["mapa"].items() if k != "clave"}
    return m


def corregir_cc_viejo(r):
    """Avisos de ciencuadras guardados antes del 24/12 con la admin sumada dos veces. Correrla de nuevo no cambia nada."""
    c, a = r.get("canon"), r.get("admin")
    if r.get("fuente") == "ciencuadras" and c and a and r.get("total") == c + a and "incluida" in (r.get("admin_nota") or "") and a < c:
        r["precio_hist"] = [[f, v - a if v else v] for f, v in r.get("precio_hist") or []]
        r["canon"], r["total"], r["admin_nota"] = c - a, c, ""


def regenerar(abrir=False):
    """Aplica la config actual (filtros finales, puntaje, estrellas) a la última corrida y reescribe el reporte."""
    cfg = cargar_config()
    u = cargar(os.path.join(DATA, "ultimo.json"), None)
    previos = cargar(os.path.join(DATA, "vistos.json"), {"avisos": {}})["avisos"]
    vs = [registro(**r) for r in u["vigentes"]]
    for r in vs:  # palabras de "moderno/remodelado" ampliadas: reaplicarlas al texto ya guardado
        if "remodelado" not in r["features"] and "remodelado" in detectar_features(
                " ".join([r["titulo"], r.get("resumen") or "", r.get("descripcion") or ""])):
            r["features"].append("remodelado")
    desc0 = {}
    for r in list(vs):
        m = evaluar(r, cfg)
        if m:
            desc0[m] = desc0.get(m, 0) + 1
            vs.remove(r)
    for r in vs:
        corregir_cc_viejo(r)
    marcas = cargar(os.path.join(DATA, "marcas.json"), {})
    a_mano = [r for r in vs if r["id"] in marcas.get("descartados", [])]
    if a_mano:
        desc0["descartado a mano"] = len(a_mano)
        vs = [r for r in vs if r not in a_mano]
    rescatar_favoritos(vs, previos, marcas)
    asignar_distancias(vs, cfg)
    verificar_ubicacion(vs, cfg)
    tiempos_ruta(vs, previos, cfg)
    vs, desc = filtros_finales(vs, cfg)
    n_zona = zona_por_barrio(vs)
    if n_zona:
        log(f"  zona corregida por el barrio: {n_zona} avisos")
    admin_estimada(vs, cfg)
    perfil_y_pico(vs, cfg)
    desc.update(desc0)
    for r in vs:
        r["puntaje"] = puntaje(r, cfg)
        r["favorito"] = r["id"] in marcas.get("favoritos", [])  # marcas.json editado después de la corrida
        r["nota"] = marcas.get("notas", {}).get(r["id"])
    asignar_estrellas(vs)
    nuevos = set(u["nuevos"])
    vs.sort(key=lambda r: (-(r["id"] in nuevos), -r["puntaje"], r["total"] or 0))
    meta = dict(u["meta"], vigentes=len(vs), criterios=cfg["criterios"], preferencias=cfg["preferencias"],
                contacto=cfg.get("contacto", {}), mapa=cfg.get("mapa", {}), descartes=dict(u["meta"].get("descartes", {}), **desc))
    ruta = os.path.join(REPORTES, "ultimo.html")
    escribir_reporte(vs, nuevos, set(u["bajas"]), meta, ruta)
    escribir_csv(vs, os.path.join(REPORTES, "ultimo.csv"))
    # 21/12: tops.py y artefacto/build_data.py leen ultimo.json; sin esto no veían el puntaje nuevo
    guardar(os.path.join(DATA, "ultimo.json"), {"meta": meta_publica(u["meta"]), "nuevos": u["nuevos"], "bajas": u["bajas"],
                                                "vigentes": [{k: v for k, v in r.items() if k != "descripcion"} for r in vs]})
    log(f"Regenerado: {len(vs)} vigentes · descartes nuevos {desc}")
    if abrir:
        webbrowser.open("file:///" + ruta.replace("\\", "/"))
    return 0


def limitar_breve(cfg):
    """--breve: topes de páginas y fichas por fuente, solo para esta corrida (config.json no cambia)."""
    for nombre in FUENTES:
        f = cfg["fuentes"].get(nombre)
        if not f:
            continue
        f["max_paginas"] = min(f.get("max_paginas", 30), 30)
        for k in ("max_fichas_por_corrida", "max_fichas"):
            if k in f:
                f[k] = min(f[k], 150)


def leer_en_paralelo(cfg, parcial, sin, solo, reanudar, ahora):
    """Un hilo por fuente; cada una deja su punto de control en data/parcial/<fecha>. La que falla no lo deja."""
    def leer(nombre, fn):
        t0 = time.time()
        try:
            L = list(fn(cfg["fuentes"][nombre], cfg["criterios"]))
            guardar(os.path.join(parcial, nombre + ".json"),
                    {"fecha": ahora, "incompleta": nombre in INCOMPLETAS, "avisos": L})
            log(f"[{nombre}] lista: {len(L)} avisos en {int((time.time() - t0) / 60)} min"
                + (" (incompleta)" if nombre in INCOMPLETAS else ""))
        except Exception as e:
            log(f"[{nombre}] falló en paralelo, se reintenta después: {type(e).__name__}: {e}")
    hilos = [threading.Thread(target=leer, args=(n, f), daemon=True) for n, f in FUENTES.items()
             if cfg["fuentes"].get(n, {}).get("activa") and n not in sin and solo in (None, n)
             and not (reanudar and os.path.exists(os.path.join(parcial, n + ".json")))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--abrir", action="store_true", help="abrir el reporte al terminar")
    ap.add_argument("--solo", help="correr solo esta fuente")
    ap.add_argument("--sin", help="saltar estas fuentes (separadas por coma); sus avisos de la corrida anterior se conservan")
    ap.add_argument("--reanudar", action="store_true",
                    help="reusar las fuentes ya leídas hoy (data/parcial/AAAA-MM-DD) en vez de volver a pedirlas")
    ap.add_argument("--paralelo", action="store_true",
                    help="leer las fuentes a la vez (un hilo por sitio: cada portal sigue recibiendo una petición a la vez)")
    ap.add_argument("--breve", action="store_true",
                    help="corrida corta: sin ciencuadras ni metrocuadrado (se conservan sus avisos) y con menos páginas y fichas")
    ap.add_argument("--sin-guardar", action="store_true", help="no actualizar data/vistos.json")
    ap.add_argument("--regenerar", action="store_true",
                    help="rearmar el reporte desde data/ultimo.json con la config actual, sin bajar nada")
    ap.add_argument("--log", help="mandar la salida a este archivo (sirve con pythonw y programadores)")
    args = ap.parse_args()
    if args.log:
        os.makedirs(os.path.dirname(os.path.abspath(args.log)), exist_ok=True)
        sys.stdout = sys.stderr = open(args.log, "w", encoding="utf-8", buffering=1)
    if args.regenerar:
        return regenerar(args.abrir)

    os.makedirs(DATA, exist_ok=True)
    cfg = cargar_config()
    marcas = cargar(os.path.join(DATA, "marcas.json"), {"descartados": [], "favoritos": [], "notas": {}})
    estado = cargar(os.path.join(DATA, "vistos.json"), {"meta": {}, "avisos": {}})
    avisos = estado["avisos"]
    global VISTOS_PREVIOS
    VISTOS_PREVIOS = set(estado.get("ids_vistos") or []) | set(avisos)
    for r in avisos.values():
        corregir_cc_viejo(r)
    primera = not avisos
    ahora = dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    crudos, errores, conteo_fuente = [], {}, {}
    sin = {s.strip() for s in (args.sin or "").split(",") if s.strip()}
    if args.breve:
        if not args.solo:
            sin |= {"ciencuadras", "metrocuadrado"}
        limitar_breve(cfg)
    parcial = os.path.join(DATA, "parcial", ahora[:10])
    if args.paralelo and not args.sin_guardar:
        leer_en_paralelo(cfg, parcial, sin, args.solo, args.reanudar, ahora)
        args.reanudar = True  # el ciclo de abajo toma los puntos de control y reintenta la fuente que falló
    for nombre, fn in FUENTES.items():
        fcfg = cfg["fuentes"].get(nombre, {})
        if fcfg.get("activa") and nombre in sin:
            log(f"[{nombre}] saltada (--sin): se conservan sus avisos de la corrida anterior")
            INCOMPLETAS.add(nombre)
            continue
        if not fcfg.get("activa") or (args.solo and args.solo != nombre):
            continue
        ck = os.path.join(parcial, nombre + ".json")
        if args.reanudar and os.path.exists(ck):
            g = cargar(ck, {})
            crudos.extend(g.get("avisos", []))
            if g.get("incompleta"):
                INCOMPLETAS.add(nombre)
            conteo_fuente[nombre] = len(g.get("avisos", []))
            log(f"[{nombre}] reusada de {ck}: {conteo_fuente[nombre]} avisos")
            continue
        log(f"[{nombre}]")
        n0 = len(crudos)
        try:
            for r in fn(fcfg, cfg["criterios"]):
                crudos.append(r)
        except Exception as e:  # una fuente caída no frena las demás
            errores[nombre] = f"{type(e).__name__}: {e}"
            INCOMPLETAS.add(nombre)  # lo que faltó por leer se conserva de la corrida anterior
            log(f"  ERROR {nombre}: {errores[nombre]}")
        conteo_fuente[nombre] = len(crudos) - n0
        if not args.sin_guardar and nombre not in errores:  # punto de control: si la corrida se corta, --reanudar sigue de aquí
            try:
                guardar(ck, {"fecha": ahora, "incompleta": nombre in INCOMPLETAS, "avisos": crudos[n0:]})
            except Exception as e:
                log(f"  (no se pudo guardar el punto de control de {nombre}: {type(e).__name__})")

    # fuentes saltadas o cortadas: se arrastran sus avisos vigentes de la corrida anterior que no se leyeron hoy
    if INCOMPLETAS:
        leidos_hoy = {r["id"] for r in crudos}
        prev = cargar(os.path.join(DATA, "ultimo.json"), {}).get("vigentes", [])
        for f in sorted(INCOMPLETAS):
            arr = [dict(r, arrastrado=True) for r in prev if r.get("fuente") == f and r["id"] not in leidos_hoy]
            for r in arr:
                corregir_cc_viejo(r)
            crudos.extend(arr)
            conteo_fuente[f + " (de la corrida anterior)"] = len(arr)
            log(f"[{f}] {len(arr)} avisos conservados de la corrida anterior")

    # filtrar y deduplicar
    descartes, pasan, por_id = {}, [], {}
    for r in crudos:
        if r["id"] in por_id:
            continue
        por_id[r["id"]] = r
        motivo = evaluar(r, cfg)
        if motivo:
            descartes[motivo] = descartes.get(motivo, 0) + 1
            continue
        if r["id"] in marcas.get("descartados", []):
            descartes["descartado a mano"] = descartes.get("descartado a mano", 0) + 1
            continue
        pasan.append(r)
    unicos, por_clave = [], {}
    for r in pasan:
        ks = clave_dup(r)
        otro = next((por_clave[k] for k in ks if k in por_clave), None)
        if otro:
            otro.setdefault("tambien_en", []).append({"fuente": r["fuente"], "url": r["url"]})
            for f in r["features"]:
                if f not in otro["features"]:
                    otro["features"].append(f)
            for campo in ("whatsapp", "telefono", "estrato", "lat", "lon"):  # completar lo que le falte
                if otro.get(campo) is None and r.get(campo) is not None:
                    otro[campo] = r[campo]
            continue
        for k in ks:
            por_clave[k] = r
        r.setdefault("tambien_en", [])
        unicos.append(r)

    # estado: nuevos y bajas de precio
    enriquecer(unicos, avisos, cfg)
    tope = cfg["criterios"]["precio_max"]
    caros = [r for r in unicos if cfg["criterios"]["precio_max_incluye_admin"] and (r["total"] or 0) > tope]
    if caros:  # la admin leída de la ficha los dejó por encima del tope
        descartes["precio (admin de la ficha)"] = len(caros)
        unicos = [r for r in unicos if r not in caros]
    rescatar_favoritos(unicos, avisos, marcas)
    asignar_distancias(unicos, cfg)
    verificar_ubicacion(unicos, cfg)
    tiempos_ruta(unicos, avisos, cfg)
    unicos, desc_finales = filtros_finales(unicos, cfg)
    unicos, desc_ab = fichas_airbnb(unicos, cfg)
    desc_finales.update(desc_ab)
    n_zona = zona_por_barrio(unicos)
    if n_zona:
        log(f"  zona corregida por el barrio: {n_zona} avisos")
    admin_estimada(unicos, cfg)
    perfil_y_pico(unicos, cfg)
    descartes.update(desc_finales)
    nuevos, bajas = set(), set()
    for r in unicos:
        prev = avisos.get(r["id"])
        r["puntaje"] = puntaje(r, cfg)
        r["favorito"] = r["id"] in marcas.get("favoritos", [])
        r["nota"] = marcas.get("notas", {}).get(r["id"])
        if prev is None:
            nuevos.add(r["id"])
            r["primer_visto"] = ahora
            r["precio_hist"] = [[ahora[:10], r["total"]]]
        else:
            r["primer_visto"] = prev.get("primer_visto", ahora)
            hist = prev.get("precio_hist") or []
            if hist and r["total"] is not None and hist[-1][1] is not None and r["total"] != hist[-1][1]:
                hist = hist + [[ahora[:10], r["total"]]]
                if r["total"] < hist[-2][1]:
                    bajas.add(r["id"])
            r["precio_hist"] = hist or [[ahora[:10], r["total"]]]
        r["ultimo_visto"] = (prev or {}).get("ultimo_visto", ahora) if r.get("arrastrado") else ahora
    asignar_estrellas(unicos)
    unicos.sort(key=lambda r: (-(r["id"] in nuevos), -r["puntaje"], r["total"] or 0))

    meta = {
        "fecha": ahora, "primera_corrida": primera, "ultima_corrida_anterior": estado["meta"].get("ultima_corrida"),
        "leidos": len(por_id), "vigentes": len(unicos), "nuevos": len(nuevos), "bajas": len(bajas),
        "por_fuente": conteo_fuente, "descartes": descartes, "errores": errores, "criterios": cfg["criterios"],
        "incompletas": sorted(INCOMPLETAS),
        "preferencias": cfg["preferencias"], "contacto": cfg.get("contacto", {}), "mapa": cfg.get("mapa", {}),
    }

    if not args.sin_guardar:
        for r in unicos:
            guardado = {k: v for k, v in r.items() if k != "descripcion"}
            avisos[r["id"]] = guardado
        # lo viejo: avisos que no aparecen hace más de retener_dias y no tienen marca (favorito, nota, descarte) salen
        # del estado; si vuelven a publicarse cuentan como nuevos
        dias = cfg.get("reporte", {}).get("retener_dias", 30)
        limite = (dt.datetime.now() - dt.timedelta(days=dias)).strftime("%Y-%m-%d")
        marcados = set(marcas.get("favoritos", [])) | set(marcas.get("notas", {})) | set(marcas.get("descartados", []))
        viejos = [k for k, v in avisos.items() if (v.get("ultimo_visto") or "")[:10] < limite and k not in marcados]
        for k in viejos:
            del avisos[k]
        if viejos:
            log(f"  estado: {len(viejos)} avisos sin aparecer hace más de {dias} días borrados de vistos.json")
        estado["meta"] = {"ultima_corrida": ahora}
        estado["ids_vistos"] = sorted(VISTOS_PREVIOS | set(por_id))
        guardar(os.path.join(DATA, "vistos.json"), estado)
        guardar(os.path.join(DATA, "ultimo.json"), {"meta": meta_publica(meta), "nuevos": sorted(nuevos), "bajas": sorted(bajas),
                                                    "vigentes": [{k: v for k, v in r.items() if k != "descripcion"} for r in unicos]})

    os.makedirs(REPORTES, exist_ok=True)
    nombre = dt.datetime.now().strftime("%Y-%m-%d_%H%M") + (".prueba" if args.sin_guardar else "") + ".html"
    ruta = os.path.join(REPORTES, nombre)
    escribir_reporte(unicos, nuevos, bajas, meta, ruta)
    if not args.sin_guardar:  # una prueba (--sin-guardar) no pisa el reporte de la última corrida completa
        escribir_reporte(unicos, nuevos, bajas, meta, os.path.join(REPORTES, "ultimo.html"))
        escribir_csv(unicos, os.path.join(REPORTES, "ultimo.csv"))

    log(f"\nLeídos {len(por_id)} · vigentes {len(unicos)} · nuevos {len(nuevos)} · bajaron {len(bajas)}")
    log(f"Descartes: {descartes}")
    if errores:
        log(f"Errores: {errores}")
    log(f"Reporte: {ruta}")
    with open(os.path.join(DATA, "ultima_corrida.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(LOG))

    abrir = cfg.get("reporte", {}).get("abrir_al_terminar", "nunca")
    if args.abrir and (abrir == "siempre" or (abrir == "si_hay_nuevos" and (nuevos or bajas))):
        webbrowser.open("file:///" + ruta.replace("\\", "/"))
    return 0 if len(errores) < len([1 for v in cfg["fuentes"].values() if v.get("activa")]) else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.version_info < (3, 10):  # el README pide 3.10+; en macOS el python3 del sistema suele ser 3.9
        print(f"Aviso: floor-mde está probado con Python 3.10+ y este es {sys.version.split()[0]}. "
              "Si algo falla, usar un Python más nuevo (p. ej. python3.12).", file=sys.stderr)
    sys.exit(main())

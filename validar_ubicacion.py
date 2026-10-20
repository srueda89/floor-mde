"""Valida que el barrio de cada aviso coincida con sus coordenadas.

Referencias del barrio: geocodificación de OpenStreetMap (Nominatim, cacheada en data/barrios_geo.json)
y la mediana de los demás avisos con ese barrio. Un aviso es dudoso si queda lejos de ambas.

Uso:
    python -I validar_ubicacion.py            # informe sobre data/ultimo.json
    python -I validar_ubicacion.py --km 1.5   # umbral de distancia
"""
import argparse
import json
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # con -I no se agrega solo
import arriendos as a  # noqa: E402

CACHE = os.path.join(a.DATA, "barrios_geo.json")
GENERICOS = {"", "el poblado", "poblado", "envigado", "medellin", "guayabal", "san diego", "otros", "centro", "sur"}


def municipio(r):
    t = a.norm(" ".join([r["comuna"], r["url"], r["zona"]]))
    return "Envigado" if "envigado" in t else "Medellín"


def geocodificar(barrio, mun, cache):
    k = f"{a.norm(barrio)}|{mun}"
    if k in cache:
        return cache[k]
    q = urllib.parse.urlencode({"q": f"{barrio}, {mun}, Antioquia, Colombia", "format": "json", "limit": 1,
                                "viewbox": "-75.65,6.30,-75.50,6.12", "bounded": 1})
    try:
        d = json.loads(a.http_get("https://nominatim.openstreetmap.org/search?" + q,
                                  {"User-Agent": "arriendos-mde-personal/1.0 (uso personal)"}, intentos=2))
        cache[k] = [float(d[0]["lat"]), float(d[0]["lon"]), d[0].get("display_name", "")[:80]] if d else None
    except Exception:
        return None  # sin guardar: se reintenta la próxima vez
    time.sleep(1.1)  # política de Nominatim: 1 req/s
    return cache[k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--km", type=float, default=1.5)
    args = ap.parse_args()
    u = json.load(open(os.path.join(a.DATA, "ultimo.json"), encoding="utf-8"))
    vs = [r for r in u["vigentes"] if r.get("lat") and r.get("lon")]
    cache = a.cargar(CACHE, {})

    por_barrio = {}
    for r in vs:
        por_barrio.setdefault(a.norm(r["barrio"]), []).append((r["lat"], r["lon"]))
    med = {b: (sorted(x[0] for x in p)[len(p) // 2], sorted(x[1] for x in p)[len(p) // 2]) for b, p in por_barrio.items() if len(p) >= 3}

    barrios = {(r["barrio"], municipio(r)) for r in vs if a.norm(r["barrio"]) not in GENERICOS}
    print(f"{len(vs)} avisos con coordenadas · {len(barrios)} barrios distintos para geocodificar")
    for b, m in sorted(barrios):
        geocodificar(b, m, cache)
    a.guardar(CACHE, cache)

    dudosos, sin_ref = [], 0
    for r in vs:
        b = a.norm(r["barrio"])
        if b in GENERICOS:
            continue
        g = cache.get(f"{b}|{municipio(r)}")
        dg = a.distancia_km(r["lat"], r["lon"], g[0], g[1]) if g else None
        dm = a.distancia_km(r["lat"], r["lon"], *med[b]) if b in med else None
        if dg is None and dm is None:
            sin_ref += 1
            continue
        lejos = [d for d in (dg, dm) if d is not None]
        if all(d > args.km for d in lejos):
            dudosos.append((min(lejos), dg, dm, r, g))
    dudosos.sort(key=lambda x: -x[0])
    print(f"Dudosos (> {args.km} km del barrio según OSM y según los demás avisos): {len(dudosos)} · sin referencia: {sin_ref}\n")
    for _, dg, dm, r, g in dudosos:
        print(f"  {r['barrio'][:22]:<22} {r['zona']:<10} OSM {dg if dg is None else round(dg, 1)} km · mediana {dm if dm is None else round(dm, 1)} km"
              f" · {r.get('min_carro')} min · {r['fuente']} {r['url']}")
    json.dump([{"id": r["id"], "barrio": r["barrio"], "km_osm": dg, "km_mediana": dm, "url": r["url"],
                "lat": r["lat"], "lon": r["lon"], "ref_osm": g} for _, dg, dm, r, g in dudosos],
              open(os.path.join(a.DATA, "ubicaciones_dudosas.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()

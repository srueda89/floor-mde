"""Tops por zona → reportes/tops.html.

Toma data/ultimo.json (vigentes), quita descartados y caídos (data/validacion.json) y deja los mejores N por zona
según puntaje, con filtros por zona, precio, habitaciones, parqueadero y WhatsApp. Cada tarjeta trae el botón de
WhatsApp con el pedido de cotización ya escrito (el envío lo hace la persona) y de dónde salió el número.

    python -I tops.py [--por-zona 25] [--abrir]
"""
import argparse, html, json, os, re, sys, urllib.parse, webbrowser

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import arriendos as a  # noqa: E402
import whatsapp as w  # noqa: E402

DATA, REP = os.path.join(AQUI, "data"), os.path.join(AQUI, "reportes")


def cargar(p, defecto):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return defecto


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--por-zona", type=int, default=25)
    ap.add_argument("--abrir", action="store_true")
    args = ap.parse_args()
    cfg = a.cargar_config()
    u = cargar(os.path.join(DATA, "ultimo.json"), {})
    marcas = cargar(os.path.join(DATA, "marcas.json"), {})
    val = cargar(os.path.join(DATA, "validacion.json"), {})
    wa_chk = cargar(os.path.join(DATA, "whatsapp_validado.json"), {})
    # números revisados a mano en Chrome (filtro final del 28/10)
    rev = {}
    for p in sorted(os.listdir(DATA)):
        f = os.path.join(DATA, p, "final.json")
        if p.startswith("filtro-final") and os.path.exists(f):
            for k, v in (cargar(f, {}).get("wa") or {}).items():
                if v.get("numero"):
                    rev[k] = (v["numero"], v.get("origen") or "revisado en Chrome")
    descartados = set(marcas.get("descartados", []))
    notas = marcas.get("notas", {})
    favs = set(marcas.get("favoritos", []))
    nuevos = {r if isinstance(r, str) else r["id"] for r in u.get("nuevos", [])}

    por_zona = {}
    for r in u.get("vigentes", []):
        if r.get("dist_aprox") and a.norm(r.get("barrio") or "") in ("na", "n a", ""):
            r = dict(r, punto=None, min_carro=None, min_pico_pm=None)  # punto inventado (barrio "Na"): sin minutos
        if r["id"] in descartados or (val.get(r["id"]) or {}).get("estado") == "caido":
            continue
        zona = "Airbnb (mes de prueba)" if r["fuente"] == "airbnb" else (r.get("zona") or "Otra")
        # la zona del portal sale de la búsqueda; si el barrio dice otra zona de Medellín, manda el barrio
        zb = a._zona_por_texto(r.get("barrio") or "", a.ZONA_POR_BARRIO_MDE)
        if r["fuente"] != "airbnb" and zb != "Otra" and zona not in ("Envigado", "Itagüí", "Sabaneta", "Bello"):
            zona = zb
        if zona in ("Otra", "Medellin", "Medellín"):
            zona = "Barrio sin identificar"
        por_zona.setdefault(zona, []).append(r)

    pt = lambda r: (r["lat"], r["lon"]) if r.get("lat") and r.get("lon") else tuple(r.get("punto") or (None, None))
    # todos los vigentes (no solo los tops) para el mapa de calor: [lat, lon, total, área, pico tarde, puntaje, airbnb]
    calor = [[round(pt(r)[0], 5), round(pt(r)[1], 5), r.get("total"), r.get("area"), r.get("min_pico_pm"),
              round(r.get("puntaje") or 0, 1), int(r["fuente"] == "airbnb"), r.get("estrato")]
             for rs in por_zona.values() for r in rs if pt(r)[0]]
    items = []
    for zona, rs in por_zona.items():
        rs.sort(key=lambda r: -(r.get("puntaje") or 0))
        for i, r in enumerate(rs[:args.por_zona], 1):
            num, origen, fiable = None, "", False
            if r["id"] in rev:
                num, origen = rev[r["id"]]
                origen, fiable = "revisado en Chrome: " + origen, True
            elif r.get("whatsapp") and r["fuente"] != "fincaraiz":
                num, origen, fiable = r["whatsapp"], ("del aviso" if r.get("wa_origen") != "inmobiliaria"
                                                      else "WhatsApp general de la inmobiliaria"), True
            elif r.get("whatsapp"):
                num = r["whatsapp"]
                origen = ("WhatsApp general de la inmobiliaria" if r.get("wa_origen") == "inmobiliaria"
                          else "tomado del mismo inmueble en otro portal: confirmar que sea de esta inmobiliaria")
                fiable = r.get("wa_origen") == "inmobiliaria"
            if num and not re.fullmatch(r"573\d{9}", num):
                origen, num = f"número raro ({num}): usar el aviso", None
            chk = wa_chk.get(num or "")
            msg = (w.mensaje([r], cfg["contacto"]) if r["fuente"] != "airbnb" else "")
            parq = "confirmado" if ("parqueadero" in r["features"] or (r.get("parqueaderos") or 0) > 0) else \
                   "no" if "sin parqueadero" in r["features"] else "sin dato"
            items.append(dict(
                id=r["id"], zona=zona, rk=i, url=r["url"], img=r.get("img"), total=r.get("total"), canon=r.get("canon"),
                admin=r.get("admin"), area=r.get("area"), habs=r.get("habs"), banos=r.get("banos"), estrato=r.get("estrato"),
                barrio=r.get("barrio") or "", tipo=r.get("tipo"), min_carro=r.get("min_carro"), pico=r.get("min_pico_pm"),
                parq=parq, amob="amoblado (negociable)" in r["features"], est=r.get("estrellas"), pts=round(r.get("puntaje") or 0, 1),
                contacto=r.get("contacto") or "", fuente=r["fuente"], nuevo=r["id"] in nuevos, fav=r["id"] in favs,
                nota=notas.get(r["id"], ""), num=num, origen=origen, fiable=fiable,
                wa_ok=None if not chk else chk.get("ok"), wa_nombre=(chk or {}).get("nombre", ""),
                vivo=(val.get(r["id"]) or {}).get("estado"), vivo_motivo=(val.get(r["id"]) or {}).get("motivo", ""), msg=msg,
                titulo=r.get("titulo") or "", lat=pt(r)[0], lon=pt(r)[1]))
    zonas = sorted(por_zona, key=lambda z: (z.startswith("Airbnb"), -len(por_zona[z])))
    meta = dict(fecha=(u.get("meta") or {}).get("fecha"), por_zona=args.por_zona,
                ref=cfg["preferencias"]["referencia"]["nombre"], wa_val=bool(wa_chk),
                conteo={z: len(por_zona[z]) for z in zonas},
                mapa=cfg.get("mapa", {}), refp=[cfg["preferencias"]["referencia"]["lat"], cfg["preferencias"]["referencia"]["lon"]])
    plantilla = open(os.path.join(AQUI, "plantilla_tops.html"), encoding="utf-8").read()
    out = plantilla.replace("/*DATOS*/", "const D=" + json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
                            + ";const Z=" + json.dumps(zonas, ensure_ascii=False)
                            + ";const H=" + json.dumps(calor) + ";const META=" + json.dumps(meta, ensure_ascii=False) + ";")
    json.dump([x["id"] for x in items if x["fuente"] != "airbnb"], open(os.path.join(DATA, "tops_ids.json"), "w"))
    dest = os.path.join(REP, "tops.html")
    open(dest, "w", encoding="utf-8").write(out)
    con = sum(1 for x in items if x["num"])
    print(f"{len(items)} avisos en {len(zonas)} zonas, {con} con WhatsApp → {dest}")
    if args.abrir:
        webbrowser.open("file://" + dest)


if __name__ == "__main__":
    main()

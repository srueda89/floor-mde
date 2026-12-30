"""Comparador de carros: fichas de los modelos de carros.json, usados y nuevos publicados en CarroYa, y reporte HTML.

Uso:
    python -I carros.py              # baja avisos de CarroYa y arma reportes/carros.html
    python -I carros.py --abrir      # igual y lo abre en el navegador
    python -I carros.py --regenerar  # rearma el HTML con data/carros.json sin bajar nada

Fuentes: CarroYa (API pública que usa su propia web; un pedido a la vez con pausa). TuCarro (Mercado Libre)
bloquea bots, igual que en arriendos. Los precios de lista y las fichas técnicas viven en carros.json
(investigados a mano, con fuente y fecha). El contacto lo hace la persona: el reporte solo deja el mensaje escrito.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
import webbrowser

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)  # con -I no se agrega solo
import arriendos as a  # noqa: E402

CONFIG = os.path.join(AQUI, "carros.json")
DATOS = os.path.join(a.DATA, "carros.json")
VISTOS = os.path.join(a.DATA, "carros_vistos.json")
SALIDA = os.path.join(a.REPORTES, "carros.html")
API = "https://carroya-habilitadora-api.avaldigitallabs.com/find-filters"


# ---------------------------------------------------------------- CarroYa

def carroya(params):
    cuerpo = json.dumps({"seoArray": [], "params": params, "isReqForRedirect": False}).encode()
    req = urllib.request.Request(API, data=cuerpo, headers={
        "Content-Type": "application/json", "User-Agent": a.UA, "Origin": "https://www.carroya.com",
        "Referer": "https://www.carroya.com/"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                j = json.load(r)
            time.sleep(a.PAUSA)
            return j
        except (OSError, ValueError):
            if i == 2:
                raise
            time.sleep(3 * (i + 1))


def avisos_de(j):
    """Los avisos vienen dentro de results (superHighlights, megaHighlights…): se reconocen por ccomentarios."""
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if "ccomentarios" in o and o.get("id"):
                out[o["id"]] = o
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(j.get("results") or {})
    return list(out.values())


def url_aviso(x):
    # el API trae "https://www.carroya.comalle/usado/…": le falta "/det"
    u = (x.get("detail") or "").replace("carroya.comalle/", "carroya.com/detalle/")
    u = urllib.parse.quote(u, safe=":/,.-")  # trae tildes en la ciudad
    return u if u.startswith("https://www.carroya.com/detalle/") else f"https://www.carroya.com/buscar?q={x['id']}"


def bajar_modelo(m, cfg):
    vistos = {}
    for marca in m["carroya"]["marcas"]:
        for linea in m["carroya"]["lineas"]:
            pagina, paginas = 1, 1
            while pagina <= min(paginas, cfg["max_paginas"]):
                j = carroya({"page": str(pagina), "category": "Automóviles y Camionetas", "brand": marca, "model": linea})
                paginas = j.get("pages") or 1
                for x in avisos_de(j):
                    vistos[x["id"]] = x
                pagina += 1
    return list(vistos.values())


def normalizar(x, m):
    texto = " ".join(str(x.get(k) or "") for k in ("title", "cltitulo", "clinea2", "ccomentarios"))  # sin ccombustible: a veces está mal
    return dict(
        id="carroya:" + x["id"], modelo=m["nombre"], titulo=x.get("title") or "", version=x.get("clinea2") or "",
        anio=a.to_int(x.get("year")), km=a.to_int(x.get("kilometers")), precio=a.to_int(x.get("price")),
        ciudad=(x.get("city") or "").title(), depto=(x.get("cdivision") or "").title(),
        combustible=x.get("ccombustible") or "", caja=x.get("ctipocaja") or "", estado=x.get("ctipoaviso") or "",
        vende=x.get("cofrecidopor") or "", empresa=(x.get("cnombreempresa") or "").replace("Nd", "").strip(),
        vendido=x.get("sold") == "S", publicado=(x.get("cfechapublicacion") or "")[:10], url=url_aviso(x),
        img=x.get("curlimagen") or "", texto=a.norm(texto), resumen=re.sub(r"\s+", " ", x.get("ccomentarios") or "")[:300],
        fuente="carroya")


def cumple(r, m, crit):
    f = m["carroya"]
    if r["vendido"] or not r["precio"]:
        return False, "vendido o sin precio"
    if f.get("combustible") and r["combustible"] and a.norm(r["combustible"]) != a.norm(f["combustible"]):
        return False, "otro combustible"
    if f.get("incluir") and not re.search(f["incluir"], r["texto"]):
        return False, "no es la versión buscada"
    if f.get("excluir") and re.search(f["excluir"], r["texto"]):
        return False, "otra versión"
    if r["anio"] and r["anio"] < crit["anio_min"]:
        return False, "año"
    if r["precio"] < crit["precio_min"] or r["precio"] > crit["precio_max"]:
        return False, "precio fuera de rango"
    return True, ""


# ---------------------------------------------------------------- concesionarios oficiales
# Inventarios de usados y 0 km que publican concesionarios de Medellín (revisado 28/10/2026). Cada función
# devuelve avisos crudos con el formato de normalizar(); el modelo se asigna después con modelos[].patron.
# Nunca se guarda la placa (Autoamérica la trae en data-plate, Ayurá en el detalle).

def _num(s):
    return a.to_int(re.sub(r"[^\d]", "", s or "")) if s else None


def _limpio(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _aviso(fuente, id_, titulo, precio, anio, km, url, ciudad="Medellín", caja="", combustible="", img=""):
    return dict(id=f"{fuente}:{id_}", modelo="", titulo=titulo, version="", anio=anio, km=km, precio=precio,
                ciudad=ciudad, depto="Antioquia" if a.norm(ciudad) in ("medellin", "rionegro", "envigado", "sabaneta", "itagui", "bello") else "",
                combustible=combustible, caja=caja.title(), estado="0 km" if km == 0 else "usado", vende="Concesionario",
                empresa=FUENTES_OFICIALES[fuente]["nombre"], vendido=False, publicado="", url=url, img=img,
                texto=a.norm(titulo), resumen="", fuente=fuente)


def oficial_autoamerica(cfg, patrones):
    vistos = {}
    for ruta in ("usados-toyota-2", "usados-toyota", "usados-certificados-toyota", "usados-multimarca"):
        s = a.http_get(f"https://autoamerica.com.co/{ruta}/")
        for b in re.findall(r'<section class="galeryAuto-prin.*?</section>', s, re.S):
            g = lambda cls: _limpio((re.search(rf'class="{cls}"[^>]*>(.*?)</(?:div|a|h2)>', b, re.S) or [None, ""])[1])
            uid = (re.search(r"usado_id=(\d+)", b) or [None, None])[1]
            if not uid or uid in vistos:
                continue
            img = (re.search(r'class="galeryAuto-imgVehiculo" src="([^"]+)"', b) or [None, ""])[1]
            vistos[uid] = _aviso("autoamerica", uid, g("galeryAuto-infoTituMarca"), _num(g("galeryAuto-infoprecio")),
                                 _num(g("galeryAuto-infotipoAno")), _num(g("galeryAuto-infoKilometraje")),
                                 f"https://autoamerica.com.co/usados-listadosv2/?usado_id={uid}",
                                 ciudad=g("galeryAuto-infoSede").replace("Sede:", "").strip() or "Medellín",
                                 caja=g("galeryAuto-infotipoVehiculo"), img=img)
    return list(vistos.values())


def _wp_lista(base, tipo):
    out, pagina = [], 1
    while True:
        lote = json.loads(a.http_get(f"{base}/wp-json/wp/v2/{tipo}?per_page=100&page={pagina}"))
        out += lote
        if len(lote) < 100:
            return out
        pagina += 1


def oficial_autolarte(cfg, patrones):
    out = []
    for x in _wp_lista("https://autolarte.com.co", "vehiculos-usados"):
        titulo = _limpio(x["title"]["rendered"])
        if not any(re.search(p, a.norm(titulo)) for p in patrones):  # solo baja el detalle de lo que interesa
            continue
        s = a.http_get(x["link"])
        campo = lambda k: _limpio((re.search(rf'id="{k}".*?jet-listing-dynamic-field__content"\s*>(.*?)</div>', s, re.S) or [None, ""])[1])
        img = (re.search(r'<img[^>]+src="(https://autolarte\.com\.co/wp-content/uploads/[^"]+)"[^>]*class="[^"]*attachment', s) or [None, ""])[1]
        out.append(_aviso("autolarte", x["id"], f'{campo("marca")} {titulo}'.strip(), _num(campo("precio")),
                          _num(campo("modelo")), _num(campo("kilometraje")), x["link"], img=img))
    return out


def oficial_loscoches(cfg, patrones):
    out = []
    for x in _wp_lista("https://loscoches.com", "car-dealer"):
        f = x.get("acf") or x.get("ACF") or {}
        ciudad = (f.get("city") or [""])[0] if isinstance(f.get("city"), list) else f.get("city") or ""
        titulo = _limpio(x["title"]["rendered"])
        out.append(_aviso("loscoches", x["id"], titulo, _num(f.get("price")), _num(f.get("year")), _num(f.get("km")), x["link"],
                          ciudad=ciudad, caja=f.get("gearbox") or "", combustible=(f.get("fuel_type") or "").strip().title(),
                          img=f.get("featured_media") or ""))
    return out


def oficial_ayura(cfg, patrones):
    out = []
    for x in _wp_lista("https://ayuraseminuevos.ayuragroup.com", "usados"):
        titulo = _limpio(x["title"]["rendered"])
        if not any(re.search(p, a.norm(titulo)) for p in patrones):
            continue
        t = _limpio(a.http_get(x["link"]))
        dato = lambda k: (re.search(rf"\b{k} (.+?) (?:Modelo|Año|Kilometraje|Precio|Placa|Color|Combustible|Transmisión|Tracción)\b", t) or [None, ""])[1]
        out.append(_aviso("ayura", x["id"], titulo, _num(dato("Precio")), _num(dato("Año")), _num(dato("Kilometraje")), x["link"],
                          caja=dato("Transmisión"), combustible=dato("Combustible")))
    return out


FUENTES_OFICIALES = {
    "autoamerica": dict(nombre="Autoamérica (Toyota)", fn=oficial_autoamerica),
    "autolarte": dict(nombre="Autolarte (usados, BYD/Renault y otras)", fn=oficial_autolarte),
    "loscoches": dict(nombre="Los Coches (MG)", fn=oficial_loscoches),
    "ayura": dict(nombre="Ayurá Seminuevos", fn=oficial_ayura),
}


def asignar_modelo(r, modelos):
    for m in modelos:
        if m.get("patron") and re.search(m["patron"], r["texto"]) and not (m["carroya"].get("excluir") and re.search(m["carroya"]["excluir"], r["texto"])):
            return m
    return None


# ---------------------------------------------------------------- puntaje

def precio_lista(f):
    ps = [v["precio_cop"] for v in f.get("versiones") or [] if v.get("precio_cop")]
    return min(ps) if ps else None


def puntaje_aviso(r, f, cfg):
    w = cfg["pesos_usados"]
    s = 0.0
    nuevo = precio_lista(f)
    if nuevo and r["precio"]:
        r["vs_nuevo"] = round(100 * (r["precio"] - nuevo) / nuevo)
        s += w["por_cada_10pct_bajo_nuevo"] * (-r["vs_nuevo"] / 10)
    if r["km"] is not None:
        s += w["por_cada_10mil_km"] * (r["km"] / 10000)
    if r["anio"]:
        s += w["por_anio_de_uso"] * max(0, dt.date.today().year - r["anio"])
    if a.norm(r["depto"]) in [a.norm(d) for d in cfg["criterios"]["deptos_cerca"]]:
        s += w["en_antioquia"]
    if r["vende"].lower().startswith("concesionario") or r["estado"] == "nuevo":
        s += w["concesionario"]
    return round(s + f.get("puntaje_modelo", 0), 1)


def puntaje_modelo(f, cfg, ref):
    """Puntaje de la ficha (solo ordena): precio, autonomía/consumo, baúl, seguridad y garantía, comparado con el carro de referencia."""
    w = cfg["pesos_modelos"]
    s, porque = 0.0, []
    p = precio_lista(f)
    if p:
        s += w["por_millon_bajo_tope"] * (cfg["criterios"]["presupuesto"] - p) / 1e6
    if f.get("autonomia_wltp"):  # WLTP, o NEDC × 0,85, para comparar parejo
        s += w["por_100km_autonomia"] * f["autonomia_wltp"] / 100
    if f.get("baul_l") and ref.get("baul_l"):
        d = f["baul_l"] - ref["baul_l"]
        s += w["por_100l_baul_vs_mi_carro"] * d / 100
        porque.append(f"baúl {'+' if d >= 0 else ''}{d} l vs tu carro")
    if f.get("airbags"):
        s += w["por_airbag"] * f["airbags"]
    if f.get("adas"):
        s += w["adas"]
    if f.get("estrellas_ncap") is not None:
        s += w["por_estrella_ncap"] * f["estrellas_ncap"]
    if f.get("tipo") == "BEV":
        s += w["electrico"]
    elif f.get("tipo") in ("HEV", "MHEV", "PHEV", "REEV"):
        s += w["hibrido"]
    elif f.get("tipo") == "GAS":
        s += w.get("gasolina", 0)
    return round(s, 1), porque


# ---------------------------------------------------------------- retoma

def retoma(ref, cfg):
    """Precio de mercado del carro de referencia en CarroYa (misma línea, año ± 1)."""
    c = ref.get("carroya")
    if not c or not ref.get("anio"):
        return None
    precios = []
    for linea in c["lineas"]:
        j = carroya({"page": "1", "category": "Automóviles y Camionetas", "brand": c["marca"], "model": linea})
        for x in avisos_de(j):
            r = normalizar(x, {"nombre": ref["nombre"]})
            if r["anio"] and abs(r["anio"] - ref["anio"]) <= 1 and r["precio"] and not r["vendido"]:
                if not c.get("incluir") or re.search(c["incluir"], r["texto"]):
                    precios.append(r["precio"])
    if len(precios) < 3:
        return {"n": len(precios), "nota": "muy pocos avisos para estimar"}
    precios.sort()
    q = statistics.quantiles(precios, n=4)
    # una retoma en concesionario suele quedar por debajo del precio publicado entre particulares
    return {"n": len(precios), "p25": int(q[0]), "mediana": int(statistics.median(precios)), "p75": int(q[2]),
            "retoma_estimada": int(statistics.median(precios) * cfg["criterios"]["factor_retoma"])}


# ---------------------------------------------------------------- reporte

def fmt(n):
    return "$" + f"{round(n):,}".replace(",", ".") if n else "—"


def mensaje(cfg, modelo, version=None, aviso=None):
    k = cfg["contacto"]
    lineas = [k["saludo"].replace("{modelo}", modelo + (f" {version}" if version else ""))]
    if aviso:
        lineas += [f"{aviso['titulo']} · {aviso['anio']} · {aviso['km']:,} km · {fmt(aviso['precio'])}".replace(",", "."), aviso["url"], ""]
    lineas += [k["pedido"], *["• " + p for p in (k["preguntas_usado"] if aviso else k["preguntas_nuevo"])]]
    if cfg["mi_carro"].get("nombre") and not aviso:
        lineas += ["", k["retoma"].replace("{mi_carro}", cfg["mi_carro"]["descripcion"])]
    lineas += ["", k["cierre"]]
    return "\n".join(lineas)


def boton_wa(numero, texto, etiqueta):
    n = re.sub(r"\D", "", numero or "")
    if len(n) == 10 and n.startswith("3"):
        n = "57" + n
    if not n:
        return ""
    return (f'<a class="btn wa" href="https://wa.me/{n}?text={urllib.parse.quote(texto)}" target="_blank" rel="noopener">'
            f'{html.escape(etiqueta)}</a>')


def escribir(d, cfg):
    e = lambda s: html.escape(str(s if s is not None else ""))
    ref = cfg["mi_carro"]
    fichas = sorted(d["fichas"], key=lambda f: -f["puntaje_modelo"])
    # precio de usado por modelo: avisos vigentes de CarroYa/concesionarios (los mismos de la sección de usados)
    por_modelo = {}
    for r in d["avisos"]:
        por_modelo.setdefault(r["modelo"], []).append(r)

    def usado(f):
        xs = [r for r in por_modelo.get(f["modelo"], []) if r.get("precio")]
        if not xs:
            return None
        ps = sorted(r["precio"] for r in xs)
        anios = sorted(r["anio"] for r in xs if r.get("anio"))
        return {"n": len(ps), "mediana": int(statistics.median(ps)), "min": ps[0], "max": ps[-1],
                "anios": f"{anios[0]}–{anios[-1]}" if anios and anios[0] != anios[-1] else (str(anios[0]) if anios else "")}

    def usado_txt(f):
        u = usado(f)
        if not u:
            return "sin avisos"
        rango = f" ({fmt(u['min'])}–{fmt(u['max'])})" if u["n"] > 1 else ""
        return f"{fmt(u['mediana'])}{rango} · {u['n']} aviso{'s' if u['n'] > 1 else ''}{' · ' + u['anios'] if u['anios'] else ''}"

    def ahorro_txt(f):
        u, p = usado(f), precio_lista(f)
        return f"{round((u['mediana'] - p) / p * 100):+d}% vs nuevo" if u and p else ""

    def foto(f, clase="mini"):
        src = f.get("foto")
        if not src:  # sin foto de referencia: la del aviso de usado más reciente
            xs = sorted((r for r in por_modelo.get(f["modelo"], []) if r.get("img")), key=lambda r: -(r.get("anio") or 0))
            src = xs[0]["img"] if xs else None
        if not src:
            return ""
        return (f'<img class="{clase}" src="{e(src)}" loading="lazy" referrerpolicy="no-referrer" '
                f'alt="{e(f["modelo"])}" title="{e(f.get("foto_fuente") or "Foto de un aviso de usado")}" onerror="this.remove()">')

    cols = [("Nuevo desde", lambda f: fmt(precio_lista(f))), ("Usado (mediana)", usado_txt), ("Tipo", lambda f: f.get("tipo")),
            ("Autonomía", lambda f: f.get("autonomia_txt") or "—"),
            ("Consumo", lambda f: f.get("consumo") or "—"), ("Potencia", lambda f: f"{f['potencia_hp']} hp" if f.get("potencia_hp") else "—"),
            ("Largo", lambda f: f"{f['largo_mm']:,} mm".replace(",", ".") if f.get("largo_mm") else "—"),
            ("Baúl", lambda f: f"{f['baul_l']} l" if f.get("baul_l") else "—"), ("Airbags", lambda f: f.get("airbags") or "—"),
            ("ADAS", lambda f: f.get("adas_txt") or ("sí" if f.get("adas") else "no" if f.get("adas") is False else "—")),
            ("NCAP", lambda f: f.get("ncap") or "—"), ("Garantía", lambda f: f.get("garantia") or "—"),
            ("Carga DC", lambda f: f"{f['carga_dc_kw']} kW" if f.get("carga_dc_kw") else "—")]
    th = "".join(f"<th>{c}</th>" for c, _ in cols)
    fila_ref = ""
    if ref.get("nombre"):
        fila_ref = (f'<tr class="ref"><td><b>Tu carro</b><br>{e(ref["descripcion"])}</td><td>—</td>'
                    + "".join(f"<td>{e(fn(ref))}</td>" for _, fn in cols) + "</tr>")
    tipo_de = {f["modelo"]: f.get("tipo") or "" for f in fichas}
    attrs_modelo = lambda f: f'data-tipo="{e(f.get("tipo") or "")}" data-p="{precio_lista(f) or 0}"'
    filas = "".join(
        f'<tr {attrs_modelo(f)}><td>{foto(f)}<b>{e(f["modelo"])}</b>{"<br><small>" + e(f["notas"]) + "</small>" if f.get("notas") else ""}'
        f'{"<br><small class=warn>No se vende nuevo en Colombia</small>" if f.get("vendido_nuevo_co") is False else ""}</td>'
        f'<td>{f["puntaje_modelo"]}</td>' + "".join(f"<td>{e(fn(f))}</td>" for _, fn in cols) + "</tr>" for f in fichas)

    def versiones(f):
        return "".join(f'<li>{e(v["version"])}: <b>{fmt(v.get("precio_cop"))}</b> <small>({e(v.get("precio_fuente"))}, {e(v.get("precio_fecha"))})</small></li>'
                       for v in f.get("versiones") or [])

    def contactos(f):
        out = []
        for c in f.get("concesionarios_mde") or []:
            b = boton_wa(c.get("whatsapp"), mensaje(cfg, f["modelo"]), "WhatsApp · " + c['nombre'].split(' (')[0])
            out.append(f'<div class="cn">{b or ""}<span>{e(c["nombre"])} · {e(c.get("contacto") or "")}'
                       f'{" · " + e(c["verificado"]) if c.get("verificado") else ""}'
                       f'{" · <a href=" + chr(34) + e(c["fuente"]) + chr(34) + " target=_blank rel=noopener>fuente</a>" if c.get("fuente") else ""}</span></div>')
        return "".join(out) or "<p class=muted>Sin contacto verificado en Medellín: usa la web de la marca.</p>"

    tarjetas_modelo = "".join(
        f'<article {attrs_modelo(f)}>{foto(f, "grande")}<h3>{e(f["modelo"])} <small>{e(f.get("tipo") or "")} · puntaje {f["puntaje_modelo"]}</small></h3>'
        f'<div class="precios"><div><span>Nuevo desde</span><b>{fmt(precio_lista(f))}</b></div>'
        f'<div><span>Usado (mediana)</span><b>{usado_txt(f).split(" (")[0].split(" · ")[0]}</b><small>{e(" · ".join(x for x in [usado_txt(f).split(" · ", 1)[1] if " · " in usado_txt(f) else "", ahorro_txt(f)] if x))}</small></div></div>'
        f'<ul class="vs">{versiones(f)}</ul>{"<p class=muted>" + " · ".join(e(x) for x in f["porque"]) + "</p>" if f.get("porque") else ""}'
        f'{contactos(f)}<details><summary>Mensaje</summary><pre>{e(mensaje(cfg, f["modelo"]))}</pre></details>'
        f'{"<a class=ver href=" + chr(34) + e(f["web"]) + chr(34) + " target=_blank rel=noopener>Web de la marca</a>" if f.get("web") else ""}</article>'
        for f in fichas)

    def tarjeta(r):
        chips = [f"{r['anio']}", f"{r['km']:,} km".replace(",", ".") if r["km"] is not None else "km s/d", r["combustible"], r["caja"],
                 f"{r['ciudad']}", r["vende"] + (f" · {r['empresa']}" if r["empresa"] else "")]
        vs = f"{'+' if r['vs_nuevo'] > 0 else ''}{r['vs_nuevo']}% vs nuevo" if r.get("vs_nuevo") is not None else ""
        datos = dict(m=r["modelo"], tipo=tipo_de.get(r["modelo"], ""), p=r["precio"], km=r["km"] if r["km"] is not None else "",
                     anio=r["anio"] or 0, caja=r["caja"], vende=r["vende"], ciudad=r["ciudad"],
                     ant=int(a.norm(r["depto"]) == "antioquia"), n=int(r["nuevo"]), b=int(bool(r.get("bajo"))),
                     vs=r["vs_nuevo"] if r.get("vs_nuevo") is not None else "", pub=r["publicado"], pts=r["puntaje"],
                     txt=a.norm(f'{r["titulo"]} {r["version"]} {r["ciudad"]} {r["resumen"]}'))
        return (f'<article {" ".join(f"data-{k}={chr(34)}{e(v)}{chr(34)}" for k, v in datos.items())}>'
                f'<a class="foto" href="{e(r["url"])}" target="_blank" rel="noopener">{"<img src=" + chr(34) + e(r["img"]) + chr(34) + " loading=lazy alt=>" if r["img"] else ""}'
                f'{"<span class=nv>Nuevo</span>" if r["nuevo"] else ""}</a><div class="cu">'
                f'<div class="pr"><b>{fmt(r["precio"])}</b> <span>{e(vs)}</span>{" <span class=baja>bajó</span>" if r.get("bajo") else ""}</div>'
                f'<div class="ub">{e(r["modelo"])} · {e(r["titulo"])} {e(r["version"])}</div>'
                f'<div class="ch">{"".join(f"<i>{e(c)}</i>" for c in chips if c)}</div>'
                f'<div class="muted">{e(r["resumen"][:160])}</div>'
                f'<div class="pie"><span>publicado {e(r["publicado"])}</span><span>puntaje {r["puntaje"]}</span></div>'
                f'<a class="btn" href="{e(r["url"])}" target="_blank" rel="noopener">Ver aviso y contactar</a>'
                f'<details><summary>Mensaje</summary><pre>{e(mensaje(cfg, r["modelo"], aviso=r))}</pre>'
                f'<button class="btn cp" data-msg="{e(mensaje(cfg, r["modelo"], aviso=r))}">Copiar mensaje</button></details></div></article>')

    usados = sorted(d["avisos"], key=lambda r: -r["puntaje"])
    opciones = "".join(f'<option>{e(f["modelo"])}</option>' for f in fichas)
    op = lambda vals: "".join(f"<option>{e(v)}</option>" for v in vals)
    TIPOS = '<option value="">Todos</option><option value="BEV">Eléctrico</option><option value="HEV">Híbrido</option><option value="MHEV">Híbrido ligero</option><option value="PHEV">Híbrido enchufable</option><option value="REEV">Eléctrico de autonomía extendida</option><option value="GAS">Gasolina</option>'
    ciudades = op(sorted({r["ciudad"] for r in usados if r["ciudad"]}))
    cajas = op(sorted({r["caja"] for r in usados if r["caja"]}))
    anios = op(sorted({r["anio"] for r in usados if r["anio"]}, reverse=True))
    rt = d.get("retoma")
    retoma_html = ""
    if ref.get("nombre"):
        retoma_html = (f'<p><b>Tu carro:</b> {e(ref["descripcion"])}. '
                       + (f'En CarroYa hay {rt["n"]} avisos parecidos (año ± 1): mediana {fmt(rt["mediana"])} (entre {fmt(rt["p25"])} y {fmt(rt["p75"])}). '
                          f'Retoma estimada en concesionario: <b>~{fmt(rt["retoma_estimada"])}</b> (×{cfg["criterios"]["factor_retoma"]}; se confirma con el peritaje).'
                          if rt and rt.get("mediana") else f'No hay suficientes avisos para estimar la retoma ({(rt or {}).get("n", 0)}).') + "</p>")
    else:
        retoma_html = '<p class="warn">Falta tu carro en <code>carros.json</code> → <code>mi_carro</code>: sin él no hay comparación ni retoma.</p>'
    meta = d["meta"]
    pagina = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Comparador de carros</title>
<style>
:root{{--bg:#f6f5f2;--panel:#fff;--ink:#1d1d1b;--muted:#6b6a66;--line:#e4e2dc;--accent:#0f766e;--accent-ink:#fff;--new:#c2410c;--ok:#15803d;--warn:#b45309;--chip:#f0eee9;--wa:#15803d}}
@media (prefers-color-scheme: dark){{:root:not([data-theme="light"]){{--bg:#141413;--panel:#1f1f1d;--ink:#ecebe7;--muted:#a3a19b;--line:#33322f;--accent:#2dd4bf;--accent-ink:#0b1f1d;--new:#fb923c;--ok:#4ade80;--warn:#fbbf24;--chip:#2a2a27;--wa:#16a34a}}}}
:root[data-theme="dark"]{{--bg:#141413;--panel:#1f1f1d;--ink:#ecebe7;--muted:#a3a19b;--line:#33322f;--accent:#2dd4bf;--accent-ink:#0b1f1d;--new:#fb923c;--ok:#4ade80;--warn:#fbbf24;--chip:#2a2a27;--wa:#16a34a}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
header,main{{max-width:1280px;margin:0 auto;padding:16px}} h1{{font-size:22px;margin:8px 0 4px}} .sub,.muted{{color:var(--muted);font-size:13px}} .warn{{color:var(--warn)}}
.tabs{{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line)}} .tabs .in{{max-width:1280px;margin:0 auto;padding:10px 16px;display:flex;gap:8px;flex-wrap:wrap}}
.tabs button{{font:inherit;font-size:14px;border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:999px;padding:6px 14px;cursor:pointer}}
.tabs button[aria-selected="true"]{{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}} section[hidden]{{display:none}}
.tw{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:13px;background:var(--panel)}} th,td{{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}}
th{{position:sticky;top:0;background:var(--chip)}} tr.ref td{{background:var(--chip)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}}
article{{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden;display:flex;flex-direction:column;padding:0}}
#modelos article{{padding:12px;gap:6px}} h3{{margin:0;font-size:16px}} h3 small{{color:var(--muted);font-weight:400}}
.vs{{margin:0;padding-left:18px;font-size:13px}} img.mini{{width:96px;height:64px;object-fit:cover;border-radius:6px;display:block;margin-bottom:4px;background:var(--line)}} img.grande{{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;display:block;background:var(--line)}} .precios{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:6px 0}} .precios div{{display:flex;flex-direction:column;gap:1px;padding:6px 8px;border:1px solid var(--line);border-radius:8px}} .precios span{{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}} .precios b{{font-size:16px}} .precios small{{font-size:11px;color:var(--muted)}} .cn{{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}}
.foto{{position:relative;display:block;aspect-ratio:16/10;background:var(--chip)}} .foto img{{width:100%;height:100%;object-fit:cover;display:block}}
.nv{{position:absolute;top:8px;right:8px;background:var(--new);color:#fff;font-size:12px;border-radius:8px;padding:2px 8px}}
.cu{{padding:12px;display:flex;flex-direction:column;gap:6px;flex:1}} .pr b{{font-size:20px}} .pr span{{color:var(--muted);font-size:12px}} .baja{{color:var(--ok)!important}}
.ub{{font-weight:600}} .ch{{display:flex;flex-wrap:wrap;gap:5px}} .ch i{{font-style:normal;background:var(--chip);border-radius:6px;padding:2px 7px;font-size:12px}}
.pie{{display:flex;justify-content:space-between;color:var(--muted);font-size:12px;margin-top:auto}}
.btn{{font:inherit;font-size:13px;font-weight:600;border-radius:8px;padding:7px 12px;border:1px solid var(--line);background:var(--chip);color:var(--ink);cursor:pointer;text-decoration:none;display:inline-block;width:fit-content}}
.btn.wa{{background:var(--wa);border-color:var(--wa);color:#fff}} .ver{{color:var(--accent);font-size:13px;font-weight:600}}
details summary{{font-size:12px;color:var(--muted);cursor:pointer}} pre{{white-space:pre-wrap;font:12px/1.4 inherit;background:var(--chip);padding:8px;border-radius:6px}}
.fil{{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px;font-size:14px}} [hidden]{{display:none!important}} .fil input[type=number]{{width:80px}}
select,.fil input[type=number],.fil input[type=search]{{font:inherit;padding:5px 8px;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--ink)}}
</style></head><body>
<header><h1>Comparador de carros</h1>
<p class="sub">Corrida {e(meta["fecha"])} · {len(d["fichas"])} modelos · {len(usados)} avisos en CarroYa ({meta["nuevos"]} nuevos desde la corrida anterior). Precios de lista y fichas: <code>carros.json</code> (con fuente y fecha). Los botones de WhatsApp abren el chat con el mensaje escrito; el envío lo haces tú.</p>
{retoma_html}</header>
<nav class="tabs"><div class="in">
<button data-t="comparativa" aria-selected="true">Comparativa</button>
<button data-t="modelos" aria-selected="false">Precios y concesionarios</button>
<button data-t="usados" aria-selected="false">Avisos en CarroYa ({len(usados)})</button>
</div></nav>
<main>
<div class="fil" id="fmod"><label>Motor <select id="mt">{TIPOS}</select></label>
<label>Precio desde máx. <input id="mp" type="number" min="0" step="5" placeholder="millones"></label>
<span class="muted" id="mc"></span></div>
<section id="comparativa"><p class="sub">Ordenado por puntaje del modelo (carros.json → pesos_modelos): precio vs presupuesto, autonomía, baúl vs tu carro, airbags, ADAS, NCAP y tipo de motor.</p>
<div class="tw"><table><thead><tr><th>Modelo</th><th>Puntaje</th>{th}</tr></thead><tbody>{fila_ref}{filas}</tbody></table></div></section>
<section id="modelos" hidden><div class="grid">{tarjetas_modelo}</div></section>
<section id="usados" hidden><div class="fil" id="fus">
<label>Buscar <input id="q" type="search" placeholder="versión, color, techo…"></label>
<label>Modelo <select id="fm"><option value="">Todos</option>{opciones}</select></label>
<label>Motor <select id="ft">{TIPOS}</select></label>
<label>Precio <input id="pmin" type="number" min="0" step="5" placeholder="mín"> – <input id="pmax" type="number" min="0" step="5" placeholder="máx"> M</label>
<label>Km máx. <select id="fk"><option value="">Cualquiera</option><option value="5000">5.000 (casi nuevo)</option><option value="10000">10.000</option><option value="20000">20.000</option><option value="30000">30.000</option><option value="50000">50.000</option></select></label>
<label>Año desde <select id="fy"><option value="">Cualquiera</option>{anios}</select></label>
<label>Caja <select id="fc"><option value="">Todas</option>{cajas}</select></label>
<label>Vende <select id="fv"><option value="">Todos</option><option>Particular</option><option>Concesionario</option></select></label>
<label>Ciudad <select id="fci"><option value="">Todas</option><option value="__ant">Antioquia</option>{ciudades}</select></label>
<label>Vs. nuevo <select id="fd"><option value="">Cualquiera</option><option value="-10">10% o más barato</option><option value="-20">20% o más barato</option><option value="-30">30% o más barato</option></select></label>
<label><input type="checkbox" id="fn"> Nuevos desde la corrida anterior</label>
<label><input type="checkbox" id="fb"> Bajaron de precio</label>
<label>Ordenar <select id="fo"><option value="pts">Puntaje</option><option value="p">Precio ↑</option><option value="-p">Precio ↓</option><option value="km">Km ↑</option><option value="-anio">Año ↓</option><option value="vs">Más barato vs nuevo</option><option value="-pub">Más reciente</option></select></label>
<button class="btn" id="fx" type="button">Limpiar</button> <span class="muted" id="uc"></span></div>
<p class="muted">En CarroYa todos estos avisos son usados (incluidos los casi nuevos de pocos km). Los 0 km de concesionario están en "Precios y concesionarios".</p>
<div class="grid" id="lu">{"".join(tarjeta(r) for r in usados) or "<p class=muted>Sin avisos que cumplan los criterios.</p>"}</div></section>
</main>
<script>
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{{
  document.querySelectorAll('.tabs button').forEach(x=>x.setAttribute('aria-selected',x===b));
  document.querySelectorAll('main section').forEach(s=>s.hidden=s.id!==b.dataset.t);
  document.getElementById('fmod').hidden=b.dataset.t==='usados';}});
const $=id=>document.getElementById(id),M=1e6;
function filtrarModelos(){{const t=$('mt').value,p=+$('mp').value*M;let n=0,tot=0;
  document.querySelectorAll('#comparativa tbody tr:not(.ref),#modelos article').forEach(c=>{{
    c.hidden=(t&&c.dataset.tipo!==t)||(p&&+c.dataset.p>p);if(c.tagName==='TR'){{tot++;if(!c.hidden)n++;}}}});
  $('mc').textContent=n+' de '+tot+' modelos';}}
function filtrarUsados(){{const v=id=>$(id).value,q=v('q').trim().toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'');
  const pmin=+v('pmin')*M,pmax=+v('pmax')*M,k=+v('fk'),y=+v('fy'),d=v('fd'),ci=v('fci');
  const lu=$('lu'),cs=[...lu.querySelectorAll('article')];let n=0;
  cs.forEach(c=>{{const s=c.dataset;c.hidden=(v('fm')&&s.m!==v('fm'))||(v('ft')&&s.tipo!==v('ft'))||(pmin&&+s.p<pmin)||(pmax&&+s.p>pmax)
    ||(k&&(s.km===''||+s.km>k))||(y&&+s.anio<y)||(v('fc')&&s.caja!==v('fc'))||(v('fv')&&s.vende!==v('fv'))
    ||(ci==='__ant'&&s.ant!=='1')||(ci&&ci!=='__ant'&&s.ciudad!==ci)||(d&&(s.vs===''||+s.vs>+d))
    ||($('fn').checked&&s.n!=='1')||($('fb').checked&&s.b!=='1')||(q&&!(s.txt+' '+s.m.toLowerCase()).includes(q));if(!c.hidden)n++;}});
  const o=v('fo'),neg=o.startsWith('-'),key=o.replace('-',''),num=x=>x===''?Infinity:isNaN(+x)?x:+x;
  cs.sort((a,b)=>{{let x=num(a.dataset[key]),z=num(b.dataset[key]);if(key==='pts')[x,z]=[-x,-z];if(neg)[x,z]=[z,x];return x<z?-1:x>z?1:0;}}).forEach(c=>lu.appendChild(c));
  $('uc').textContent=n+' de '+cs.length+' avisos';}}
document.querySelectorAll('#fmod input,#fmod select').forEach(x=>x.oninput=filtrarModelos);
document.querySelectorAll('#fus input,#fus select').forEach(x=>x.oninput=filtrarUsados);
$('fx').onclick=()=>{{document.querySelectorAll('#fus input').forEach(x=>x.type==='checkbox'?x.checked=false:x.value='');
  document.querySelectorAll('#fus select').forEach(x=>x.selectedIndex=0);filtrarUsados();}};
filtrarModelos();filtrarUsados();
document.addEventListener('click',ev=>{{const b=ev.target.closest('.cp');if(!b)return;
  navigator.clipboard.writeText(b.dataset.msg).then(()=>{{const t=b.textContent;b.textContent='Copiado ✓';setTimeout(()=>b.textContent=t,1500);}});}});
</script></body></html>"""
    with open(SALIDA, "w", encoding="utf-8") as fh:
        fh.write(pagina)


# ---------------------------------------------------------------- main

def correr(cfg):
    vistos = a.cargar(VISTOS, {})
    hoy = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    ref = cfg["mi_carro"]
    fichas, avisos, errores, descartes = [], [], {}, {}
    por_modelo = {f["modelo"]: f for f in cfg["fichas"]}
    for m in cfg["modelos"]:
        f = dict(por_modelo.get(m["nombre"]) or {"modelo": m["nombre"], "notas": "Ficha pendiente en carros.json"})
        f["puntaje_modelo"], f["porque"] = puntaje_modelo(f, cfg, ref)
        fichas.append(f)
    ficha_de = {m["nombre"]: f for m, f in zip(cfg["modelos"], fichas)}

    def agregar(r, f):
        prev = vistos.get(r["id"])
        r["nuevo"] = prev is None
        r["bajo"] = bool(prev and r["precio"] < prev["precio"])
        vistos[r["id"]] = {"primer_visto": (prev or {}).get("primer_visto", hoy), "precio": r["precio"], "ultimo_visto": hoy}
        r["puntaje"] = puntaje_aviso(r, f, cfg)
        r.pop("texto")
        avisos.append(r)

    for m, f in zip(cfg["modelos"], fichas):
        try:
            crudos = bajar_modelo(m, cfg)
        except Exception as ex:
            errores[m["nombre"]] = f"{type(ex).__name__}: {str(ex)[:80]}"
            continue
        for x in crudos:
            r = normalizar(x, m)
            ok, motivo = cumple(r, m, cfg["criterios"])
            if not ok:
                descartes[motivo] = descartes.get(motivo, 0) + 1
                continue
            agregar(r, f)
        print(f"   {m['nombre']:<24} {len(crudos):>4} leídos · {sum(1 for r in avisos if r['modelo'] == m['nombre']):>3} sirven", flush=True)
    patrones = [m["patron"] for m in cfg["modelos"] if m.get("patron")]
    crit = cfg["criterios"]
    for clave, fu in FUENTES_OFICIALES.items():
        if not cfg["concesionarios"].get(clave, {}).get("activa", True):
            continue
        try:
            crudos = fu["fn"](cfg, patrones)
        except Exception as ex:
            errores[fu["nombre"]] = f"{type(ex).__name__}: {str(ex)[:80]}"
            continue
        n = 0
        for r in crudos:
            m = asignar_modelo(r, cfg["modelos"])
            if not m or not r["precio"] or not crit["precio_min"] <= r["precio"] <= crit["precio_max"] or (r["anio"] and r["anio"] < crit["anio_min"]):
                continue
            r["modelo"] = m["nombre"]
            agregar(r, ficha_de[m["nombre"]])
            n += 1
        print(f"   {fu['nombre']:<40} {len(crudos):>4} leídos · {n:>3} sirven", flush=True)
    try:
        rt = retoma(ref, cfg) if ref.get("nombre") else None
    except Exception as ex:
        rt, errores["retoma"] = None, f"{type(ex).__name__}"
    d = {"meta": {"fecha": hoy, "errores": errores, "descartes": descartes, "nuevos": sum(r["nuevo"] for r in avisos)},
         "fichas": fichas, "avisos": avisos, "retoma": rt}
    a.guardar(DATOS, d)
    a.guardar(VISTOS, vistos)
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--abrir", action="store_true")
    ap.add_argument("--regenerar", action="store_true", help="rearma el HTML con data/carros.json sin bajar nada")
    args = ap.parse_args()
    cfg = a.cargar(CONFIG, None)
    if args.regenerar:
        d = a.cargar(DATOS, None)
        for f in d["fichas"]:  # pesos y fichas pueden haber cambiado
            f.update(next((dict(x) for x in cfg["fichas"] if x["modelo"] == f["modelo"]), {}))
            f["puntaje_modelo"], f["porque"] = puntaje_modelo(f, cfg, cfg["mi_carro"])
    else:
        print("CarroYa…", flush=True)
        d = correr(cfg)
        print(f"{len(d['avisos'])} avisos · nuevos {d['meta']['nuevos']} · errores {d['meta']['errores'] or 'ninguno'}")
    escribir(d, cfg)
    print("→", SALIDA)
    if args.abrir:
        webbrowser.open("file://" + SALIDA.replace(os.sep, "/"))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()

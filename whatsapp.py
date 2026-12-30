"""Deja listas las conversaciones de WhatsApp para pedir cotización (el envío lo haces tú).

Toma los avisos de data/ultimo.json, elige a quién escribirle y arma reportes/whatsapp.html:
una tarjeta por número (si una inmobiliaria tiene varios avisos, van juntos en un solo mensaje)
con "Abrir chat" (WhatsApp Web, mensaje ya escrito) y "Copiar mensaje". Solo stdlib.

Selección, en este orden:
  1. --seguimiento archivo.json  (el que baja "Exportar seguimiento" del reporte): favoritos
     sin descartar ni estado avanzado. Si no se pasa, usa el más reciente de Descargas.
  2. favoritos de data/marcas.json
  3. los --top N mejor puntuados con WhatsApp (por defecto 15)

Los avisos elegidos que no traen número salen aparte, con su teléfono o el enlace al aviso.
Lo que ya quedó listo se anota en data/whatsapp_listos.json y no se repite en la siguiente
corrida (--repetir lo incluye otra vez). También deja reportes/seguimiento-contactados.json:
impórtalo en el reporte ("Importar seguimiento") para que esos avisos pasen a "Contactado".

Uso:  python -I whatsapp.py --abrir            (abre la página en Chrome)
      python -I whatsapp.py --top 30 --solo-nuevos
"""
import argparse
import datetime as dt
import glob
import html
import json
import os
import subprocess
import sys
import urllib.parse
import webbrowser

AQUI = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(AQUI, "data")
REPORTES = os.path.join(AQUI, "reportes")
MAX_AVISOS_POR_CHAT = 3  # el texto va en la URL; más que esto se vuelve inmanejable
SALTAR_ESTADOS = {"contactado", "respondio", "cotizacion", "visita", "visitado", "loquiero", "nova"}


def cargar(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def wa_num(n):
    s = "".join(c for c in str(n or "") if c.isdigit())
    return "57" + s if len(s) == 10 and s[0] == "3" else (s if len(s) >= 11 else "")


def fmt(n):
    return "$" + f"{round(n):,}".replace(",", ".") if n else "?"


def pregunta_extra(d, sf):
    """Mismas preguntas que `mensaje()` de plantilla_reporte.html."""
    q = []
    if d.get("admin") is None and sf.get("admin"):
        q.append(sf["admin"])
    if not d.get("estrato") and sf.get("estrato"):
        q.append(sf["estrato"])
    if not d.get("area") and sf.get("area"):
        q.append(sf["area"])
    feats = d.get("features") or []
    if "amoblado (negociable)" in feats and sf.get("amoblado"):
        q.append(sf["amoblado"])
    for f in ("parqueadero", "mascotas", "nevera", "lavadora", "unidad cerrada", "ascensor"):
        if f not in feats and sf.get(f):
            q.append(sf[f])
    return q


def mensaje(avisos, k):
    sf = k.get("si_falta", {})
    t = lambda s: str(s or "").replace("{mudanza}", k.get("mudanza") or "noviembre")
    preguntas = [t(x) for x in k.get("siempre", [])]
    for d in avisos:
        for p in pregunta_extra(d, sf):
            if p not in preguntas:
                preguntas.append(p)
    lineas = [t(k.get("saludo") or "Hola, me interesa este inmueble:")]
    for d in avisos:
        cod = str(d["id"]).split(":")[-1]
        area = f" · {round(d['area'])} m²" if d.get("area") else ""
        lineas += [f"{d.get('titulo') or d.get('barrio')} · {d.get('barrio') or d.get('zona')} · {fmt(d.get('total'))}{area}",
                   f"{d['fuente']} código {cod}", d["url"], ""]
    lineas += [t(k.get("pedido")), *["• " + p for p in preguntas], "", t(k.get("cierre"))]
    return "\n".join(lineas).strip()


def elegir(vigentes, nuevos, args):
    marcas = cargar(DATA + os.sep + "marcas.json", {})
    ruta = args.seguimiento
    if not ruta:
        descargas = glob.glob(os.path.join(os.path.expanduser("~"), "Downloads", "arriendos-seguimiento-*.json"))
        ruta = max(descargas, key=os.path.getmtime) if descargas else None
    seg = cargar(ruta, {}) if ruta else {}
    por_id = {d["id"]: d for d in vigentes}

    favs = [i for i, s in seg.items() if s.get("fav") and not s.get("desc") and s.get("estado", "") not in SALTAR_ESTADOS]
    origen = f"favoritos de {os.path.basename(ruta)}" if favs else ""
    if not favs:
        favs = [i for i in marcas.get("favoritos", []) if i not in marcas.get("descartados", [])]
        origen = "favoritos de data/marcas.json" if favs else ""
    if favs:
        elegidos = [por_id[i] for i in favs if i in por_id]
    else:
        ya = {i for i, s in seg.items() if s.get("desc") or s.get("estado", "") in SALTAR_ESTADOS}
        elegidos = [d for d in vigentes if d["id"] not in ya and (not args.solo_nuevos or d["id"] in nuevos)]
        origen = f"top {args.top} por puntaje" + (" (solo nuevos)" if args.solo_nuevos else "")
    if not favs:
        elegidos = sorted((d for d in elegidos if wa_num(d.get("whatsapp"))), key=lambda d: -d.get("puntaje", 0))[:args.top]
    return elegidos, origen, seg


def pagina(chats, sin_numero, origen, k):
    tarjetas = []
    for numero, avisos, texto in chats:
        url_web = f"https://web.whatsapp.com/send?phone={numero}&text={urllib.parse.quote(texto)}"
        filas = "".join(
            f'<li><a href="{html.escape(d["url"])}" target="_blank" rel="noopener">{html.escape(str(d.get("titulo") or d.get("barrio")))}</a>'
            f' · {html.escape(str(d.get("barrio") or d.get("zona")))} · {fmt(d.get("total"))}'
            f'{" · " + str(round(d["puntaje"])) + " pts" if d.get("puntaje") is not None else ""}</li>' for d in avisos)
        quien = html.escape(str(avisos[0].get("contacto") or "Sin nombre"))
        tarjetas.append(f"""<section class="chat"><h2>{quien} <small>+{numero}</small></h2><ul>{filas}</ul>
<details><summary>Ver mensaje</summary><pre>{html.escape(texto)}</pre></details>
<a class="btn wa" href="{html.escape(url_web)}" target="_blank" rel="noopener">Abrir chat</a>
<button class="btn" data-msg="{html.escape(texto)}">Copiar mensaje</button></section>""")
    aparte = "".join(
        f'<li><a href="{html.escape(d["url"])}" target="_blank" rel="noopener">{html.escape(str(d.get("titulo") or d.get("barrio")))}</a>'
        f' · {fmt(d.get("total"))} · {html.escape(str(d.get("contacto") or "sin nombre"))}'
        f'{" · tel " + html.escape(str(d["telefono"])) if d.get("telefono") else ""}</li>' for d in sin_numero)
    aparte = f'<section class="chat"><h2>Sin WhatsApp ({len(sin_numero)})</h2><p>Llama o usa el formulario del aviso.</p><ul>{aparte}</ul></section>' if sin_numero else ""
    return f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chats de WhatsApp para cotizar</title>
<style>:root{{color-scheme:light dark;--bg:#fff;--ink:#1b1b1b;--card:#f4f4f4;--wa:#1f8f4e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#16181a;--ink:#e8e8e8;--card:#22262a;--wa:#3ec174}}}}
body{{font:15px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--ink);max-width:760px;margin:0 auto;padding:16px}}
.chat{{background:var(--card);border-radius:10px;padding:12px 16px;margin:12px 0}}h2{{margin:0;font-size:17px}}small{{opacity:.6;font-weight:400}}
.btn{{display:inline-block;font:inherit;border:1px solid currentColor;border-radius:6px;padding:4px 12px;margin:6px 6px 0 0;background:none;color:inherit;cursor:pointer;text-decoration:none}}
.wa{{background:var(--wa);border-color:var(--wa);color:#fff}}pre{{white-space:pre-wrap;font:13px/1.4 inherit;margin:6px 0}}a{{color:inherit}}</style>
<h1>Chats de WhatsApp para cotizar</h1>
<p>{len(chats)} conversaciones · {html.escape(origen)}. "Abrir chat" usa WhatsApp Web en este Chrome con el mensaje ya escrito; el envío lo haces tú.</p>
{"".join(tarjetas)}
{aparte}
<script>document.addEventListener('click',async e=>{{const b=e.target.closest('[data-msg]');if(!b)return;
try{{await navigator.clipboard.writeText(b.dataset.msg);b.textContent='Copiado ✓'}}catch(_){{b.textContent='No se pudo copiar'}}
setTimeout(()=>b.textContent='Copiar mensaje',1800)}});</script></html>"""


def abrir_en_chrome(ruta):
    uri = "file:///" + ruta.replace("\\", "/")
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LocalAppData")):
        exe = base and os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
        if exe and os.path.exists(exe):
            subprocess.Popen([exe, uri])
            return
    webbrowser.open(uri)  # sin Chrome en las rutas conocidas: navegador por defecto


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seguimiento", help="JSON de 'Exportar seguimiento' del reporte")
    ap.add_argument("--top", type=int, default=15, help="cuántos si no hay favoritos (15)")
    ap.add_argument("--solo-nuevos", action="store_true", help="sin favoritos: solo avisos nuevos")
    ap.add_argument("--repetir", action="store_true", help="incluir avisos que ya quedaron listos en corridas anteriores")
    ap.add_argument("--abrir", action="store_true", help="abrir la página en Chrome al terminar")
    args = ap.parse_args()

    ultimo = cargar(os.path.join(DATA, "ultimo.json"), None)
    if not ultimo:
        print("No hay data/ultimo.json: corre primero `python -I arriendos.py`.")
        return 1
    elegidos, origen, seg = elegir(ultimo["vigentes"], set(ultimo.get("nuevos", [])), args)
    ruta_listos = os.path.join(DATA, "whatsapp_listos.json")
    listos = cargar(ruta_listos, {})
    if not args.repetir:
        ya = len(elegidos)
        elegidos = [d for d in elegidos if d["id"] not in listos]
        if ya != len(elegidos):
            print(f"{ya - len(elegidos)} avisos ya quedaron listos antes (--repetir para incluirlos).")
    sin_numero = [d for d in elegidos if not wa_num(d.get("whatsapp"))]
    elegidos = [d for d in elegidos if wa_num(d.get("whatsapp"))]
    if not elegidos and not sin_numero:
        print("No hay avisos nuevos para escribir. Marca favoritos en el reporte, sube --top o usa --repetir.")
        return 1

    # el mensaje sale de config.json (si se cambia la fecha o el texto, no hay que esperar otra corrida)
    try:
        with open(os.path.join(AQUI, "config.json"), encoding="utf-8") as f:
            k = json.load(f).get("contacto") or {}
    except (OSError, ValueError):
        k = {}
    k = k or ultimo["meta"].get("contacto", {})
    por_numero = {}
    for d in elegidos:
        por_numero.setdefault(wa_num(d["whatsapp"]), []).append(d)
    chats = [(n, a[:MAX_AVISOS_POR_CHAT], mensaje(a[:MAX_AVISOS_POR_CHAT], k)) for n, a in por_numero.items()]
    incluidos = [d for _, avisos, _ in chats for d in avisos]  # los que pasan del tope quedan para la próxima

    os.makedirs(REPORTES, exist_ok=True)
    ruta = os.path.join(REPORTES, "whatsapp.html")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(pagina(chats, sin_numero, origen, k))
    ahora = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
    for d in incluidos:
        listos[d["id"]] = ahora
    # mismo formato que "Exportar seguimiento": al importarlo no se pierden favoritos ni notas ya marcados
    contactados = {d["id"]: dict(seg.get(d["id"], {}), estado="contactado", t=ahora, url=d["url"], barrio=d.get("barrio"),
                                 total=d.get("total")) for d in incluidos}
    with open(ruta_listos, "w", encoding="utf-8") as f:
        json.dump(listos, f, ensure_ascii=False, indent=1)
    with open(os.path.join(REPORTES, "seguimiento-contactados.json"), "w", encoding="utf-8") as f:
        json.dump(contactados, f, ensure_ascii=False, indent=1)
    print(f"{len(chats)} chats ({len(incluidos)} avisos, {origen}) -> {ruta}")
    if sin_numero:
        print(f"{len(sin_numero)} sin WhatsApp (en la página, al final):")
        for d in sin_numero:
            print(f"  - {d.get('contacto') or 'sin nombre'} · {fmt(d.get('total'))} · {d.get('telefono') or d['url']}")
    if args.abrir:
        abrir_en_chrome(ruta)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

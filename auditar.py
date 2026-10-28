"""Auditoría de data/ultimo.json: coherencia de los datos y muestra en vivo contra el aviso publicado.

Uso:
    python -I auditar.py              # coherencia + 3 avisos por fuente en vivo
    python -I auditar.py --vivo 0     # solo coherencia
    python -I auditar.py --todos      # revisa en vivo TODOS los vigentes (un hilo por fuente) → data/validacion.json
    python -I auditar.py --todos --min-estrellas 3   # solo los de 3★ o más
"""
import argparse
import collections
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # con -I no se agrega solo
import arriendos as a  # noqa: E402


def problemas(r, cfg):
    p = []
    c, adm, tot, area = r["canon"], r["admin"], r["total"], r["area"]
    if c and adm and tot and abs(tot - (c + adm)) > 1000 and tot != c:
        p.append(f"total {tot:,} ≠ canon {c:,} + admin {adm:,}")
    if c and adm and adm > 0.6 * c:
        p.append(f"admin {adm:,} > 60% del canon")
    if adm is None and r["admin_nota"] in ("", "admin no informada") and r["fuente"] == "metrocuadrado":
        p.append("admin sin dato (el tope con admin puede quedar corto)")
    if area and (area < 15 or area > 400):
        p.append(f"área rara: {area}")
    if area and tot and not (8000 <= tot / area <= 120000):
        p.append(f"precio/m² raro: {tot / area:,.0f}")
    if r["estrato"] is not None and not 1 <= r["estrato"] <= 6:
        p.append(f"estrato inválido: {r['estrato']}")
    if r["tipo"] == "apartaestudio" and (r["habs"] or 0) >= 2:
        p.append(f"apartaestudio con {r['habs']} habitaciones")
    if r["tipo"] == "casa" and area and area > 150 and tot and tot < 1200000:
        p.append("casa grande muy barata (¿habitación o local?)")
    f = set(r["features"])
    for pos, neg in (("parqueadero", "sin parqueadero"), ("mascotas", "no admite mascotas")):
        if pos in f and neg in f:
            p.append(f"contradice: {pos} y {neg}")
    if re.search(r"amoblad|amueblad", a.norm(r["titulo"])) and not re.search(r"sin amoblar|no amoblad", a.norm(r["titulo"])):
        p.append("título dice amoblado")
    if re.search(r"habitaci[oó]n\b|cuarto\b|local\b|oficina|bodega|consultorio", a.norm(r["titulo"])):
        p.append("título sugiere que no es vivienda completa")
    d = r.get("dist_km")
    if d is not None and r["zona"] == "San Diego" and d > 6:
        p.append(f"San Diego a {d} km de la referencia (¿zona mal asignada?)")
    if d is not None and d > 12:
        p.append(f"muy lejos: {d} km")
    return p


def duplicados(vs):
    grupos = collections.defaultdict(list)
    for r in vs:
        if r["total"] and r["area"]:
            grupos[(a.norm(r["barrio"])[:10], round(r["area"]), r["total"])].append(r)
    return [g for g in grupos.values() if len({x["fuente"] for x in g}) > 1 or len(g) > 1]


def vivo(r):
    try:
        h = a.http_get(r["url"], intentos=1, encoding="latin-1" if r["fuente"] == "espaciourbano" else None)
    except Exception as e:
        return f"no abre ({type(e).__name__}: {str(e)[:60]})"
    plano = re.sub(r"\D", "", h)
    canon = str(r["canon"] or "")
    # albertoalvarez trae "no está disponible" en la plantilla aunque el aviso esté activo: ahí solo cuenta el precio
    if r["fuente"] != "albertoalvarez" and re.search(r"inmueble no encontrado|ya fue arrendado|p[aá]gina no encontrada|ya no est[aá] disponible", h, re.I):
        return "el portal dice que ya no está disponible"
    # uribienes y lasvegas (Domus) pintan la ficha con JS: el precio no viene en el HTML, solo se prueba que abra
    if r["fuente"] in ("uribienes", "lasvegas"):
        return None
    if canon and canon not in plano and str(r["total"] or "") not in plano:
        return f"no encontré el precio {r['canon']:,} en la página"
    return None


def estado_vivo(r):
    """ok / caido (el portal lo bajó) / dudoso (abre pero algo no cuadra, o falló la red)."""
    try:
        res = vivo(r)
    except Exception as e:
        res = f"error ({type(e).__name__})"
    if res is None:
        return "ok", ""
    if "ya no está disponible" in res or re.search(r"HTTP Error (404|410)", res):
        return "caido", res
    return "dudoso", res


def validar_todos(vs, min_estrellas=0):
    """Revisa cada aviso contra el portal. Un hilo por fuente: cada sitio sigue recibiendo una petición a la vez."""
    ruta = os.path.join(a.DATA, "validacion.json")
    previo = a.cargar(ruta, {})
    hoy = time.strftime("%Y-%m-%d %H:%M")
    objetivo = [r for r in vs if (r.get("estrellas") or 0) >= min_estrellas]
    por_fuente = collections.defaultdict(list)
    for r in objetivo:
        por_fuente[r["fuente"]].append(r)
    res, lock = {}, threading.Lock()
    print(f"Validando {len(objetivo)} avisos en {len(por_fuente)} fuentes…", flush=True)

    def correr(fu, rs):
        for i, r in enumerate(rs, 1):
            est, motivo = estado_vivo(r)
            with lock:
                res[r["id"]] = {"fecha": hoy, "estado": est, "motivo": motivo}
            if i % 50 == 0:
                print(f"   {fu}: {i}/{len(rs)}", flush=True)
    hs = [threading.Thread(target=correr, args=(fu, rs), daemon=True) for fu, rs in por_fuente.items()]
    for h in hs:
        h.start()
    for h in hs:
        h.join()
    previo.update(res)
    vig = {r["id"] for r in vs}
    previo = {k: v for k, v in previo.items() if k in vig}  # solo lo que sigue vigente
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(previo, f, ensure_ascii=False, indent=1)
    c = collections.Counter(v["estado"] for v in res.values())
    print(f"\n== Validación: {dict(c)} → {ruta}")
    for fu in sorted(por_fuente):
        cf = collections.Counter(res[r["id"]]["estado"] for r in por_fuente[fu])
        print(f"   {fu:<22} ok {cf['ok']:>4} · caídos {cf['caido']:>4} · dudosos {cf['dudoso']:>4}")
    motivos = collections.Counter(re.sub(r"[\d.,]+", "#", v["motivo"]) for v in res.values() if v["estado"] == "dudoso")
    for k, n in motivos.most_common(8):
        print(f"   {n:>4}  {k}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vivo", type=int, default=3, help="avisos por fuente para revisar en vivo")
    ap.add_argument("--todos", action="store_true", help="validar en vivo todos los vigentes → data/validacion.json")
    ap.add_argument("--min-estrellas", type=int, default=0, help="con --todos: solo avisos con al menos estas estrellas")
    args = ap.parse_args()
    cfg = a.cargar_config()
    u = json.load(open(os.path.join(a.DATA, "ultimo.json"), encoding="utf-8"))
    vs = u["vigentes"]
    print(f"Corrida {u['meta']['fecha']}: {len(vs)} vigentes\n")
    if args.todos:
        return validar_todos(vs, args.min_estrellas)

    print("== Cobertura por fuente")
    print(f"{'fuente':<15}{'n':>5}{'admin':>7}{'estrato':>8}{'área':>6}{'coords':>7}{'WA':>6}{'WA aviso':>9}")
    for fu in sorted({r['fuente'] for r in vs}):
        rs = [r for r in vs if r["fuente"] == fu]
        pct = lambda f: f"{100 * sum(1 for r in rs if f(r)) // len(rs)}%"
        print(f"{fu:<15}{len(rs):>5}{pct(lambda r: r['admin'] is not None):>7}{pct(lambda r: r['estrato']):>8}"
              f"{pct(lambda r: r['area']):>6}{pct(lambda r: r['lat']):>7}{pct(lambda r: r.get('whatsapp')):>6}"
              f"{pct(lambda r: r.get('whatsapp') and r.get('wa_origen') != 'inmobiliaria'):>9}")

    print("\n== Problemas de coherencia")
    conteo, ejemplos = collections.Counter(), collections.defaultdict(list)
    for r in vs:
        for p in problemas(r, cfg):
            k = re.sub(r"[\d.,]+", "#", p)
            conteo[k] += 1
            if len(ejemplos[k]) < 3:
                ejemplos[k].append(f"{p} → {r['url']}")
    for k, n in conteo.most_common():
        print(f"{n:>4}  {k}")
        for e in ejemplos[k]:
            print(f"        {e}")

    dups = duplicados(vs)
    print(f"\n== Posibles duplicados sin unir: {len(dups)} grupos")
    for g in dups[:8]:
        print("   ", " | ".join(f"{x['fuente']} {x['url']}" for x in g))

    if args.vivo:
        print(f"\n== En vivo ({args.vivo} por fuente, al azar)")
        random.seed(7)
        malos = 0
        for fu in sorted({r['fuente'] for r in vs}):
            rs = [r for r in vs if r["fuente"] == fu]
            for r in random.sample(rs, min(args.vivo, len(rs))):
                res = vivo(r)
                malos += bool(res)
                print(f"   {'✗' if res else '✓'} {fu:<14} {r['total'] or 0:>10,}  {res or 'precio coincide'}  {r['url']}")
        print(f"   {malos} con diferencias")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()

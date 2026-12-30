"""Arma avisos.json y meta.json para la página desde data/ultimo.json, validacion.json, marcas.json y config."""
import json, collections, ast, os, time
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"
OUT = os.path.dirname(os.path.abspath(__file__)) + "/dist/"
os.makedirs(OUT, exist_ok=True)
def _load(f, opc=False):
    for i in range(4):  # el scraper puede estar reescribiendo el archivo
        try: return json.load(open(SK + f, encoding='utf-8'))
        except FileNotFoundError:
            if opc: return {}
            raise
        except ValueError: time.sleep(5)
    raise SystemExit('no se pudo leer ' + f)
d = _load('data/ultimo.json')
wav = _load('data/whatsapp_validado.json', True)
vistos = _load('data/vistos.json', True).get('avisos') or {}
val = json.load(open(SK + 'data/validacion.json', encoding='utf-8'))
mar = json.load(open(SK + 'data/marcas.json', encoding='utf-8'))
cfg = json.load(open(SK + 'config.json', encoding='utf-8'))
nuevos = set(d['nuevos']); desc = set(mar['descartados']); fav = set(mar['favoritos'])

def L(f):
    if isinstance(f, list): return f
    try: return ast.literal_eval(f) if f else []
    except Exception: return []

def P(f):
    if isinstance(f, dict): return f
    try: return ast.literal_eval(f) if f else None
    except Exception: return None


import unicodedata, re as _re
FUENTE_INM = {'prointegral': 'Prointegral', 'escala': 'Escala Inmobiliaria', 'santafe': 'Arrendamientos Santa Fe', 'albertoalvarez': 'Alberto Álvarez',
              'arrendamientosenvigado': 'Arrendamientos Envigado', 'bemsa': 'Bemsa', 'duquegiraldo': 'Duque Giraldo', 'abaco': 'Ábaco Arrendamientos',
              'uribienes': 'Uribienes', 'cabal': 'Cabal Inmobiliaria', 'garantia': 'Garantía Inmobiliaria', 'lasvegas': 'Arrendamientos Las Vegas',
              'colonia': 'Colonia Inmobiliaria', 'coloniaco': 'Colonia Inmobiliaria', 'houm': 'Houm', 'spa_domus': 'Domus'}
ALIAS = {'alberto alvarez arriendos': 'alberto alvarez', 'alnago': 'arrendamientos alnago', 'abaco': 'abaco arrendamientos'}
def _k(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = _re.sub(r'[^a-z0-9 ]+', ' ', s)
    s = _re.sub(r'(?<![a-z])(?:s ?a ?s|s ?a|ltda|y cia|cia)(?![a-z])', ' ', s)
    s = _re.sub(r'\s+', ' ', s).strip()
    return ALIAS.get(s, s)
def anunciante(r):
    ct = (r.get('contacto') or '').split(' · ')[0].replace(' ', ' ').strip()
    if not ct or ct.lower() in ('inmobiliaria',):
        ct = FUENTE_INM.get(r.get('fuente'), ct or '')
    if not ct:
        return None, None
    if ct.lower() == 'persona natural':
        return 'persona natural', 'Persona natural (dueño directo)'
    return _k(ct), ct

# 14/12: características que el aviso menciona en título o resumen y el scraper no marcó (corridas viejas)
TXT_FT = {'unidad cerrada': r'unidad cerrada|conjunto cerrado|unidad residencial|conjunto residencial|urbanizacion cerrada|en conjunto|dentro de(l)? (unidad|conjunto)|unidad con ',
          'portería 24h': r'porteria 24|vigilancia 24|porteria las 24|24 ?h(ora)?s', 'piscina': r'piscina', 'gimnasio': r'gimnasio|\bgym\b',
          'ascensor': r'ascensor', 'balcón': r'balcon|terraza', 'mascotas': r'mascota|pet ?friendly'}
NEG_FT = {'ascensor': r'sin ascensor|no tiene ascensor', 'mascotas': r'no (se )?(permite|acepta|admite)n? mascotas|sin mascotas|no mascotas'}
def _n(s): return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
def ft_texto(r, ft):
    t = _n((r.get('titulo') or '') + ' ' + (r.get('resumen') or ''))
    for f, rx in TXT_FT.items():
        if f not in ft and _re.search(rx, t) and not (f in NEG_FT and _re.search(NEG_FT[f], t)):
            ft = ft + [f]
    return ft

# 24/12: en ciencuadras el precio del portal ya trae la admin, pero arriendos.py la vuelve a sumar (canon 2.563.940 con admin
# 313.940 = 2.250.000 + admin; en 35 de 37 avisos canon - admin da un valor redondo). Se corrige solo lo que se muestra.
# Si se arregla en arriendos.py, borrar esta función (o dejar allá admin_nota vacía) para no restar dos veces.
def corregir_ciencuadras(r):
    c, a, T = r.get('canon'), r.get('admin'), r.get('total')
    if r.get('fuente') != 'ciencuadras' or not a or not c or T != c + a or 'incluida' not in (r.get('admin_nota') or ''): return
    ph = r.get('precio_hist') or []
    if ph and ph[-1][1] == T: r['precio_hist'] = [[f, v - a if v else v] for f, v in ph]
    r['total'], r['canon'] = c, c - a
def admin_relleno(r):  # admin de 1, 100 o 10.000 pesos: relleno del anunciante, no un dato
    a = r.get('admin')
    if a and a <= 12000 and r.get('fuente') != 'airbnb':
        r['admin'] = None
        if 'inclu' not in (r.get('admin_nota') or ''): r['admin_nota'] = 'admin no informada'
        if r.get('canon'):
            ph = r.get('precio_hist') or []
            if ph and ph[-1][1] == r.get('total'): r['precio_hist'] = ph[:-1] + [[ph[-1][0], r['canon']]]
            r['total'] = r['canon']
def revisar(r):
    """Qué cifra del aviso parece mal digitada (se avisa en la tarjeta; no se descarta)."""
    if r.get('fuente') == 'airbnb': return None
    c, a, T, m = r.get('canon') or 0, r.get('admin') or 0, r.get('total') or 0, r.get('area') or 0
    if T and (T < 500000 or len(set(str(c))) == 1): return 'precio'
    if m > 350 or (m >= 200 and T / m < 13500): return 'área'
    if m and T / m < 10000: return 'precio o área'
    if a > c * .6: return 'administración'
    return None
def baja(r):
    """(precio anterior, fecha) si el último cambio fue una baja de 1 % o más (Airbnb se mueve unos pesos en cada corrida)."""
    ph = r.get('precio_hist') or []
    if len(ph) < 2 or not ph[-1][1] or not ph[-2][1] or ph[-1][1] > ph[-2][1] * .99: return None, None
    return ph[-2][1], ph[-1][0]
for r in d['vigentes']:
    corregir_ciencuadras(r); admin_relleno(r)

a_pie = cfg['preferencias']['referencia'].get('a_pie_km') or 1.2
names = {}
vigmap = {r['id']: r for r in d['vigentes']}
perf, pidx, rows = [], {}, []
for r in d['vigentes']:
    st = val.get(r['id'], {}).get('estado')
    if r['id'] in desc or st == 'caido': continue
    if (r.get('estrellas') or 0) < 3 and r['id'] not in fav: continue
    bajo, bajo_f = baja(r)
    p = r.get('punto') or [r.get('lat'), r.get('lon')]
    pf = P(r.get('perfil')); pi = None
    if pf:
        k = json.dumps({x: pf.get(x) for x in ['funcion', 'vida', 'ojo', 'acceso', 'extra_am', 'extra_pm', 'cruza_rio']}, ensure_ascii=False, sort_keys=True)
        if k not in pidx: pidx[k] = len(perf); perf.append(json.loads(k))
        pi = pidx[k]
    x = {'id': r['id'], 'f': r['fuente'], 'u': r['url'], 't': r.get('titulo'), 'ti': r.get('tipo'), 'z': r.get('zona'), 'b': r.get('barrio'),
         'c': r.get('canon'), 'a': r.get('admin'), 'T': r.get('total'), 'm2': r.get('area'), 'h': r.get('habs'), 'bn': r.get('banos') if (r.get('banos') or 0) <= 8 else None, 'pq': r.get('parqueaderos'),
         'e': r.get('estrato'), 'am': r.get('amoblado'), 'ft': ft_texto(r, L(r.get('features'))), 'img': r.get('img'), 'mc': r.get('min_carro'), 'pa': r.get('min_pico_am') if r.get('min_pico_pm') else None, 'pp': r.get('min_pico_pm'),
         'mp': r.get('min_pie') if (r.get('dist_km') is not None and r['dist_km'] <= a_pie) else None, 'dk': r.get('dist_km'),
         'la': round(p[0], 5) if p and p[0] else None, 'lo': round(p[1], 5) if p and p[1] else None, 's': r.get('estrellas'), 'pt': r.get('puntaje'),
         'n': r['id'] in nuevos, 'pb': bajo, 'pbf': bajo_f, 'rv': revisar(r), 'pv': (r.get('primer_visto') or '')[:10], 'wa': r.get('whatsapp'), 'wo': r.get('wa_origen'), 'tel': r.get('telefono'), 'ct': r.get('contacto'),
         'v': st, 'vf': (val.get(r['id'], {}).get('fecha') or '')[:10] or None, 'wv': 1 if wav.get(r.get('whatsapp') or '', {}).get('ok') else None, 'fav': r['id'] in fav, 'nota': mar['notas'].get(r['id']), 'an': r.get('admin_nota'), 're': (r.get('resumen') or '')[:180],
         'ad': r.get('dist_aprox'), 'pi': pi, 'dir': r.get('direccion'), 'piso': r.get('piso'), 'arr': r.get('arrastrado'),
         'ten': [t if isinstance(t, str) else t.get('fuente', '') for t in (r.get('tambien_en') or [])][:4] or None}
    ak, an = anunciante(r)
    if ak:
        x['ak'] = ak
        names.setdefault(ak, collections.Counter())[an] += 1
    # el 0 vale en puntaje, minutos, km y admin (Airbnb: incluida); en habitaciones, baños y parqueaderos es "sin dato"
    rows.append({k: v for k, v in x.items() if v not in (None, '', [], False) or (v is not False and v == 0 and k in ('pt', 'mc', 'pa', 'pp', 'mp', 'dk', 'a'))})
def _pc(r):
    ph = r.get('precio_hist') or []
    return [ph[-2][1], ph[-1][1]] if len(ph) >= 2 and ph[-1][1] and ph[-2][1] and ph[-1][1] != ph[-2][1] else None
marked = [i for i in dict.fromkeys(list(fav) + [i for i in mar['notas'] if i not in desc]) if i not in desc]
vl = []
for i in marked:
    r = vigmap.get(i) or {}; v = val.get(i, {})
    o = r or vistos.get(i) or {}  # si ya no está vigente, el enlace y el barrio salen de la última vez que se vio
    e = {'id': i, 'u': o.get('url'), 't': (r.get('titulo') or r.get('barrio')) if r else ' · '.join(filter(None, [o.get('barrio'), o.get('zona')])) or None, 'T': o.get('total'), 'v': v.get('estado'), 'vf': (v.get('fecha') or '')[:10] or None,
         'mo': (v.get('motivo') or '')[:80], 'wa': r.get('whatsapp'), 'wv': 1 if wav.get(r.get('whatsapp') or '', {}).get('ok') else None,
         'nota': mar['notas'].get(i), 'pc': _pc(r) if r else None, 'fuera': None if r else 1, 'fav': i in fav}
    vl.append({k: x for k, x in e.items() if x not in (None, '', [], False)})
def _disp(c):
    n = c.most_common(1)[0][0]
    n = _re.sub(r'(?i)[ ,]+(s\.? ?a\.? ?s\.?|s\.? ?a\.?|ltda\.?)$', '', n).strip()
    return n.title() if n.isupper() and len(n) > 4 else n
anun_nombres = {k: _disp(c) for k, c in names.items()}
txt = ('[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False, separators=(',', ':')) for x in rows) + '\n]').replace('\ufffd', '')
open(OUT + 'avisos.json', 'w', encoding='utf-8').write(txt)
m = d['meta']; ref = cfg['preferencias']['referencia']; ct = cfg['contacto']; pr = cfg['preferencias']
meta = {'fecha': m['fecha'], 'anterior': m.get('ultima_corrida_anterior'), 'leidos': m['leidos'], 'vigentes': m['vigentes'], 'nuevos': m['nuevos'], 'bajas': m['bajas'],
        'incompletas': m.get('incompletas', []),
        'ref': {'nombre': ref['nombre'], 'lat': ref['lat'], 'lon': ref['lon'], 'a_pie_km': ref.get('a_pie_km'), 'cercania_km': ref.get('cercania_km')},
        'precio_max': cfg['criterios']['precio_max'], 'area_min': cfg['criterios']['area_min'], 'pref': pr.get('zonas_preferidas', []),
        'msg': {'mudanza': ct['mudanza'], 'saludo': ct['saludo'], 'pedido': ct['pedido'], 'siempre': ct['siempre'], 'cierre': ct['cierre'], 'si_falta': ct['si_falta']},
        'anunciantes': anun_nombres, 'validacion_fecha': max(v['fecha'] for v in val.values()), 'perfiles': perf, 'vl': vl}
open(OUT + 'meta.json', 'w', encoding='utf-8').write(json.dumps(meta, ensure_ascii=False).replace('\ufffd', ''))
sa, sm = os.path.getsize(OUT + 'avisos.json'), os.path.getsize(OUT + 'meta.json')
print('avisos', len(rows), dict(collections.Counter(x.get('s') for x in rows)), '| nuevos', sum(1 for x in rows if x.get('n')), 'bajaron', sum(1 for x in rows if x.get('pb')), 'por revisar', sum(1 for x in rows if x.get('rv')), 'arrastrados', sum(1 for x in rows if x.get('arr')))
print('validacion: ok', sum(1 for x in rows if x.get('v') == 'ok'), '| dudosos', sum(1 for v in val.values() if v.get('estado') == 'dudoso'), '| caidos (excluidos)', sum(1 for v in val.values() if v.get('estado') == 'caido'), '| marcados en vl', len(vl), '| wa validados', sum(1 for x in rows if x.get('wv')))
print('corrida', m['fecha'], '| leidos', m['leidos'], 'vigentes', m['vigentes'], 'nuevos', m['nuevos'], 'bajas', m['bajas'])
print('tamanos: avisos.json %d KB, meta.json %d KB' % (sa // 1024, sm // 1024))

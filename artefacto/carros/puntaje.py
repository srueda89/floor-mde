"""Une verif_BEV/verif_HYB (precios dic-2026) y puntúa cada versión 60-120M. Salida: candidatos.json"""
import json, os, re, statistics
AQ = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQ))
L = []
for f in ('verif_BEV.json', 'verif_HYB.json', 'nuevos_tradicionales.json', 'nuevos_otros.json'):  # los 2 últimos: 14-dic, híbridos de marcas tradicionales y chinas nuevas
    for m in json.load(open(os.path.join(AQ, f), encoding='utf-8')):
        m['_nuevo'] = m.get('_agregado', False); L.append(m)
EN = json.load(open(os.path.join(AQ, 'energia.json'), encoding='utf-8'))
TOPE, TOPE_MAX = 120e6, 135e6  # hasta 135M entran marcados como "sobre presupuesto"
usados = {}
try:
    for r in json.load(open(os.path.join(RAIZ, 'data', 'carros.json'), encoding='utf-8'))['avisos']:
        if r.get('precio') and r.get('estado') == 'Usado':
            usados.setdefault(r['modelo'], []).append(r['precio'])
except OSError:
    pass
ENTREGA = {  # disponibilidad 0-10 y motivo
    'Nissan Kicks e-POWER': (3, 'Preventa 2027, sin fecha de entrega'),
    'Toyota Yaris Cross HEV (brasilena) XEI/SEG': (2, 'Llega en el primer semestre de 2027'),
    'BYD Yuan Up DM-i': (5, 'La web oficial aún dice preventa'),
    'BYD Sealion 7': (7, 'Edición de 200 unidades'),
    'Leapmotor B10 REEV': (8, 'Precio de lanzamiento'),
    'Chery iCAR 03T REEV': (6, 'Entrega desde febrero de 2027'),
    'Geely Starray EM-R': (6, 'Preventa, unidades limitadas'),
    'Leapmotor C10 REEV': (6, 'Sin concesionario en Medellín confirmado'),
    'MG HS Hybrid+': (8, 'Concesionario en Medellín sin confirmar'),
    'BAIC X55 (hibrido de rango extendido no enchufable)': (6, 'Recién lanzado; concesionario en Medellín sin confirmar'),
    'Mazda 3 Sedán M Hybrid': (8, 'Mazda no publica precio: sale de avisos de concesionario'),
    'Mazda CX-30 M Hybrid': (8, 'Mazda no publica precio: sale de prensa'),
}
# ADAS por versión: 0 nada, 1.5 solo AEB, 2.5 AEB+ACC+carril, 3 completo (con punto ciego)
ADAS = {('Chery E5','Comfort'):0,('Chery E5','Luxury'):3,('MG S5','Comfort'):2.5,('MG S5','Deluxe'):3,
 ('Geely EX5','SE'):0,('Geely EX5','Pro'):0,('Geely EX5','Max'):3,('GWM Ora 5','Mid'):0,('GWM Ora 5','Top'):3,('GAC','Light'):0,('GAC','Élite'):0,('GAC','Premium'):3,
 ('MG4',''):0,('Changan','E-Max Ultra'):3,('Changan','E-Max'):2.5,('Kia EV2',''):2.5,('BYD Sealion',''):3,('Kia EV3',''):2.5,
 ('Geely EX2','Pro'):0,('Geely EX2','Max'):2.5,('BYD Dolphin',''):3,('Tesla',''):3,('Leapmotor',''):3,('Toyota Yaris HEV',''):2.5,
 ('Chery iCar',''):3,('Toyota Corolla',''):1.5,('BYD Yuan Up DM-i',''):3,('BYD Yuan Up','380 GS'):0,('BYD Yuan Up','380 LUX'):3,
 ('Suzuki Dzire',''):0,('Kia Niro','Zenith'):3,('Kia Niro',''):0,('Chery Tiggo 4',''):0,('BYD Seagull',''):0,('Kia Seltos',''):0,('Nissan Kicks',''):2.5,
 ('Haval',''):2,('Suzuki Swift',''):2.5,('Toyota Yaris Cross',''):3,('Chery Tiggo 7 PRO',''):0,('Renault Arkana',''):0.5,('Suzuki Fronx',''):0,
 ('Mazda CX-30','Touring'):0,('Mazda CX-30','Grand'):0.5,('Mazda 3','Touring'):0.5,('Mazda 3','Grand'):2,('Hyundai Kona',''):0,('Kia Stonic',''):0.5,
 ('Renault Duster',''):0.5,('Nissan Qashqai',''):3,('Peugeot 2008','Allure'):0,('Peugeot 2008','GT'):3,('Fiat 600',''):3,('Jeep Avenger','Altitude'):0,
 ('Jeep Avenger','Summit'):2,('Citroën C3 Aircross',''):1.5,('Citroën C3',''):0.5,('Suzuki S-Cross',''):2,('Suzuki Across',''):2,('Leapmotor C10',''):3,
 ('Chery Tiggo 7 CSH',''):3,('Chery iCAR 03T',''):3,('Geely Starray',''):3,('MG HS',''):3,('BAIC X55','X55 LV3'):0,('BAIC X55','X55 LV4'):3,
 ('Dongfeng Mage',''):3,('Dongfeng Huge',''):2.5,('Dongfeng 007',''):3,('Dongfeng 008',''):3,('MG ZS',''):3}
ADAS_TXT = {0:'Sin ADAS',0.5:'Solo alertas',1.5:'Solo frenado de emergencia',2:'ADAS sin desglose',2.5:'Frenado, crucero adaptativo y carril',3:'ADAS completo (con punto ciego)'}
def adas_nivel(mod, ver):
    for (a, b), n in ADAS.items():
        if mod.startswith(a) and ver.startswith(b): return n
    raise KeyError((mod, ver))
def bono_cop(txt):
    if not txt: return None
    m = re.search(r'→\s*([\d.]+)', txt)
    return int(m.group(1).replace('.', '')) if m else None
def lin(x, a, b):
    return max(0, min(10, (x - a) / (b - a) * 10))
out = []
for m in L:
    if m.get('descartado'): continue
    modelo = m
    for v in modelo.get('versiones', []):
        m = {**modelo, **v.get('datos', {})}  # lo que cambia entre versiones pisa el dato del modelo
        t = 'HEV' if 'full hybrid' in v['version'] else m['tipo']
        p = v.get('precio_cop')
        if not p or not (60e6 <= p <= TOPE_MAX): continue
        b = bono_cop(v.get('bono_dic'))
        cond = m['modelo'] == 'Tesla Model Y'  # bono de contado con entrega antes del 31-dic
        pe = b if b and b < p else p
        stars = m.get('estrellas_ncap')
        seg = (stars / 5 * 6 if stars is not None else 2) + adas_nivel(m['modelo'], v['version']) + (1 if (m.get('airbags') or 0) >= 6 else 0.4)
        rng = m.get('autonomia_wltp') if t == 'BEV' else None
        disp = ENTREGA.get(m['modelo'], (10, ''))
        s = {
            'precio': lin(-pe, -120e6, -60e6),
            'pico': {'BEV': 10, 'HEV': 9, 'PHEV': 9, 'REEV': 9}.get(t, 6 if m.get('runt_gaso_elec') else 3),
            'uso': None,  # lo calcula la página: costo en pesos por mes según km, estrato y escenario de energía
            'resiliencia': {'PHEV': 10, 'REEV': 10, 'HEV': 8, 'BEV': 6}.get(t, 4),
            'seguridad': seg,
            'viajes': lin(rng, 200, 470) if rng else 10,
            'espacio': lin(m['baul_l'], 250, 520) if m.get('baul_l') else 4,
            'potencia': lin(m['potencia_hp'], 80, 230) if m.get('potencia_hp') else 5,
            'entrega': disp[0],
        }
        u = usados.get(m['modelo'].replace(' (brasilena) XEI/SEG', '').replace('hibrida', 'híbrida').replace('hibrido', 'híbrido'))
        out.append({
            'nuevo': m['_nuevo'], 'sin_confirmar': bool(v.get('sin_confirmar')), 'aut_est': bool(m.get('autonomia_est')), 'aut_ciclo': m.get('autonomia_ev_ciclo') or '', 'sobre': p > TOPE, 'runt_ok': m.get('runt_gaso_elec'),
            'modelo': m['modelo'].replace('BAIC X55 (hibrido de rango extendido no enchufable)', 'BAIC X55').replace('Chery Tiggo 7 CSH (Super Hybrid)', 'Chery Tiggo 7 CSH').replace(' (brasilena) XEI/SEG', ' (Brasil)').replace('hibrida', 'híbrida').replace('hibrido', 'híbrido'),
            'version': {'Tiggo 7 CSH Super Hibrida (version unica)': 'Super Híbrida', 'Unica (Luxury)': 'Luxury', 'Unica': 'Única', 'Air (desde)': 'Air', 'GL desde': 'GL'}.get(v['version'], v['version'].replace('unica', 'única').replace('Hibrido', 'Híbrido')), 'tipo': t, 'precio': p, 'precio_ef': pe, 'bono': v.get('bono_dic') or '', 'bono_cond': cond and pe < p,
            'fuente': v.get('precio_fuente') or '', 'fecha': v.get('precio_fecha') or '',
            'autonomia': rng, 'autonomia_ev': m.get('autonomia_ev_km'), 'baul': m.get('baul_l'), 'hp': m.get('potencia_hp'),
            'airbags': m.get('airbags'), 'adas': adas_nivel(m['modelo'], v['version']), 'adas_nivel_txt': ADAS_TXT[adas_nivel(m['modelo'], v['version'])], 'adas_txt': m.get('adas_txt') or '', 'ncap': m.get('ncap') or '', 'estrellas': stars,
            'garantia': m.get('garantia') or '', 'consumo': m.get('consumo_txt') or '', 'entrega_txt': disp[1],
            'runt': m.get('runt_gaso_elec'), 'usado_med': int(statistics.median(u)) if u else None, 'usado_n': len(u or []),
            's': {k: (round(x, 2) if x is not None else None) for k, x in s.items()}, 'web': m.get('web') or '',
        })
W = {'precio': 3, 'pico': 2, 'uso': 2, 'resiliencia': 1.5, 'seguridad': 3, 'viajes': 1, 'espacio': 1.5, 'potencia': 1, 'entrega': 2}
# costo de uso para el orden de la salida (la página lo recalcula): 1.200 km/mes, estrato 3-4, escenario base
def costo(c, km=1200, kwh=None, gal=None, pub=0.1, km_mult=1.0, g_mult=1.0):
    kwh = (kwh or EN['kwh_epm']['estrato4']) * km_mult; rap = EN['kwh_publico_rapido']['valor'] * km_mult; gal = (gal or EN['gasolina_galon_medellin']['valor']) * g_mult
    cr = EN['consumos_ref']; t = c['tipo']
    if t == 'BEV': return km / 100 * cr['bev_kwh_100km'] * (kwh * (1 - pub) + rap * pub)
    if t in ('PHEV', 'REEV'):
        e = 0.8 if (c.get('autonomia_ev') or 0) >= 80 else 0.6
        return km * e / 100 * 19 * kwh + km * (1 - e) / 55 * gal
    return km / (cr['hev_km_galon_ciudad'] if t == 'HEV' else cr['mhev_km_galon_ciudad']) * gal
ref = lambda: 1200 / EN['consumos_ref']['gasolina_km_galon_ciudad'] * EN['gasolina_galon_medellin']['valor'] * 1.09
for c in out:
    c['s']['uso'] = round(lin(-costo(c, km_mult=1.08, g_mult=1.09) / ref(), -1, -0.4), 2)
for c in out:
    c['total'] = round(sum(c['s'][k] * w for k, w in W.items()) / sum(W.values()) * 10, 1)
out.sort(key=lambda c: -c['total'])
json.dump({'pesos': W, 'candidatos': out, 'energia': EN}, open(os.path.join(AQ, 'candidatos.json'), 'w', encoding='utf-8'), ensure_ascii=False)
for i, c in enumerate(out, 1):
    print(f"{i:2} {c['total']:5} {c['modelo']:28} {c['version'][:22]:22} {c['tipo']:4} {c['precio_ef']/1e6:6.1f}M  " + ' '.join(f"{k[:3]}={x:.0f}" for k, x in c['s'].items()))

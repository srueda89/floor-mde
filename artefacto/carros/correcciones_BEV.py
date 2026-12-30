"""24-dic-2026: vuelca verif-2026-12-24/BEV.json a verif_BEV.json. Lo que cambia entre versiones va en version['datos'] (pisa el dato del modelo)."""
import json, os, shutil
AQ = os.path.dirname(os.path.abspath(__file__)); P = os.path.join(AQ, 'verif_BEV.json')
if not os.path.exists(P + '.bak-2026-12-24'): shutil.copy(P, P + '.bak-2026-12-24')
L = json.load(open(P + '.bak-2026-12-24', encoding='utf-8'))  # siempre desde el respaldo: se puede correr varias veces
V = json.load(open(os.path.join(AQ, 'verif-2026-12-24', 'BEV.json'), encoding='utf-8'))
M = {m['modelo']: m for m in L}
CAMPOS = {'airbags', 'autonomia_wltp', 'garantia', 'ncap', 'estrellas_ncap', 'adas_txt', 'potencia_hp', 'baul_l', 'bateria_kwh', 'carga_dc_kw', 'largo_mm'}
for x in V:
    m = M.get(x['modelo'])
    if not m: continue
    c, val = x['campo'], x['ahora']
    vs = [v for v in m['versiones'] if x['version'] in (None, v['version'])]
    if c == 'precio_cop':
        for v in vs:
            if val: v.update(precio_cop=val, precio_fuente=x['fuente'], precio_fecha='24-dic-2026')
            else: v['sin_confirmar'] = True  # se deja el último precio conocido, marcado
    elif c == 'bono_dic':
        for v in vs: v['bono_dic'] = val
    elif c in CAMPOS and val is not None:
        if x['version'] is None: m[c] = val
        else:
            for v in vs:
                v.setdefault('datos', {})[c] = val
                if c == 'autonomia_wltp' and 'ESTIMADO' in (x.get('nota') or ''): v['datos']['autonomia_est'] = True
M['GAC Aion UT']['adas_txt'] = 'AEB, ACC, carril y punto ciego solo en la Premium. Light y Élite no traen ninguno.'
src = {(x['modelo'], x['version']): x['fuente'] for x in V if x['campo'] == 'precio_cop'}
g = 'GWM Ora 5 SUV (FALTA en el archivo)'
L.append({'modelo': 'GWM Ora 5', 'tipo': 'BEV', '_agregado': True, 'autonomia_wltp': 430, 'potencia_hp': 201, 'baul_l': 362, 'airbags': 6, 'bateria_kwh': 58.33, 'carga_dc_kw': 120,
 'adas_txt': 'Solo la Top: frenado autónomo, crucero adaptativo, carril, punto ciego y tráfico cruzado. La Mid no trae ninguno.', 'ncap': 'Euro NCAP 5★ 2026 (probado con ADAS: no representa a la Mid)', 'estrellas_ncap': 5,
 'garantia': '7 años/200.000 km; batería y motor 8 años/200.000 km', 'web': '',
 'versiones': [{'version': n, 'precio_cop': p, 'precio_fuente': src[(g, n)], 'precio_fecha': '24-dic-2026', 'bono_dic': None} for n, p in (('Mid', 79900000), ('Top', 94900000))]})
json.dump(L, open(P, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(L))

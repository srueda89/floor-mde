"""python -I artefacto/carros/build.py → dist/index.html (corre puntaje.py antes)"""
import json, os
AQ = os.path.dirname(os.path.abspath(__file__))
d = json.load(open(os.path.join(AQ, 'candidatos.json'), encoding='utf-8'))
h = open(os.path.join(AQ, 'plantilla.html'), encoding='utf-8').read()
js = json.dumps(d, ensure_ascii=False).replace('</', '<\\/')
assert '/*DATA*/null' in h
os.makedirs(os.path.join(AQ, 'dist'), exist_ok=True)
open(os.path.join(AQ, 'dist', 'index.html'), 'w', encoding='utf-8').write(h.replace('/*DATA*/null', js))
print('ok', len(d['candidatos']))

"""Un paso: build_data.py + dist/index.html + validaciones. Uso: python -I artefacto/actualizar.py"""
import json, os, re, shutil, subprocess, sys
A = os.path.dirname(os.path.abspath(__file__)); D = A + '/dist/'
r = subprocess.run([sys.executable, '-I', A + '/build_data.py'])
if r.returncode: sys.exit('FALLO build_data.py')
r = subprocess.run([sys.executable, '-I', A + '/thumbs.py'])
if r.returncode: sys.exit('FALLO thumbs.py')
os.makedirs(D, exist_ok=True); shutil.copyfile(A + '/arriendos.html', D + 'index.html')
av = json.load(open(D + 'avisos.json', encoding='utf-8')); me = json.load(open(D + 'meta.json', encoding='utf-8'))
html = open(A + '/arriendos.html', encoding='utf-8').read()
err = []
if not av: err.append('avisos.json vacio')
if not os.path.isdir(D + 'fotos') or not os.listdir(D + 'fotos'): err.append('faltan las hojas de fotos')
if not me.get('vigentes'): err.append('meta.vigentes = 0')
if 'vl' not in me: err.append('meta sin vl')
keys = {k for x in av for k in x}
for k in sorted(keys | set(me) | {k for e in me.get('vl', []) for k in e}):
    pass
# claves que la pagina usa como x.<clave> y que no existen en ningun aviso ni en vl
usadas = set(re.findall(r'\bx\.([A-Za-z0-9]+)\b', html)) & {'id','f','u','t','ti','z','b','c','a','T','m2','h','bn','pq','e','am','ft','mc','pa','pp','mp','dk','la','lo','s','pt','n','pb','pv','wa','wo','tel','ct','v','vf','wv','fav','nota','an','re','ad','pi','dir','piso','arr','ten','ak','im'}
falta = sorted(usadas - keys - {k for e in me.get('vl', []) for k in e})
if falta: err.append('la pagina usa claves ausentes en los datos: %s' % falta)
for f in ('meta.', 'avisos.'):
    if (f + 'json') not in html: err.append('la pagina no carga ' + f + 'json')
if 'data-v="val"' not in html or 'renderVal' not in html: err.append('falta la seccion Validacion')
js = re.findall(r'<script>(.*?)</script>', html, re.S)
if shutil.which('node'):
    for i, c in enumerate(js):
        p = os.path.join(os.environ.get('TEMP', '.'), 'chk_%d.js' % i); open(p, 'w', encoding='utf-8').write(c)
        if subprocess.run(['node', '--check', p], capture_output=True).returncode: err.append('error de sintaxis JS en <script> %d' % i)
print('VALIDACION:', 'ERROR ' + '; '.join(err) if err else 'OK')
if err: sys.exit(1)
print('Publicar (publish_files, mode patch, slug 9gjFCHPZ2Hvhpq9cHmYAsp): index.html<-arriendos.html, avisos.json, meta.json de', D, '+ todas las hojas fotos/f*.jpg (as fotos/fN.jpg)')

"""Miniaturas para el artefacto (14/12).

El artefacto no puede cargar imágenes remotas (CSP), así que las fotos van como archivos propios:
- baja la foto de cada aviso una sola vez a ../data/thumbs/<sha1 del id>.jpg (160x120, recortada al centro);
- arma hojas de 100 miniaturas (10x10) en dist/fotos/f<N>.jpg, en el orden de estrellas y puntaje;
- en dist/avisos.json cambia 'img' (URL remota) por 'im' = N*100 + posición.
Corre después de build_data.py (actualizar.py lo llama). Sin red, usa lo que haya en caché.
"""
import hashlib, io, json, os, shutil, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

A = os.path.dirname(os.path.abspath(__file__)); D = A + '/dist/'
CACHE = os.path.dirname(A) + '/data/thumbs/'
W, H, POR_HOJA, COLS = 160, 120, 100, 10
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
os.makedirs(CACHE, exist_ok=True)


def ruta(i):
    return CACHE + hashlib.sha1(i.encode()).hexdigest() + '.jpg'


def bajar(x):
    p = ruta(x['id'])
    if os.path.exists(p):
        return True
    url = x['img']
    if url.startswith('//'):
        url = 'https:' + url
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': x.get('u') or ''})
        b = urllib.request.urlopen(req, timeout=20).read()
        im = Image.open(io.BytesIO(b)).convert('RGB')
        r = max(W / im.width, H / im.height)
        im = im.resize((max(W, round(im.width * r)), max(H, round(im.height * r))), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2
        im.crop((l, t, l + W, t + H)).save(p, 'JPEG', quality=72, optimize=True)
        return True
    except Exception:
        return False


av = json.load(open(D + 'avisos.json', encoding='utf-8'))
con = [x for x in av if x.get('img')]
with ThreadPoolExecutor(16) as ex:
    ok = list(ex.map(bajar, con))
print('fotos: %d con URL, %d en caché, %d fallaron' % (len(con), sum(ok), len(ok) - sum(ok)))

orden = sorted([x for x in con if os.path.exists(ruta(x['id']))], key=lambda x: (-(x.get('s') or 0), -(x.get('pt') or 0)))
pos = {x['id']: k for k, x in enumerate(orden)}
F = D + 'fotos/'
shutil.rmtree(F, ignore_errors=True); os.makedirs(F)
for h in range(0, len(orden), POR_HOJA):
    grupo = orden[h:h + POR_HOJA]
    hoja = Image.new('RGB', (W * COLS, H * ((len(grupo) + COLS - 1) // COLS)), (230, 230, 230))
    for k, x in enumerate(grupo):
        hoja.paste(Image.open(ruta(x['id'])), ((k % COLS) * W, (k // COLS) * H))
    hoja.save(F + 'f%d.jpg' % (h // POR_HOJA), 'JPEG', quality=70, optimize=True, progressive=True)

for x in av:
    x.pop('img', None)
    if x['id'] in pos:
        x['im'] = pos[x['id']]
txt = '[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False, separators=(',', ':')) for x in av) + '\n]'
open(D + 'avisos.json', 'w', encoding='utf-8').write(txt)
tam = sum(os.path.getsize(F + f) for f in os.listdir(F))
print('hojas: %d en dist/fotos (%.1f MB), %d avisos con foto' % (len(os.listdir(F)), tam / 1e6, len(pos)))

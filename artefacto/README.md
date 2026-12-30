# Artefacto "Arriendos Medellín"

URL: https://claude.ai/artifact/9gjFCHPZ2Hvhpq9cHmYAsp (privado). Favoritos, notas y filtros viven en el navegador (localStorage del artefacto): publicar SIEMPRE sobre esta URL, nunca uno nuevo.

## Archivos
- `arriendos.html`: la página (fuente). Carga `meta.json` y `avisos.json`; el mapa usa `tiles/` ya publicados (no se vuelven a subir).
- `build_data.py`: arma `dist/avisos.json` y `dist/meta.json` desde `../data/ultimo.json`, `validacion.json`, `marcas.json` y `../config.json`. Incluye Airbnb (se muestra solo con la casilla "Incluir Airbnb").
- `thumbs.py` (14/12): miniaturas. La CSP del artefacto bloquea imágenes remotas, así que baja cada foto una vez a `../data/thumbs/` (160x120) y arma hojas de 100 en `dist/fotos/fN.jpg`; en avisos.json `im` = N*100 + posición. Lo corre actualizar.py (la primera vez ~3 min; luego solo lo nuevo).
- `patch_filtros.py`: parche del 30/11 ya aplicado (zonas múltiples, chips de filtros activos, filtros recordados, precio mín., Airbnb). No volver a correr.

## Actualizar con datos nuevos (pocos tokens)
1. Corrida fuera de Claude (ver ESTADO.md: Start-Process pythonw, `--sin ciencuadras` ~1,5 h). No revisar el avance a cada rato.
2. `python -I artefacto/actualizar.py`: corre build_data.py (imprime 4 lineas de resumen: totales, nuevos, caidos, tamanos), copia la pagina a `dist/index.html` y valida (JSON parseable, conteos > 0, claves que la pagina usa existen, `node --check` de los scripts). Debe terminar en `VALIDACION: OK`; no hace falta inspeccionar nada mas.
3. Publicar con `publish_files`, `slug` 9gjFCHPZ2Hvhpq9cHmYAsp, `mode` patch, sin `list_files` ni tiles. Archivos (`as` -> `path`):
   - `index.html` -> `<repo>/artefacto/dist/index.html` (o `artefacto/arriendos.html`)
   - `avisos.json` -> `<repo>/artefacto/dist/avisos.json`
   - `meta.json` -> `<repo>/artefacto/dist/meta.json`
   - todas las hojas `fotos/fN.jpg` -> `<repo>/artefacto/dist/fotos/fN.jpg` (cambian en cada corrida; si hay menos hojas que antes, poner las sobrantes en `remove`)
   (`base_version` y `shared_live` salen de `get_artifact`.)
4. Cambios chicos a la pagina: editar `arriendos.html` y volver al paso 2.

## Seccion "Validacion"
Pestana que cruza, en el navegador, los marcados de `marcas.json` (`meta.vl`) con favoritos/notas/seguimiento del localStorage (por id) y los campos `v`, `vf` (fecha de verificacion), `wv` (WhatsApp validado, de `data/whatsapp_validado.json`) y `pb`/`pc` (precio cambiado). Resumen: vigentes / caidos / sin verificar. No cambia claves de localStorage.
Datos: `avisos.json` claves cortas (`vf`, `wv` nuevas; `re` a 200 car.; `mp`/`pa` solo si se muestran). `meta.vl` = lista compacta de marcados (incluye los que ya no estan en avisos.json).

Para probar en local: `python -I -m http.server 8765 --bind 127.0.0.1 --directory artefacto/dist`; los acentos se ven mal en local porque el archivo no declara charset (la pagina publicada si).

# Estado del proyecto (bitácora)

Busca cada mañana arriendos en El Poblado, Envigado, Guayabal y San Diego. Límites duros: hasta $3M con admin, desde 40 m², sin amoblar, doble ambiente (no apartaestudio/loft), parqueadero confirmado, ≤ 15 min en carro a CC Oviedo y sin Sabaneta/Itagüí/La Estrella.
Todo lo demás ordena por puntaje (`config.json` → `preferencias`, pesos ajustables): ideal ≤ $2.2M, ≥ 50 m², cerca de CC Oviedo, San Diego, unidad cerrada, nevera/lavadora, parqueadero, mascotas, tranquilo, remodelado, contrato desde 3 meses.
Muestra lo nuevo desde la corrida anterior y lo que bajó de precio. Cada aviso trae WhatsApp/Llamar cuando el portal da el número y "Copiar mensaje" con las preguntas que faltan (`config.json` → `contacto`).

- Correr a mano: `python -I arriendos.py --abrir` (o `--solo fincaraiz --sin-guardar` para probar sin tocar el estado)
- Tarea programada de Windows: **Arriendos MDE**, todos los días 7:00 → `pythonw -I arriendos.py --abrir --log data/tarea.log` (sin ventana, despierta el PC; desde el 22/10, sin .cmd ni .vbs). Del 17 al 19/10 falló porque se cerraba la consola.
- Reporte: `reportes/ultimo.html` (filtros por zona, tipo, solo nuevos, piscina…) y `reportes/ultimo.csv`
- Criterios y fuentes: `config.json`. Favoritos, descartes y notas: `data/marcas.json`
- Guía de uso con Claude: skill `arriendos-mde` (`~/.claude/skills/arriendos-mde/SKILL.md`)

## Estado (23/10/2026)

- 23/10: `whatsapp.py` deja listas las conversaciones: `python -I whatsapp.py --abrir` genera `reportes/whatsapp.html` y lo abre en Chrome (un chat por número, mensaje de `config.json` → `contacto`, "Abrir chat" en WhatsApp Web). Requiere WhatsApp Web con sesión iniciada en ese Chrome. Probado con `--top 5` sin abrir.

- 23/10 tarde: `whatsapp.py` avisa los favoritos sin número (sección "Sin WhatsApp"), no repite chats ya preparados (`data/whatsapp_listos.json`) y genera `reportes/seguimiento-contactados.json` para importarlo en el reporte. Probado con favoritos de prueba; "Abrir chat" en WhatsApp Web sigue sin probarse.

## Estado (22/10/2026)

- 22/10: corrida completa de las 7:00 terminada (14.320 leídos, 2.990 vigentes, ~25 fuentes con inmobiliarias nuevas: wasi, bemsa, escala, puntopropiedad, duquegiraldo, cabal, domus…). Auditoría ok; uribienes y lasvegas pintan la ficha con JS, `auditar.py` ya no los marca como precio distinto. Tarea pasada a pythonw + `--log`.

## Estado (16/10/2026)

- Fuentes activas: fincaraiz, metrocuadrado, ciencuadras (parcial), albertoalvarez, espaciourbano, santafe, prointegral, houm. Todas probadas por separado con `--sin-guardar`, salvo espaciourbano: su prueba quedó corriendo al cerrar, así que el primer resultado real va a ser la corrida de las 7:00.
- Descartadas: Mercado Libre (bloquea bots), Vico (habitaciones amobladas), Ayura (no se encontró de dónde carga los avisos). Detalle en `config.json` → `fuentes.descartadas`.
- La carga inicial (16/10, 709 vigentes) se hizo solo con fincaraiz, metrocuadrado y ciencuadras. En la corrida del 17/10 todo lo de las otras 5 fuentes va a salir como "nuevo", una sola vez.
- 20/10: primera corrida completa con las 8 fuentes (7.211 leídos, 801 vigentes, ~15 min por espaciourbano). Guayabal confirmado. Mudanza: noviembre.
- 20/10 tarde: tope subido a $3M, mínimo duro 40 m² (1.841 vigentes). Reporte con pestañas Tarjetas / Mapa (Leaflet) / Comparar ★, seguimiento por aviso en el navegador (★, ✕, estado, $ cotizado, nota; exportar/importar JSON), filtros por select y rangos, botón ↺ Reset.
- Contacto: WhatsApp del aviso en metrocuadrado, ciencuadras, albertoalvarez, prointegral, santafe y espaciourbano (ficha, una vez por aviso). Fincaraiz no da el número sin formulario: se usa el WhatsApp general de la inmobiliaria si está en `contacto.directorio`. El botón abre WhatsApp con el pedido de cotización para mediados de noviembre; el envío lo hace el usuario.
- Tiempos reales a CC Oviedo por calles (routing.openstreetmap.de), cacheados por punto; carro × `factor_trafico`.
- Metrocuadrado: la admin se lee de la ficha (una vez) y se vuelve a aplicar el tope. Estrato 0/110 y áreas > 1000 m² quedan como sin dato.
- Estrellas 1–5 por puesto en el puntaje (top 5 % = 5★). `python -I arriendos.py --regenerar --abrir` rearma el reporte con la config actual sin bajar nada.
- Prointegral: solo desde su web (fuente `prointegral`). En fincaraiz se descartan sus avisos (`criterios.anunciantes_solo_web_propia`): muestra de 15 por código, 13 ya no existían en su web (sin actualizar desde el 10/06/2026).
- Auditoría: `python -I auditar.py` (cobertura por fuente, incoherencias, duplicados y 3 avisos por fuente revisados en vivo).
- Distancia a CC Oviedo: con coordenadas es exacta; sin coordenadas (espaciourbano, santafe, prointegral) se usa la mediana del barrio con ≥ 3 avisos con coordenadas (sale con "≈").
- 20/10 noche: repo privado github.com/srueda89/floor-mde (README.md = presentación; esta bitácora = ESTADO.md). `data/`, `reportes/` y `config.local.json` van ignorados. La clave de CARTO se movió a `config.local.json`.
- 20/10: el repo es una skill de Claude Code (`SKILL.md` en la raíz, sin rutas personales). `~/.claude/skills/floor-mde` es un junction a esta carpeta; la skill vieja `arriendos-mde` quedó en `~/.claude/skills-respaldo/`.
- Hecho (verificado en código el 20/10 noche): `config.local.json` se mezcla sobre `config.json` (`cargar_config`, usada también por auditar.py); ciencuadras usa el barrio oficial; chip "ubicación dudosa" con minutos = peor de pin y barrio; zonas nuevas (Belén, Itagüí norte, Centro, Barrio Colombia / Cerro Nutibara) en la caja y en `zona`, Itagüí ya no se excluye.
- Pendiente:
  - Teléfonos: solo metrocuadrado da WhatsApp en el listado; fincaraiz da el nombre y si tiene WhatsApp (el número está dentro del aviso).
  - Ayura: capturar en Chrome la llamada que carga los avisos.
  - Opcional: leer la ficha de detalle de santafe y espaciourbano para sacar admin, amoblado y estrato.

Quitar la tarea: `Unregister-ScheduledTask -TaskName "Arriendos MDE"` (PowerShell).

# Estado del proyecto (bitácora)

Busca arriendos en Medellín y alrededores (zonas y límites actuales en `config.json`): hasta $5M con admin, desde 30 m², ≤ 30 min en carro a CC Oviedo, estrato 3+. Prioridad: cercanía y luego estrato 4+. Entrada desde el 25/01/2027.
Lo demás ordena por puntaje (`config.json` → `preferencias`, pesos ajustables).
Muestra lo nuevo desde la corrida anterior y lo que bajó de precio. Cada aviso trae WhatsApp/Llamar cuando el portal da el número y "Copiar mensaje" con las preguntas que faltan (`config.json` → `contacto`).

- Correr a mano: `python -I arriendos.py --abrir` (o `--solo fincaraiz --sin-guardar` para probar sin tocar el estado)
- Sin tarea programada (se borró el 04/11): se corre a mano.
- Reporte: `reportes/ultimo.html` (filtros por zona, tipo, solo nuevos, piscina…) y `reportes/ultimo.csv`
- Criterios y fuentes: `config.json`. Favoritos, descartes y notas: `data/marcas.json`
- Guía de uso con Claude: skill `floor-mde` (`SKILL.md`). En otro PC: `README.md` → "Usarlo en otro PC".

## Calidad de datos (30/12/2026)

Rama `mejoras/calidad-datos`. Revisión del proyecto: lo que salió mal en la corrida del 30/12 y cómo se corrigió.

- **`--sin-guardar` pisaba el reporte**: escribía `reportes/ultimo.html` y `ultimo.csv` (que van al repo) con solo la fuente probada; la prueba del README dejaba un reporte de 39 avisos en vez de 16.004. Ahora solo deja el `.prueba.html`.
- **Datos imposibles** (`sanear_datos`, dentro de `filtros_finales`): el primer puesto (11,5 puntos, 5★) era una habitación de coliving en El Poblado: $1,25M, 147 m², 9 habitaciones (`fincaraiz:10622035`). En apartamentos y apartaestudios: área > `criterios.area_max_apto` (400) o habitaciones > `habs_max_apto` (8) se borran y quedan en `area_dudosa` / `habs_dudosa`; total/m² < `precio_m2_min` ($12.000) descarta con "precio o área imposible". Casas y Airbnb no se tocan.
- **Admin estimada** (`admin_estimada`): el 41 % de los vigentes no informa la administración y el total era solo el canon, así que esos avisos ganaban puntaje. Ahora el puntaje usa canon × 1,11 (`preferencias.admin_estimada_pct`, mediana de 154 avisos con admin conocida) y la tarjeta lo muestra. El tope duro de $5M sigue con el precio publicado.
- **Zona por barrio** (`zona_por_barrio`) también en el reporte principal, no solo en `tops.py` (pendiente del 03/11). Los municipios y Airbnb no cambian.
- **Clave de CARTO** fuera de `data/ultimo.json` (`meta_publica`). El HTML la sigue llevando porque el navegador la necesita.
- Aviso al correr con Python < 3.10. Primeras pruebas en `tests/` (unittest, sin red).
- Hallazgo sin corregir: `--regenerar` no es "sin bajar nada" en un PC sin cachés: revisa en vivo los favoritos que faltan, geocodifica y pide rutas. El 30/12 pasó 14 min esperando conexiones y se cortó a mano.
- Sin tocar: el favorito `ciencuadras:3906178` no aparece (no se encontró el precio de $2,1M en la página: puede haber cambiado de precio o haberse retirado); "apartaestudio con 2+ habitaciones" (70 avisos), que solo informa.

## Corridas largas sin cortes (26/11/2026)

- Problema: el 25 y 26/11 Claude Code cortó la corrida por poca memoria del equipo (corría como tarea de fondo de la sesión) y ciencuadras pasó 3+ h sin terminar ni una zona. El scraper solo guarda al final, así que se perdía todo.
- Estrategia (respaldos `data/arriendos.py.bak-2026-11-26`, `data/config.json.bak-2026-11-26`):
  1. **Correr fuera de Claude Code**: `Start-Process pythonw -ArgumentList '-I','arriendos.py','--log','data\corrida-FECHA.log' -WorkingDirectory <carpeta> -WindowStyle Hidden`. Así no lo mata el control de memoria de la sesión. Avance: `Get-Content data\corrida-FECHA.log -Tail 5`.
  2. **Punto de control por fuente**: cada fuente terminada se guarda en `data/parcial/AAAA-MM-DD/<fuente>.json`. Si se corta, `--reanudar` reusa lo ya leído hoy y sigue con lo que falta.
  3. **Tope de ciencuadras**: `fuentes.ciencuadras.max_minutos` (45). Al llegar al tope para y lo no leído queda con los avisos de la corrida anterior. El log muestra avance cada 25 consultas.
  4. **`--sin FUENTE[,FUENTE]`**: salta fuentes y conserva sus avisos vigentes de la corrida anterior (`arrastrado: true`, sin tocar `ultimo_visto`; no cuentan como nuevos). `meta.incompletas` lista las fuentes que no se leyeron completas.
- 26/11 16:27: corrida `--sin ciencuadras` lanzada así (log `data/corrida-2026-11-26b.log`).

## Estado (03/11/2026)

- 03/11: **búsqueda ampliada por urgencia** (pedido del usuario; respaldos `data/config.json.bak-2026-11-03` y `data/arriendos.py.bak-2026-11-03`).
  - Zonas nuevas: Laureles / Estadio, La América / Floresta, Robledo / Pilarica, Buenos Aires, Sabaneta y Bello (más Malibú en Belén). Santa Lucía pasó a La América; Conquistadores y San Joaquín, a Laureles. La caja de coordenadas quedó en lat 6.13–6.35 y lon -75.63 a -75.535.
  - Límites: tope de $5M con admin (de $4M a $5M resta 0,5 por cada 100k), 30 m², ≤ 30 min en carro a CC Oviedo. Doble ambiente y parqueadero ya no descartan: el apartaestudio resta 2 y "sin parqueadero" resta 1,5. Sabaneta y Bello ya no se excluyen. Nuevo: se descarta estrato 1–2 (`criterios.estrato_min`; sin dato pasa) y los barrios de `criterios.excluir_barrios`.
  - Rutas verificadas con una petición cada una (03/11): fincaraiz laureles/medellin 1385, estadio 76, la-america 102, santa-lucia 19, calasanz 263, robledo 340, sabaneta 2788, bello 834 (buenos-aires/medellin devuelve El Poblado y no se usa); metrocuadrado laureles 1149, estadio 346, la-america 153, floresta 47, robledo 193, pilarica 23, buenos-aires 72, sabaneta 2233, bello 703; ciencuadras laureles-estadio 589, la-america 128, robledo 37, buenos-aires 100, sabaneta 3003, bello 1221.
  - ~~Pendiente~~ descartado 21/12 (el usuario no quiere sumar más zonas): agregar Sabaneta y Bello en las fuentes que buscan por municipio (wasi, simi, spa_domus, bemsa, duquegiraldo, escala, prointegral, houm, albertoalvarez, espaciourbano, puntopropiedad). Laureles y el resto de Medellín ya entran por el municipio.
  - Corrida ampliada 03/11 (11:17, ~4 h): 23.019 leídos, 13.578 vigentes, sin errores de fuente. Validados en vivo los 400 tops (`auditar.py --todos --ids data/tops_ids.json`, opción nueva): 2 caídos, 3 dudosos. Los 109 números de WhatsApp de los tops se probaron abriendo el chat en WhatsApp Web, sin escribir: todos tienen cuenta. El nombre de cada cuenta quedó en `data/whatsapp_validado.json`.
  - Bug corregido: metrocuadrado trae a veces mbarrio "NA" y coordenadas 0,0; tomaba la mediana de todos los "Na" (El Poblado) y quedaban a 6 min. Ahora el barrio sale de mnombrecomunbarrio y la mediana se agrupa por (zona, barrio). Rige desde la próxima corrida; en tops.py se les quitan los minutos.
  - Zona del portal ≠ barrio: fincaraiz etiqueta según la búsqueda (un Calasanz salía en El Poblado). tops.py reasigna por ZONA_POR_BARRIO_MDE; el reporte principal sigue con la zona del portal (pendiente).
  - Nuevo `tops.py` + `plantilla_tops.html` → `reportes/tops.html`: los 25 mejores por zona (`--por-zona N`), con filtros por zona, precio, habitaciones, minutos, parqueadero, WhatsApp y apartaestudio, y la marca "Escrito ✓", que se guarda en el navegador. El número sale, en este orden, de lo revisado en Chrome el 28/10 (`data/filtro-final-*/final.json`), del aviso o del WhatsApp general de la inmobiliaria. Los de fincaraiz que vienen de un duplicado salen como "confirmar". Si existe `data/whatsapp_validado.json` ({numero: {ok}}), marca "✓ en WhatsApp" u oculta el botón.

## Estado (30/10/2026)

- 30/10 tarde: **fuente `airbnb` (mes de prueba)**. La idea: reservar un mes en Airbnb para probar la zona y después negociar arriendo directo.
  - Busca por mapa con la caja de zona partida en cuadros de 0,03°. Pide el precio mensual con descuento de 30 noches desde `fuentes.airbnb.entrada` (15/11, la mudanza), con tope de $4M y solo alojamiento entero con ≥ 1 habitación.
  - Aplica los mismos filtros que el resto (zona, doble ambiente, ≤ 15 min, municipios), menos el parqueadero: `criterios.parqueadero_opcional` = airbnb, así que suma pero no descarta.
  - La ficha (`fichas_airbnb`) solo se lee para los que pasan los filtros y se guarda 30 días en `data/cache_airbnb.json`. Da parqueadero dentro del edificio, comodidades, m² (de la descripción), anfitrión particular o empresa y si habla de largo plazo.
  - Pesos nuevos: anfitrión particular +2, empresa −1, habla de largo plazo +1,5, descuento mensual +1. Las estrellas de Airbnb se calculan aparte de los arriendos.
  - En el reporte: atajo "Airbnb (prueba)" y "Copiar mensaje" con el texto de `contacto.airbnb` (fecha, disponibilidad, arriendo a 6–12 meses, parqueadero, qué incluye). Sin WhatsApp: se escribe por Airbnb.
  - Prueba con `--solo airbnb --sin-guardar`: 690 leídos en 53 páginas, 123 pasan (71 El Poblado, 22 Envigado, 13 Itagüí); 37 con parqueadero confirmado y 57 de anfitrión particular. Casi todos dicen solo "Medellín": la zona sale del aviso con coordenadas más cercano. Las coordenadas de Airbnb son aproximadas.
  - Ojo: pagar o pactar por fuera de Airbnb va contra sus reglas. Lo limpio es hacer el mes por la plataforma y luego firmar un contrato normal (Ley 820).

- 30/10: barrido en vivo de todos los vigentes (`auditar.py --todos`): 2.946 → 2.921 ok, 25 dudosos, 0 caídos. Corrida de las 7:00: 12.815 leídos, 620 nuevos desde el 28/10, 19 bajas, sin errores de fuente. Carros: 79 avisos, 16 nuevos, sin errores.
- 30/10 tarde: **hora pico y perfil del barrio** (solo informan, no descartan; el tope de 15 min sigue con `min_carro`).
  - `min_pico_am` / `min_pico_pm` = tiempo sin tráfico de OSRM (`min_carro / factor_trafico`) × factor de TomTom 2025 para Medellín (×1,81 a las 7:00 y ×2,48 a las 18:00) + minutos extra estimados de la zona (cruzar el río, bajar lomas). Config: `preferencias.rutas.hora_pico`.
  - `barrios_perfil.json`: función, ambiente, "ojo" y acceso por zona y sector (conocimiento general, no medido). El estrato típico sale de la mediana de los avisos del barrio (≥ 3).
  - Fuentes buscadas: TomTom Traffic Index 2025 (66,9 % de congestión; 10 km en 31 min por la mañana y 43 min por la tarde). El decreto de pico y placa 2026 solo da ~22 km/h de promedio; las curvas horarias son imágenes. El SISC publica hurtos por barrio solo hasta 2018; Envigado e Itagüí no publican datos por barrio.
  - Medianas por zona (carro / pico 7:00 / pico 18:00): El Poblado 8/11/15, Envigado 11/15/20, San Diego 12/15/22, Guayabal 10/14/21, Itagüí 12/18/26, Belén 13/20/28.
  - Reporte: línea "Hora pico" en la tarjeta, desplegable "Barrio", filas en Comparar ★ y orden "Más cerca en hora pico (tarde)". Respaldos: `data/*.bak-2026-10-30`.

- 30/10 noche: **favoritos rescatados**. Si un favorito de `marcas.json` no sale en el listado del portal (p. ej. por el límite de páginas de ciencuadras) pero sigue en `vistos.json`, se revisa en vivo (`aviso_vivo`, que pasó de `auditar.py` a `arriendos.py`) y, si sigue publicado, vuelve al reporte con los datos guardados y el aviso "no salió en el listado; revisado en vivo". Corre en la corrida y en `--regenerar` (una petición por favorito faltante). Primer caso: `ciencuadras:3906178`.
- `--regenerar` ahora sí aplica `marcas.json` (favoritos, notas y descartados agregados después de la corrida); antes solo los tomaba la corrida completa.
- El resto de hallazgos del 30/10 pasó al backlog: `MEJORAS-PENDIENTES.md` (raíz de Projects) → "Personal: floor-mde", A1–A6.

- 30/10 noche: **top 10 para compartir y mapa de calor** en el reporte.
  - Barra: "Copiar 10 links", "Enviar 10 por WhatsApp" (wa.me sin número: uno elige el chat, p. ej. el propio) y "Compartir" (solo donde el navegador lo soporta, como el celular). Toman los primeros 10 de lo que se ve, con los filtros y el orden actuales; el texto lleva cabecera con fecha, orden y filtros, y por aviso precio, m², habitaciones, barrio, minutos (normal y pico) y estrellas.
  - Pestaña Mapa: selector "Mapa de calor" (precio total, precio/m², área, hora pico, carro sin pico, estrato, puntaje, cantidad) y casilla "Mostrar avisos". Celdas de ~500 m con la mediana (mínimo 2 avisos), hasta 5 bandas por quintiles con leyenda y detalle al pasar el mouse. Es mediana por celda, no densidad, para no confundir "caro" con "muchos avisos".

- 30/10: filtro **Foto** (Cualquiera / Con foto / Sin foto) en Trato y contacto. Mira si el aviso trae URL de foto; una foto que no carga en el navegador sigue contando como "con foto". Hoy: 11 sin foto de 2.943 (10 de fincaraiz, 1 de uribienes).

- Hallazgos del 30/10 (sin corregir en el código):
  - `auditar.py`: 10 dudosos son "UnicodeEncodeError: 'ascii' codec" al abrir URLs con tildes; hay que codificar la URL (`urllib.parse.quote`) antes de pedirla.
  - 0 caídos en 2.946 no cuadra con el 28/10 (4 retirados en 109): confirma el hallazgo del canonical de fincaraiz.
  - `ciencuadras:3906178` (favorito, San Diego, 2,1M) no salió en la corrida pero sigue publicado (revisado 30/10): se quedó fuera por el límite de páginas de ciencuadras. Un favorito vivo no debería desaparecer del reporte.
  - Nuevos de 5★ con `parqueaderos` 0 (el filtro de parqueadero sigue pasando "común").
  - Carros: años imposibles (Fronx y Yuan Up 2027), un Swift 2023 con 1.200 km y algunos nuevos con URL de búsqueda (`carroya.com/buscar?q=`) en vez de la ficha.

## Estado (28/10/2026)

- 18/11 (2): presupuesto 160M y `precio_max` 170M; vuelven los híbridos (en Medellín eléctricos e híbridos exentos de pico y placa si el combustible está en la licencia/RUNT; mild hybrid sin confirmar). Yaris Cross XS 126,9M / XLS 139,9M (Yokomotor nov). Nuevos: Kia EV3, Tesla Model Y, Kona eléctrica, Kicks e-POWER, Seltos HEV, Duster híbrida, Tiggo 7 CSH, Corolla Cross HEV, Leapmotor C10 REEV (fichas incompletas: bajan puntaje). Autolarte dio HTTP 400 en la corrida.
- 18/11: carros tras el Salón del Automóvil de Bogotá (12–22/11): presupuesto 100M (confirmado), solo eléctricos (híbridos a `modelos_archivados`/`fichas_archivadas`, `pesos_modelos.hibrido`=0), `precio_max` de usados 110M. Nuevos: Changan Nevo Q05, MG4 Urban, GAC Aion UT (Élite/Premium; Light fuera por 4 airbags y DC GB-T), Renault 4 E-Tech (preventa 99,99M, entrega may-2027). Sin contactos en Medellín para los 4 nuevos.
- 28/10 noche: comparador de carros (`carros.py`, `carros.json` → `reportes/carros.html`). Modelos: BYD Dolphin, Chery E5, MG S5 EV, Kia EV2, Geely EX5 y EX2, BYD Yuan Up, Toyota Yaris HEV, Toyota Yaris Cross HEV (agregado: casi todos los Yaris híbridos usados son Cross), Suzuki Fronx y Swift híbridos.
  - Fichas y precios de lista investigados el 28/10 (prensa y webs de marca; fuente y fecha por versión). Los WhatsApp con "verificado" se revisaron en Chrome: MOEVO (BYD), Chery, Los Coches (MG), Distrikia (Kia), Geely y Ayurauto (Suzuki). Toyota Medellín no publica WhatsApp.
  - Usados: CarroYa, por la API que usa su web (`find-filters`, POST; los avisos vienen dentro de `results`). No trae teléfono: el botón abre el aviso. TuCarro bloquea bots (como Mercado Libre).
  - En CarroYa el campo combustible no es confiable (sedanes Yaris a gasolina marcados como híbridos): Yaris y Yaris Cross exigen "híbrido/hybrid/hev" en el texto. El Swift excluye Dzire.
  - Pendiente: `mi_carro` (el carro de la persona) y el presupuesto real (120M es provisional y solo ordena).

- `python -I auditar.py --todos [--min-estrellas N]` revisa en vivo todos los vigentes (un hilo por fuente: cada sitio sigue recibiendo una petición a la vez con `PAUSA`) y guarda `data/validacion.json` {id: fecha, estado ok/caido/dudoso, motivo}. "caido" = 404/410 o el portal dice que ya no está; "dudoso" = abre pero no aparece el precio, o falló la red.
- El reporte lee `validacion.json`: chip "✓ vivo dd/mm", "✗ ya no está" o "? revisar"; filtro Validación (por defecto oculta los caídos); contadores arriba.
- UX del reporte: atajos rápidos (★★★★+, nuevos de hoy, bajaron, WhatsApp del aviso, a pie, favoritos), panel de filtros cerrado al abrir, tarjetas por páginas de 48 con carga al hacer scroll (antes pintaba ~3.000 de una), búsqueda con pausa y atajo `/` (Esc limpia), fuentes plegadas en "Avisos leídos por fuente", foto enlaza al aviso, badge ★ sigue al seguimiento del navegador, botón ↑ Arriba. Respaldo de la plantilla anterior: `data/plantilla_reporte.html.bak-2026-10-28`.
- Facebook Marketplace: no se integra. Sin API pública para listados, exige sesión iniciada y sus términos prohíben el scraping; choca con las reglas (nada de login ni bloqueos). Alternativa: pegarle a Claude el link de un aviso de Marketplace para validarlo/anotarlo a mano.
- Mercado Libre: re-probado 28/10, sigue igual (listado redirige a `account-verification`, la API de búsqueda da 403 sin OAuth).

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
- 28/10: filtro final validado en vivo (top 70 + 45 nuevos, 109 fichas) → `reportes/filtro-final.html` (Top 15, Nuevos, Descartados en la revisión). Scripts y resultado en `data/filtro-final-2026-10-28/`. De 109: 4 retirados, 2 en La Estrella, 16 con parqueadero común/ninguno, 13 sin parqueadero confirmado, 1 precio de relleno, 4 duplicados entre portales. 23 pasaron a `descartados` y el resto quedó con nota en `marcas.json` (respaldo `marcas.json.bak-2026-10-28`).
- 28/10 tarde: nueva pestaña "A menos de 2 km" (15, con 40 fichas más validadas en vivo) y botón de WhatsApp por aviso con el pedido de cotización ya escrito (wa.me). De 42 avisos, 37 tienen un número revisado en Chrome, sacado del aviso (metrocuadrado, ciencuadras, espaciourbano) o de la web oficial de la inmobiliaria. Los 5 restantes (EME, G.Actual, un particular y Bemsa, que solo da fijo) tienen un botón que abre el aviso.
- 28/10: pestaña "Opción: más peso a la cercanía" (+0,5 por minuto en carro bajo 15, sin tocar config.json). `ciencuadras:3906178` (San Diego, 2,1M) a favoritos y al Top 15: el pin del portal lo ponía en El Poblado. `reportes/ultimo.html` y `reportes/filtro-final.html` van en el repo con `git add -f` (`reportes/` sigue ignorado).
- Hallazgos del 28/10 (sin corregir en el código):
  - `filtros_finales`: "parqueadero" en features pasa aunque el texto diga "parqueadero(s) común/comunes/comunal". Debería exigir privado/propio/cubierto/sencillo/garaje o `parqueaderos` ≥ 1 y descartar común.
  - `filtros_finales`: el municipio excluido no se busca en la descripción ("apartamento en La Estrella" con barrio "Itagüí"/"Toledo" pasa).
  - fincaraiz: un aviso retirado redirige a `/arriendo/apartamentos` (canonical sin el id). `auditar.vivo` lo da por bueno si el precio coincide con alguno del listado; revisar el canonical.
  - metrocuadrado: `garages` a veces es 0 aunque la descripción diga "parqueadero privado"; el barrio del portal no siempre es el real (Cristo Rey vs Rodeo Alto en el texto).
  - WhatsApp de fincaraiz: la ficha no trae el número (`whatsapp_phone` null; el botón manda un formulario con los datos del usuario). El número que guarda el barrido sale de duplicados unidos (`tambien_en`) y en 4 de 28 era de otra inmobiliaria (p. ej. Escala con el número de Alnago, IRD con el de Punto Alto). Además `tambien_en` une avisos que no son el mismo (194450183 con 7 avisos, incluido un apartaestudio). Los números oficiales revisados el 28/10 quedaron en `data/filtro-final-2026-10-28/wa.py`, y se podrían pasar a `contacto.directorio`.
  - `dist_km` usa el pin del portal: 10 de los que salían a menos de 2 km tenían una dirección en otra zona (Rodeo Alto, San Diego, Loma del Indio, Laureles, Itagüí). La lista está en `final.json` → `lejos`.
  - Duplicados entre fincaraiz y ciencuadras con la misma dirección no se unen (`clave_dup` usa coordenadas/barrio, y el barrio difiere entre portales).
- Pendiente:
  - Teléfonos: solo metrocuadrado da WhatsApp en el listado; fincaraiz da el nombre y si tiene WhatsApp (el número está dentro del aviso).
  - Ayura: capturar en Chrome la llamada que carga los avisos.
  - Opcional: leer la ficha de detalle de santafe y espaciourbano para sacar admin, amoblado y estrato.

Quitar la tarea: `Unregister-ScheduledTask -TaskName "Arriendos MDE"` (PowerShell).
- 12/11: validados en vivo los 30 favoritos para cotizar (seguimiento del 07/11): 28 siguen publicados; `espaciourbano:1818026` y `metrocuadrado:17024-M7196131` retirados → `descartados` con nota. Datos de la corrida del 06/11; el barrido del 07/11 falló por red (ConnectionReset/getaddrinfo).
- 12/11: 6 Airbnb del usuario (16/11–14/12) anotados en `marcas.json` → notas (precio mensual con descuento, km a CC Oviedo). `airbnb:1671371164543333582` es habitación de hotel, no apto entero.
- 20/11: corrida cortada sin traceback al entrar a ciencuadras (log en data/corrida-2026-11-20.log; fincaraiz y metrocuadrado leídos, ultimo.json sigue del 12/11). Sospecha: print con caracteres fuera de cp1252 (★) en consola Windows; probar con PYTHONIOENCODING=utf-8.
- 23/11: reporte de arriendos con "Dibujar zona" en el mapa (polígonos en localStorage `arriendos-zonas-v1`, filtran tarjetas, mapa y comparador; respaldo en data/plantilla_reporte.html.bak-2026-11-23). Mudanza en el mensaje: mediados de diciembre o enero. La corrida del 20/11 se caía por cp1252: correr con PYTHONIOENCODING=utf-8.
- 23/11 carros: rango 60–150M + VW a gasolina (tipo GAS; PHEV/REEV cuentan como híbrido). 39 modelos. Precios reconfirmados hoy en webs oficiales (BYD no publica: prensa 20-nov; Geely con precios del Salón vencidos). Yaris/Yaris Cross = Latin NCAP 2★. Pico y placa MDE: 1 día/semana (Decreto 1490/2026), exentos Eléctrico/Gaso Elec por RUNT. No hay carro propio; primera opción = Chery E5 Comfort.
- 23/11: airbnb da 0 avisos (92–195 páginas leídas) con entrada 15-nov y 15-dic: probablemente cambió el HTML/JSON de Airbnb; revisar el parser. simi: HTTP 404 en una inmobiliaria (revisar URL). Entrada Airbnb ahora 2026-12-15.
- 23/11 carros: tabla y tarjetas con 'Nuevo desde' y 'Usado (mediana, rango, n, años, % vs nuevo)' de los avisos vigentes; foto por modelo (fichas.foto de Wikimedia Commons, referencia; si falta, foto del aviso de usado más reciente). Ojo: el usado de Tiguan Híbrido y Tiguan es un mismo Tiguan 2023 a gasolina (generación anterior); Sealion 7 usado es AWD; Yaris HEV usado (105M) probablemente mal clasificado.
- 25/11 barrido "que no se escape nada":
  - ciencuadras: si un rango no tiene avisos, el portal rellena con los de toda la zona (total 748 en Laureles) → antes se contaba como "sin leer" (los ≈25.000 eran falsos). Ahora cuenta como vacío. Truncamiento real: muchos avisos al mismo precio redondo (32 a 3.600.000 en Laureles). Se aíslan los precios de los bordes del tramo de 50k y, si siguen > 20, se repite la consulta por barrio (/zona/<barrio>/desde-X/hasta-X). La paginación (/pagina-2, ?page=) no respeta el filtro. El portal corta la conexión si se le pide mucho (ConnectionReset): http_get reintenta con espera y la fuente sigue con lo leído.
  - santafe: web nueva en Next.js; listado desde /apisf/properties (JSON, 12 por página, lat/lng). Antes daba 0. En aviso_vivo solo cuenta el precio (la plantilla trae "Página no encontrada").
  - garantia: dejó SIMI (404 en las URLs viejas) → fuente propia que lee /propiedades/ (todo en una página, 'Alquiler'). simi ya no se cae entera si una consulta da 404.
  - airbnb: el 0 del 23/11 fue la fecha de entrada vencida (15/11); con 15/12 responde bien.
  - puntopropiedad: max_paginas 100 y area_min 30.
  - filtros: "parqueadero común/comunal/de visitantes" ya no cuenta como parqueadero (chip "parqueadero común"); municipio excluido también por la descripción ("ubicado en La Estrella"), salvo "cerca de/a X min de".
  - aviso_vivo: fincaraiz/metrocuadrado/ciencuadras retirados que redirigen a otra página (URL final y canonical sin el id) → caído; 404/410 directo.
  - vistos.json: se borran avisos sin aparecer hace más de reporte.retener_dias (30) y sin marca.
- 04/12: mudanza pasa a mediados de enero (desde el 15/01/2027): contacto.mudanza y airbnb.entrada = 2027-01-15. Corrida `--sin ciencuadras` lanzada (log data/corrida-2026-12-04.log) para actualizar el artefacto.
- 11/12: corrida completa (con ciencuadras, tope 45 min) + barrido `auditar.py --todos --min-estrellas 3` + regenerar + tops + `artefacto/actualizar.py`, encadenados en `data/corrida-2026-12-11.ps1` (pwsh oculto, PYTHONIOENCODING=utf-8). Al terminar deja `data/corrida-2026-12-11.fin`. Artefacto publicado 11/12 17:49 (versión 1797029363-652c): 5.538 avisos de 3★ o más, 807 de 5★. Barrido: 5.441 ok, 130 dudosos, 173 caídos excluidos. ciencuadras quedó incompleta y el favorito ciencuadras:3906178 no salió en esta corrida.
- 14/12: corrida completa + barrido + regenerar + tops + actualizar.py encadenados en `data/corrida-2026-12-14.ps1` (pwsh oculto, PID 13192). Corregido el paso de tops: `tops.py` no acepta `--regenerar` (el 11/12 falló y tops.html quedó del 04/12). Al terminar deja `data/corrida-2026-12-14.fin`; terminó 16:02 (VALIDACION: OK; 5.491 avisos ≥3★, 198 caídos excluidos) y se publicó el artefacto (versión 1797282179-47a8).
- 14/12 carros: corrido `carros.py` (310 avisos). Precios y fichas re-verificados a dic-2026 por dos agentes → `artefacto/carros/verif_BEV.json` y `verif_HYB.json` (NO volcados aún a carros.json). Rango 60–120M, solo nuevos eléctricos/híbridos: `artefacto/carros/puntaje.py` (ADAS por versión) + `build.py` → artefacto https://claude.ai/artifact/U2gN59oBuUwkZP3nB3U9nc (slug dae2beff-919d-4c26-8175-9f33ed2d184d). Decisión: Chery E5 Luxury 89,99M (empata con MG S5 Comfort 81,99M; E5 Comfort no trae ADAS).
- 17/12: corrida completa + barrido + regenerar + tops + actualizar.py encadenados en `data/corrida-2026-12-17.ps1` (pwsh oculto, PID 43668). Al terminar deja `data/corrida-2026-12-17.fin`; luego publicar el artefacto.
- 21/12: corrida completa + barrido + regenerar + tops + actualizar.py encadenados en `data/corrida-2026-12-21.ps1` (pwsh oculto, PID 34548). Terminó 17:08 (VALIDACION: OK). Corrida 15:48: 25.762 leídos, 16.291 vigentes, 984 nuevos, 501 bajas; metrocuadrado dio HTTP 429 (posible lectura incompleta) y ciencuadras no se leyó (3.064 arrastrados). Barrido ≥3★: 5.388 ok, 81 dudosos (71 "no encontré el precio", 4 UnicodeEncodeError por tildes), 234 caídos, todos de ciencuadras. Tops: 400 en 16 zonas, 148 con WhatsApp. Artefacto actualizado 21/12 17:22 (versión 1797891727-c6e3): 5.469 avisos (805 de 5★), 437 nuevos, 556 bajaron. El favorito ciencuadras:3906178 sigue sin confirmar: revisarlo a mano.
- 21/12: la entrada pasa a la última semana de enero (desde el 25/01/2027) porque hay un viaje del 15 al 17. contacto.mudanza = "la última semana de enero (desde el 25)" y airbnb.entrada = 2027-01-25 (respaldo data/config.json.bak-2026-12-21). Rige desde la próxima corrida: los precios de Airbnb del artefacto del 21/12 siguen calculados desde el 15/01.
- 21/12: **prioridad = cercanía, luego estrato 4+** (pedido del usuario; no sumar más zonas). Estrato 3 NO descarta (estrato_min sigue en 3: el estrato es difícil de saber). Puntaje: resta `por_minuto_carro` 0,5 por minuto en carro a CC Oviedo (en_carro y lejos en 0; a_pie +3 se mantiene), estrato 4+ +1,5, estrato 3 −1, sin dato 0. Filtro "Estrato desde" (artefacto y reporte): los avisos sin estrato pasan; en el artefacto se esconden con la casilla "Incluir avisos sin área, minutos o estrato". Efecto en 5★: mediana 13 → 9 min, estrato 4+ de 39 % a 69 %. Respaldos *.bak-2026-12-21 (arriendos.py, config.json, ultimo.json y plantilla_reporte.html en data/; arriendos.html en artefacto/).
- 21/12 arreglo: `--regenerar` ahora también reescribe data/ultimo.json. Antes solo rehacía ultimo.html/csv, así que tops.py y el artefacto (que leen ultimo.json) seguían con el puntaje de la corrida. Artefacto actualizado (versión 1797893278-0245): 5.541 avisos ≥3★ (806 de 5★); unos 800 que subieron a 3★ con el puntaje nuevo no pasaron por el barrido en vivo de hoy.
- 24/12: consultas partidas por precio, espera ante HTTP 429, `--paralelo` y sin topes de páginas. La corrida de ese día no terminó (se cayó la red): los datos siguieron siendo los del 21/12.
- 30/12: `--breve` (sin ciencuadras ni metrocuadrado, topes de 30 páginas y 150 fichas). Comparador de carros eliminado a pedido del usuario (copia en el historial de git). README con "Usarlo en otro PC"; el estado (marcas, validación, WhatsApp, vistos.json.gz) pasa a subirse al repo. Artefacto republicado con el diseño del 24/12 (móvil) y los datos del 21/12. Barrido breve terminado 11:05, sin errores: 24.770 leídos, 16.004 vigentes, 1.556 nuevos, 786 bajaron de precio; ciencuadras (3.004) y metrocuadrado (759) arrastrados del 21/12. Tops revisados en vivo. Repo y artefacto con estos datos.

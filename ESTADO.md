# Estado del proyecto (bitácora)

Busca cada mañana arriendos en El Poblado, Envigado, Guayabal y San Diego. Límites duros: hasta $3M con admin, desde 40 m², sin amoblar, doble ambiente (no apartaestudio/loft), parqueadero confirmado, ≤ 15 min en carro a CC Oviedo y sin Sabaneta/Itagüí/La Estrella.
Todo lo demás ordena por puntaje (`config.json` → `preferencias`, pesos ajustables): ideal ≤ $2.2M, ≥ 50 m², cerca de CC Oviedo, San Diego, unidad cerrada, nevera/lavadora, parqueadero, mascotas, tranquilo, remodelado, contrato desde 3 meses.
Muestra lo nuevo desde la corrida anterior y lo que bajó de precio. Cada aviso trae WhatsApp/Llamar cuando el portal da el número y "Copiar mensaje" con las preguntas que faltan (`config.json` → `contacto`).

- Correr a mano: `python -I arriendos.py --abrir` (o `--solo fincaraiz --sin-guardar` para probar sin tocar el estado)
- Tarea programada de Windows: **Arriendos MDE**, todos los días 7:00 → `pythonw -I arriendos.py --abrir --log data/tarea.log` (sin ventana, despierta el PC; desde el 22/10, sin .cmd ni .vbs). Del 17 al 19/10 falló porque se cerraba la consola.
- Reporte: `reportes/ultimo.html` (filtros por zona, tipo, solo nuevos, piscina…) y `reportes/ultimo.csv`
- Criterios y fuentes: `config.json`. Favoritos, descartes y notas: `data/marcas.json`
- Guía de uso con Claude: skill `arriendos-mde` (`~/.claude/skills/arriendos-mde/SKILL.md`)

## Estado (03/11/2026)

- 03/11: **búsqueda ampliada por urgencia** (pedido del usuario; respaldos `data/config.json.bak-2026-11-03` y `data/arriendos.py.bak-2026-11-03`).
  - Zonas nuevas: Laureles / Estadio, La América / Floresta, Robledo / Pilarica, Buenos Aires, Sabaneta y Bello (más Malibú en Belén). Santa Lucía pasó a La América; Conquistadores y San Joaquín, a Laureles. La caja de coordenadas quedó en lat 6.13–6.35 y lon -75.63 a -75.535.
  - Límites: tope de $5M con admin (de $4M a $5M resta 0,5 por cada 100k), 30 m², ≤ 30 min en carro a CC Oviedo. Doble ambiente y parqueadero ya no descartan: el apartaestudio resta 2 y "sin parqueadero" resta 1,5. Sabaneta y Bello ya no se excluyen. Nuevo: se descarta estrato 1–2 (`criterios.estrato_min`; sin dato pasa) y los barrios de `criterios.excluir_barrios`.
  - Rutas verificadas con una petición cada una (03/11): fincaraiz laureles/medellin 1385, estadio 76, la-america 102, santa-lucia 19, calasanz 263, robledo 340, sabaneta 2788, bello 834 (buenos-aires/medellin devuelve El Poblado y no se usa); metrocuadrado laureles 1149, estadio 346, la-america 153, floresta 47, robledo 193, pilarica 23, buenos-aires 72, sabaneta 2233, bello 703; ciencuadras laureles-estadio 589, la-america 128, robledo 37, buenos-aires 100, sabaneta 3003, bello 1221.
  - Pendiente: agregar Sabaneta y Bello en las fuentes que buscan por municipio (wasi, simi, spa_domus, bemsa, duquegiraldo, escala, prointegral, houm, albertoalvarez, espaciourbano, puntopropiedad). Laureles y el resto de Medellín ya entran por el municipio.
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

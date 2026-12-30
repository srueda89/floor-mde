# floor-mde

Buscador personal de arriendos en Medellín. Cada vez que se corre junta los avisos de varios portales e inmobiliarias, descarta lo que no sirve, ordena el resto según qué tan bien encaja y arma un reporte HTML con mapa, comparador y botón de WhatsApp para pedir cotización.

Hecho con Python estándar (sin dependencias) y una página HTML estática. Funciona igual en Windows, macOS y Linux con Python 3.10+.

También es una **skill de Claude Code**: el `SKILL.md` de la raíz le explica a Claude cómo correrlo, resumir lo nuevo, validar avisos y ajustar criterios.

## Instalar

```bash
# como skill personal de Claude Code (o dentro de .claude/skills/ de un proyecto)
git clone https://github.com/srueda89/floor-mde.git ~/.claude/skills/floor-mde
cd ~/.claude/skills/floor-mde
cp config.local.example.json config.local.json   # opcional: clave de CARTO para el mapa
```

También se puede clonar en cualquier carpeta y usar sin Claude. Después, ajustar `config.json` (punto de referencia, tope, zona) y correr.

## Usarlo en otro PC

1. **Requisitos:** Python 3.10+ (`python --version`), Git y acceso al repo privado (`gh auth login`). Node es opcional: solo revisa la sintaxis del artefacto.
2. **Clonar.** En Windows (PowerShell):
   ```powershell
   gh repo clone srueda89/floor-mde "$HOME\.claude\skills\floor-mde"
   cd "$HOME\.claude\skills\floor-mde"
   ```
   En macOS / Linux: `gh repo clone srueda89/floor-mde ~/.claude/skills/floor-mde`. Si lo último no está en `main`, cambiar a la rama `reporte/AAAA-MM-DD` más reciente (`git branch -r`).
3. **Clave del mapa (opcional):** copiar `config.local.example.json` a `config.local.json` y poner la clave de CARTO. Sin clave el mapa igual funciona.
4. **Restaurar el estado.** El repo ya trae favoritos y notas (`data/marcas.json`), la validación en vivo y los WhatsApp revisados. El historial de avisos va comprimido; descomprimirlo una vez:
   ```bash
   python -I -c "import gzip,shutil;shutil.copyfileobj(gzip.open('data/vistos.json.gz'),open('data/vistos.json','wb'))"
   ```
   Sin este paso todo sale como "nuevo" y se pierde el historial de precios. Las cachés (`data/cache_*.json`) no van: se rehacen solas y por eso la primera corrida tarda más.

   Lo marcado en el navegador se mueve con **Exportar / Importar seguimiento** en el reporte.
5. **Probar** sin tocar nada: `python -I arriendos.py --breve --solo houm --sin-guardar` (menos de 2 min; debe terminar con "Leídos … · vigentes …" mayores que 0). Deja `reportes/AAAA-MM-DD_HHMM.prueba.html` y no toca `ultimo.html`, `ultimo.csv` ni `data/`. No repetir la prueba muchas veces seguidas: los portales bloquean.
6. **Ver lo último sin descargar:** abrir `reportes/ultimo.html` o `reportes/tops.html`, que vienen en el repo.
7. **Con Claude Code:** abrir una sesión nueva y pedir "revisa los arriendos"; la skill `floor-mde` se carga sola.

Para dejar el estado al día en el repo después de una corrida:

```bash
python -I -c "import gzip,shutil;shutil.copyfileobj(open('data/vistos.json','rb'),gzip.open('data/vistos.json.gz','wb'))"
git add -f data/barrios_geo.json data/ultimo.json data/vistos.json.gz data/marcas.json data/validacion.json data/whatsapp_validado.json data/whatsapp_listos.json reportes/ultimo.html reportes/ultimo.csv reportes/tops.html
```

No correrlo en dos PC a la vez: el estado solo se comparte por el repo, así que primero `git pull` y al terminar subirlo.

## Qué hace

- **Junta avisos** de portales (fincaraiz, metrocuadrado, ciencuadras, espaciourbano, houm, puntopropiedad), de la web propia de unas 20 inmobiliarias (Alberto Álvarez, Santa Fe, Prointegral, Escala, Ábaco, Uribienes…) y de **Airbnb** como mes de prueba.
- **Zonas** (estrato 3 en adelante): El Poblado, Envigado, Laureles / Estadio, Belén, La América / Floresta, San Diego, Guayabal, Centro, Barrio Colombia, Buenos Aires, Robledo / Pilarica, Itagüí, Sabaneta y Bello. Cada barrio se asigna a su zona en `arriendos.py` → `ZONA_POR_BARRIO_MDE`.
- **Limpia datos imposibles** en apartamentos: área > 400 m² o más de 8 habitaciones se borran (no suman puntaje) y un total por m² menor a $12.000 descarta (habitaciones de coliving, precios de relleno). Umbrales en `criterios`.
- **Estima la administración** cuando el aviso no la informa (11 % del canon, `preferencias.admin_estimada_pct`): el puntaje usa ese total y la tarjeta lo muestra como "≈". No descarta.
- **La zona sale del barrio** cuando el barrio dice otra zona de Medellín que la búsqueda del portal (la original queda en `zona_portal`).
- **Descarta** lo que no cumple los límites duros de `config.json` → `criterios`: precio total con administración (hoy $5M), área mínima (30 m²), tiempo máximo en carro a la referencia (30 min a CC Oviedo), estrato 1–2 y barrios excluidos. Doble ambiente y parqueadero se pueden volver obligatorios (`solo_doble_ambiente`, `requiere_parqueadero`); hoy solo restan puntaje.
- **Calcula tiempos reales** en carro y a pie hasta la referencia por calles (OSRM de OpenStreetMap), con un factor de tráfico configurable.
- **Completa datos** que el listado no trae: administración, estrato y WhatsApp desde la ficha de cada aviso (una sola vez por aviso).
- **Une duplicados**: el mismo inmueble publicado en varios portales sale una vez, con enlaces a los demás.
- **Puntúa y da estrellas** (1 a 5) según preferencias con pesos ajustables: precio ideal, área, cercanía, zona, conjunto cerrado, ascensor, piso alto, nevera y lavadora, etc.
- **Prioridad actual**: primero cercanía (resta 0,5 por minuto en carro), luego estrato 4+ (solo ordena; el 3 no se descarta). Entrada desde el 25/01/2027 (`contacto.mudanza`).
- **Avisa lo nuevo** desde la corrida anterior y lo que bajó de precio.

## El reporte

`reportes/ultimo.html` se abre solo al terminar cada corrida.

- **Tarjetas** con precio total, canon + administración, m², estrato, minutos a la referencia, características y costo de entrada estimado.
- **Filtros** por zona, tipo, portal, estrellas, rangos de precio, área, distancia y puntaje, conjunto cerrado, amoblado, contacto y características. Botón ↺ Reset.
- **Mapa** con todos los avisos filtrados y círculos de distancia a la referencia.
- **Mapa de calor** por celdas de ~500 m: precio total, precio por m², área, minutos en hora pico, estrato, puntaje, cantidad de avisos y Airbnb contra arriendo.
- **Comparar ★**: tabla lado a lado de los favoritos.
- **Seguimiento por aviso**: favorito, descartado, estado del contacto (contactado, cotización recibida, visita…), precio cotizado y nota. Se guarda en el navegador; se puede exportar e importar en JSON.
- **Contacto**: "Pedir cotización por WhatsApp" abre el chat con un mensaje ya escrito que pregunta solo lo que falta (administración, estrato, fecha de entrada, requisitos…). El envío lo hace la persona. También "Copiar mensaje" y "Ruta a la referencia" en Google Maps.

## Tops por zona

`python -I tops.py --abrir` arma `reportes/tops.html` con la última corrida: los 25 mejores de cada zona por puntaje (`--por-zona N` cambia la cantidad), sin los descartados ni los que ya no están publicados.

- **Filtros**: zona (una o varias), total máximo, habitaciones, minutos, parqueadero confirmado, solo con WhatsApp, ocultar apartaestudios y solo nuevos.
- **Mapa**: los tops como puntos sobre el mapa de calor de todos los avisos vigentes.
- **Cada tarjeta**: botón de WhatsApp con la cotización ya escrita, "Copiar mensaje" y "Marcar escrito" (se guarda en el navegador y oculta lo ya contactado). También dice si el aviso se revisó en vivo y de dónde salió el número.
- **La zona** se toma del barrio, no de la búsqueda del portal.

Para dejarla validada antes de escribir:

1. `python -I auditar.py --todos --ids data/tops_ids.json` revisa en vivo solo los avisos de los tops (`tops.py` deja esa lista).
2. Los números se prueban en WhatsApp Web: se abre `web.whatsapp.com/send?phone=…` sin escribir nada y se anota si existe y con qué nombre en `data/whatsapp_validado.json` (`{"573…": {"ok": true, "nombre": "…"}}`). Claude lo hace desde Chrome con la skill.
3. `python -I tops.py` otra vez: marca "✓ en WhatsApp como «…»" y oculta los caídos.

## Chats de WhatsApp listos

`python -I whatsapp.py --abrir` arma `reportes/whatsapp.html` y lo abre en Chrome: una tarjeta por número, con el mensaje de cotización ya escrito y los botones **Abrir chat** (WhatsApp Web) y **Copiar mensaje**. Si una inmobiliaria tiene varios de tus avisos, van juntos en un mismo mensaje (máximo 3). Nada se envía solo: el envío lo hace la persona.

A quién le escribe, en este orden:

1. Favoritos del seguimiento exportado (botón **Exportar seguimiento** del reporte). Toma el `arriendos-seguimiento-*.json` más reciente de Descargas, o el que se pase con `--seguimiento ruta.json`. Se saltan los descartados y los que ya están en contactado, respondió, cotización, visita, visitado, lo quiero o no va.
2. Favoritos de `data/marcas.json`.
3. Los mejor puntuados con WhatsApp: `--top N` (15 por defecto), y `--solo-nuevos` para limitarlo a lo nuevo.

Los elegidos que no traen número salen al final de la página como "Sin WhatsApp", con su teléfono o el enlace al aviso, y también en la consola.

Lo que ya quedó listo se anota en `data/whatsapp_listos.json` y no se repite en la siguiente corrida (`--repetir` lo incluye otra vez; borrar una entrada del archivo lo libera). Cada corrida deja además `reportes/seguimiento-contactados.json`: impórtalo con **Importar seguimiento** en el reporte para que esos avisos pasen a "Contactado" sin perder favoritos ni notas.

Requisitos: Python 3.10+, Chrome con la sesión de WhatsApp Web iniciada (QR una vez) y una corrida previa (`data/ultimo.json`). Sin Chrome en las rutas habituales abre el navegador por defecto. El texto del mensaje sale de `config.json` → `contacto`.

## Uso

```bash
python -I arriendos.py --abrir                    # corrida completa; abre el reporte si hay novedades
python -I arriendos.py --breve --paralelo         # corrida corta: sin ciencuadras ni metrocuadrado, menos páginas y fichas
python -I arriendos.py --sin ciencuadras          # saltar fuentes y conservar sus avisos de la corrida anterior
python -I arriendos.py --reanudar                 # seguir una corrida de hoy que se cortó
python -I arriendos.py --log data/tarea.log       # igual, con la salida a un archivo (para tareas programadas)
python -I arriendos.py --solo fincaraiz --sin-guardar   # probar una fuente sin tocar el estado
python -I arriendos.py --regenerar --abrir        # rearmar el reporte con la config actual, sin descargar nada
python -I whatsapp.py --abrir                     # deja listos los chats de WhatsApp (favoritos o top 15) en Chrome
python -I tops.py --abrir                         # los 25 mejores por zona, con mapa y WhatsApp
python -I auditar.py                              # cobertura por fuente, incoherencias y muestra en vivo
python -I auditar.py --todos [--ids lista.json]   # validar en vivo todos los vigentes (o solo una lista)
python -I validar_ubicacion.py                    # avisos cuyo barrio no cuadra con el pin del mapa
python -I -m unittest discover -s tests -v        # pruebas (sin red, menos de 1 s)
```

Con la zona amplia y el tope de $5M, una corrida completa lee unos 23.000 avisos y tarda unas 4 horas: cada sitio recibe una petición a la vez, con pausa. La primera corrida en un equipo nuevo tarda más porque lee fichas y calcula rutas. Las siguientes reutilizan lo ya leído. `--paralelo` lee varias fuentes a la vez (cada sitio sigue recibiendo una petición a la vez).

Después de cada corrida, para dejar todo al día:

```bash
python -I tops.py                                    # tops y data/tops_ids.json
python -I auditar.py --todos --ids data/tops_ids.json  # revisar los tops en vivo
python -I arriendos.py --regenerar && python -I tops.py # marcar caídos y dudosos
python -I artefacto/actualizar.py                    # datos de la página publicada (publicar es aparte)
```

En Windows, las corridas largas van fuera de la sesión de Claude, para que no se corten:

```powershell
$env:PYTHONIOENCODING = "utf-8"
Start-Process pythonw -ArgumentList "-I","arriendos.py","--paralelo","--log","data\corrida.log" -WindowStyle Hidden
Get-Content data\corrida.log -Tail 5   # avance
```

### Corrida diaria (opcional)

Hoy no hay ninguna tarea programada: se corre a mano.

`python` puede ser `python3` según el equipo. `--log` deja la salida en un archivo, así que no hace falta ningún script del sistema.

**Windows** (Programador de tareas; `pythonw` corre sin ventana):

```powershell
$dir = "C:\ruta\a\floor-mde"; $py = (Get-Command pythonw).Source
$accion = New-ScheduledTaskAction -Execute $py -Argument "-I arriendos.py --abrir --log data\tarea.log" -WorkingDirectory $dir
$cuando = New-ScheduledTaskTrigger -Daily -At 7:00
$ajustes = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 6) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "floor-mde" -Action $accion -Trigger $cuando -Settings $ajustes
```

**Linux / macOS** (cron; en macOS también sirve launchd):

```bash
0 7 * * * cd /ruta/a/floor-mde && python3 -I arriendos.py --log data/tarea.log
```

El log de cada corrida queda en `data/tarea.log`.

## Configuración

Todo está en `config.json`:

| Sección | Para qué |
|---|---|
| `criterios` | Límites duros: `precio_max` (con admin), `area_min_duro`, `max_min_carro`, `estrato_min` (sin dato pasa), `excluir_barrios`, `excluir_municipios`, `solo_doble_ambiente`, `requiere_parqueadero`, `parqueadero_opcional` (fuentes donde no se exige), `anunciantes_solo_web_propia`. |
| `zona` | Caja de coordenadas, zonas válidas y barrios válidos (para avisos sin coordenadas). Cada fuente tiene además sus rutas de búsqueda por zona en `fuentes`. |
| `preferencias` | Punto de `referencia`, precio y área ideales, `tope_suave` (desde ahí resta por cada 100k), zonas preferidas, zonas vigiladas y los `pesos` del puntaje. Solo ordena; no descarta. |
| `preferencias.rutas` | Factor de tráfico y minutos máximos en carro y a pie. |
| `contacto` | Texto del mensaje de WhatsApp, preguntas según lo que falte, fecha de mudanza, estimación de costos de entrada y directorio de WhatsApp de inmobiliarias. |
| `fuentes` | Cada fuente con `activa`, notas y parámetros de búsqueda. |
| `mapa` | URLs de los mapas base (CARTO). |

Los valores personales que no deben ir al repo (por ejemplo la clave de CARTO en `mapa.clave`) van en `config.local.json`, que está en `.gitignore`. Ver `config.local.example.json`.

## Estructura

```
arriendos.py             scraper, filtros, puntaje, rutas y reporte
plantilla_reporte.html   plantilla del reporte (filtros, mapa, comparador, seguimiento)
tests/                   pruebas con unittest (python -I -m unittest discover -s tests)
tops.py                  arma reportes/tops.html: los mejores por zona, con filtros, mapa y WhatsApp
plantilla_tops.html      plantilla de la página de tops
barrios_perfil.json      perfil por zona (ambiente, "ojo", acceso, minutos extra en hora pico); se edita a mano
whatsapp.py              arma reportes/whatsapp.html: un chat por número, mensaje de cotización ya escrito
auditar.py               auditoría de datos y muestra en vivo contra el aviso publicado
validar_ubicacion.py     barrio vs. coordenadas (OpenStreetMap)
config.json              criterios, preferencias, contacto y fuentes
artefacto/               página publicada: fuente, datos, miniaturas y validación (dist/ ignorado)
SKILL.md                 instrucciones para usarlo como skill de Claude Code
config.local.example.json  plantilla de valores personales (config.local.json, ignorado)
ESTADO.md                bitácora: qué se hizo, decisiones y pendientes
data/                    estado y favoritos (se suben con git add -f); cachés, rutas y geocodificación ignoradas
reportes/                (ignorado) reportes HTML y CSV; ultimo.html y tops.html se suben con git add -f
```

## Fuentes

| Fuente | Cómo | Notas |
|---|---|---|
| fincaraiz | `__NEXT_DATA__` del listado con filtro de precio | Sin teléfono en el listado. Los avisos de Prointegral se ignoran (se toman de su web, están más actualizados). |
| metrocuadrado | Datos del listado + ficha para la administración | Trae WhatsApp. |
| ciencuadras | Estado embebido del listado | Cobertura parcial (tope por consulta). |
| espaciourbano | HTML por barrio + ficha para WhatsApp y estrato | Sin coordenadas. |
| albertoalvarez, prointegral, houm | API JSON de su propia web | — |
| arrendamientossantafe | HTML con filtro de precio | WhatsApp general de la inmobiliaria. |
| wasi, simi, spa_domus, bemsa, duquegiraldo, escala, arrendamientosenvigado | Plataformas que comparten varias inmobiliarias (se agregan dominios en `config.json`) | Buscan por municipio (Medellín, Envigado, Itagüí). |
| puntopropiedad | HTML por zona | Cobertura parcial (tope de páginas). |
| airbnb | Búsqueda por mapa en cuadros, precio mensual de 30 noches | Mes de prueba para después negociar arriendo directo. Se ordena aparte y no exige parqueadero. Se escribe por la plataforma. |

Descartadas: Mercado Libre (anti-bots), Mitula / Trovit / Properati (bloqueo), getvico (coliving).

## Los reportes en el repo

`reportes/ultimo.html` y `reportes/tops.html` son autocontenidos: los avisos van dentro del HTML, así que se abren sin `data/`. Necesitan internet para las fotos (de los portales), el mapa base (CARTO) y Leaflet (CDN). Lo que se marca en el navegador (escritos, favoritos, seguimiento) queda solo en ese navegador; el reporte completo tiene "Exportar seguimiento" para moverlo. De `data/` solo se sube el estado que hace falta en otro PC (ver "Usarlo en otro PC").

## Buen uso

- Una petición a la vez, con pausa entre peticiones, y caché de todo lo que no cambia (fichas, rutas, geocodificación).
- Solo lee páginas públicas. No crea cuentas, no llena formularios y no se salta bloqueos ni CAPTCHAs.
- Los mensajes de WhatsApp los envía la persona; el script solo los deja escritos.
- Los datos de los avisos son de sus portales: el reporte es para uso personal.

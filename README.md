# floor-mde

Buscador personal de arriendos en Medellín. Cada mañana junta los avisos de varios portales e inmobiliarias, descarta lo que no sirve, ordena el resto según qué tan bien encaja y arma un reporte HTML con mapa, comparador y botón de WhatsApp para pedir cotización.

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

## Qué hace

- **Junta avisos** de portales (fincaraiz, metrocuadrado, ciencuadras, espaciourbano, houm) y de la web propia de inmobiliarias (Alberto Álvarez, Arrendamientos Santa Fe, Prointegral, entre otras).
- **Descarta** lo que no cumple los límites duros: precio total con administración, área mínima, doble ambiente (no apartaestudios ni lofts), parqueadero confirmado y tiempo máximo en carro a un punto de referencia.
- **Calcula tiempos reales** en carro y a pie hasta la referencia por calles (OSRM de OpenStreetMap), con un factor de tráfico configurable.
- **Completa datos** que el listado no trae: administración, estrato y WhatsApp desde la ficha de cada aviso (una sola vez por aviso).
- **Une duplicados**: el mismo inmueble publicado en varios portales sale una vez, con enlaces a los demás.
- **Puntúa y da estrellas** (1 a 5) según preferencias con pesos ajustables: precio ideal, área, cercanía, zona, conjunto cerrado, ascensor, piso alto, nevera y lavadora, etc.
- **Avisa lo nuevo** desde la corrida anterior y lo que bajó de precio.

## El reporte

`reportes/ultimo.html` se abre solo al terminar cada corrida.

- **Tarjetas** con precio total, canon + administración, m², estrato, minutos a la referencia, características y costo de entrada estimado.
- **Filtros** por zona, tipo, portal, estrellas, rangos de precio, área, distancia y puntaje, conjunto cerrado, amoblado, contacto y características. Botón ↺ Reset.
- **Mapa** con todos los avisos filtrados y círculos de distancia a la referencia.
- **Comparar ★**: tabla lado a lado de los favoritos.
- **Seguimiento por aviso**: favorito, descartado, estado del contacto (contactado, cotización recibida, visita…), precio cotizado y nota. Se guarda en el navegador; se puede exportar e importar en JSON.
- **Contacto**: "Pedir cotización por WhatsApp" abre el chat con un mensaje ya escrito que pregunta solo lo que falta (administración, estrato, fecha de entrada, requisitos…). El envío lo hace la persona. También "Copiar mensaje" y "Ruta a la referencia" en Google Maps.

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
python -I arriendos.py --log data/tarea.log       # igual, con la salida a un archivo (para tareas programadas)
python -I arriendos.py --solo fincaraiz --sin-guardar   # probar una fuente sin tocar el estado
python -I arriendos.py --regenerar --abrir        # rearmar el reporte con la config actual, sin descargar nada
python -I whatsapp.py --abrir                     # deja listos los chats de WhatsApp (favoritos o top 15) en Chrome
python -I auditar.py                              # cobertura por fuente, incoherencias y muestra en vivo
python -I validar_ubicacion.py                    # avisos cuyo barrio no cuadra con el pin del mapa
```

Una corrida completa tarda entre 15 y 30 minutos la primera vez (lee fichas y calcula rutas). Las siguientes son más rápidas porque reutilizan lo ya leído.

### Corrida diaria

`python` puede ser `python3` según el equipo. `--log` deja la salida en un archivo, así que no hace falta ningún script del sistema.

**Windows** (Programador de tareas; `pythonw` corre sin ventana):

```powershell
$dir = "C:\ruta\a\floor-mde"; $py = (Get-Command pythonw).Source
uta\floor-mde"; $py = (Get-Command pythonw).Source
$accion = New-ScheduledTaskAction -Execute $py -Argument "-I arriendos.py --abrir --log data\tarea.log" -WorkingDirectory $dir
$cuando = New-ScheduledTaskTrigger -Daily -At 7:00
$ajustes = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 90) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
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
| `criterios` | Límites duros: `precio_max` (con admin), `area_min_duro`, `solo_doble_ambiente`, `requiere_parqueadero`, `max_min_carro`, `excluir_municipios`, `anunciantes_solo_web_propia`. |
| `zona` | Caja de coordenadas y barrios válidos (para avisos sin coordenadas). |
| `preferencias` | Punto de `referencia`, precio y área ideales, zonas preferidas, zonas vigiladas y los `pesos` del puntaje. Solo ordena; no descarta. |
| `preferencias.rutas` | Factor de tráfico y minutos máximos en carro y a pie. |
| `contacto` | Texto del mensaje de WhatsApp, preguntas según lo que falte, fecha de mudanza, estimación de costos de entrada y directorio de WhatsApp de inmobiliarias. |
| `fuentes` | Cada fuente con `activa`, notas y parámetros de búsqueda. |
| `mapa` | URLs de los mapas base (CARTO). |

Los valores personales que no deben ir al repo (por ejemplo la clave de CARTO en `mapa.clave`) van en `config.local.json`, que está en `.gitignore`. Ver `config.local.example.json`.

## Estructura

```
arriendos.py             scraper, filtros, puntaje, rutas y reporte
plantilla_reporte.html   plantilla del reporte (filtros, mapa, comparador, seguimiento)
whatsapp.py              arma reportes/whatsapp.html: un chat por número, mensaje de cotización ya escrito
auditar.py               auditoría de datos y muestra en vivo contra el aviso publicado
validar_ubicacion.py     barrio vs. coordenadas (OpenStreetMap)
config.json              criterios, preferencias, contacto y fuentes
SKILL.md                 instrucciones para usarlo como skill de Claude Code
config.local.example.json  plantilla de valores personales (config.local.json, ignorado)
ESTADO.md                bitácora: qué se hizo, decisiones y pendientes
data/                    (ignorado) estado, favoritos, cachés de fichas, rutas y geocodificación
reportes/                (ignorado) reportes HTML y CSV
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

Descartadas: Mercado Libre (anti-bots), Mitula / Trovit / Properati (bloqueo), getvico (coliving).

## Buen uso

- Una petición a la vez, con pausa entre peticiones, y caché de todo lo que no cambia (fichas, rutas, geocodificación).
- Solo lee páginas públicas. No crea cuentas, no llena formularios y no se salta bloqueos ni CAPTCHAs.
- Los mensajes de WhatsApp los envía la persona; el script solo los deja escritos.
- Los datos de los avisos son de sus portales: el reporte es para uso personal.

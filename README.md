# habi-mde

Buscador personal de arriendos en Medellín. Cada mañana junta los avisos de varios portales e inmobiliarias, descarta lo que no sirve, ordena el resto según qué tan bien encaja y arma un reporte HTML con mapa, comparador y botón de WhatsApp para pedir cotización.

Hecho con Python estándar (sin dependencias) y una página HTML estática. Corre en Windows con una tarea programada, pero el script funciona en cualquier sistema con Python 3.10+.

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

## Uso

```bash
python -I arriendos.py --abrir                    # corrida completa; abre el reporte si hay novedades
python -I arriendos.py --solo fincaraiz --sin-guardar   # probar una fuente sin tocar el estado
python -I arriendos.py --regenerar --abrir        # rearmar el reporte con la config actual, sin descargar nada
python -I auditar.py                              # cobertura por fuente, incoherencias y muestra en vivo
python -I validar_ubicacion.py                    # avisos cuyo barrio no cuadra con el pin del mapa
```

Una corrida completa tarda entre 15 y 30 minutos la primera vez (lee fichas y calcula rutas). Las siguientes son más rápidas porque reutilizan lo ya leído.

### Tarea programada (Windows)

`correr_oculto.vbs` lanza `correr_diario.cmd` sin ventana. Ajusta la ruta de Python en `correr_diario.cmd` y registra la tarea en PowerShell:

```powershell
$dir = "C:\ruta\a\habi-mde"
$accion = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$dir\correr_oculto.vbs`"" -WorkingDirectory $dir
$cuando = New-ScheduledTaskTrigger -Daily -At 7:00
$ajustes = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 90) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Arriendos MDE" -Action $accion -Trigger $cuando -Settings $ajustes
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
auditar.py               auditoría de datos y muestra en vivo contra el aviso publicado
validar_ubicacion.py     barrio vs. coordenadas (OpenStreetMap)
config.json              criterios, preferencias, contacto y fuentes
correr_diario.cmd        lo ejecuta la tarea programada
correr_oculto.vbs        lanza el .cmd sin ventana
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

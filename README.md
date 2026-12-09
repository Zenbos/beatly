# Beatly

Aplicación de escritorio para Windows que descarga música de YouTube, SoundCloud y Vimeo a partir de tus listas (TXT, CSV, JSON, Excel, Word, M3U) o de enlaces pegados, y la guarda como MP3, M4A, WAV o FLAC en la carpeta que elijas.

![Beatly descargando una lista](docs/captura.png)

## Descargar

Ve a **[Releases](../../releases)** y baja `Beatly-<versión>-Windows.zip`. Extrae el ZIP completo y abre `Beatly.exe`. Es portátil: incluye Python, FFmpeg y Node, así que no hace falta instalar nada. El ejecutable no está firmado, por lo que Windows SmartScreen puede pedir confirmación la primera vez.

## Qué hace

- **Lee listas en casi cualquier formato.** TXT, CSV, TSV, JSON, XLSX, DOCX (Word), M3U y M3U8. Extrae los enlaces aunque estén mezclados con números, títulos o cifras de vistas, y descarta duplicados.
- **Documentos de Word con tablas y enlaces.** Lee cada fila de las tablas (y los párrafos), toma el título de la canción y el enlace aunque el texto visible sea solo «YouTube video».
- **Enlaces de búsqueda de YouTube.** Un enlace `youtube.com/results?search_query=…` descarga el primer resultado de esa búsqueda.
- **Agrega música de tres formas:** cargando listas, pegando enlaces (canciones sueltas o playlists) o buscando en YouTube desde la propia app (hasta 20 resultados).
- **Guarda en una carpeta con nombre.** Eliges la carpeta base y el nombre de la subcarpeta; por defecto toma el nombre del archivo de la lista (por ejemplo `…\Beatly\Fiesta de verano`).
- **Formatos MP3, M4A, WAV y FLAC.** MP3 y M4A a 192 kb/s. Normalización opcional del volumen a −16 LUFS (loudnorm).
- **Progreso real de toda la tarea.** La barra y el porcentaje van de 0 a 100 % sobre el conjunto de canciones, no sobre una sola, y el estado dice «Descargando canción X de Y».
- **La tabla sigue la descarga.** Se desplaza sola hasta la canción que se está bajando y la resalta.
- **No repite trabajo.** Un historial comprueba fuente, carpeta, formato, normalización y huella del archivo antes de volver a descargar. La cola y las preferencias se guardan en `%LOCALAPPDATA%\Beatly`, así que al reabrir puedes continuar lo pendiente.
- **Recuperación y control.** Reintentar fallidas, Detener (conserva lo que ya terminó), y Guardar informe en CSV con título, enlace, resultado, archivo y error.
- **Descarta las canciones de 4:00 o más** y, al terminar, avisa cuáles fueron con su duración.
- **Sesión opcional de YouTube** con un `cookies.txt` (formato Netscape) cuando YouTube pide iniciar sesión.

## Qué hace bien

- **Robusta con listas reales y desordenadas:** reconoce, por ejemplo, un TXT numerado de 100 canciones con títulos y vistas como 100 pistas exactas.
- **Segura con tus archivos:** nunca sobrescribe archivos existentes (añade un sufijo), limpia nombres no válidos en Windows (`CON`, `:`, `?`…) y limita cada pista a 30 minutos y 100 MB.
- **Todo en un solo .exe portátil**, sin instalar Python, FFmpeg ni Node.
- **Retomable:** si cierras a mitad de una lista, al volver sigue donde lo dejaste sin bajar de nuevo lo que ya tienes.
- **Interfaz con la identidad de marca** (Noche, Azul violeta, Violeta y Lila; tipografía Space Grotesk incluida), con botones y campos redondeados.
- **Probada:** tests automáticos para lectura de listas, los cuatro formatos, el historial y la recuperación de la cola; el script de build verifica que el .exe incluya yt-dlp, FFmpeg y Node.

## Límites

Las canciones de 4:00 o más se descartan. Hasta 1.000 entradas por lista y las primeras 500 pistas de cada playlist. Convertir a WAV o FLAC no mejora la calidad de la fuente, solo cambia el contenedor. Las fuentes pueden bloquear descargas o caducar sesiones.

## Desarrollo

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe beatly.py
```

- Tests: `.venv\Scripts\python.exe -m pytest`
- ZIP portátil (requiere Node.js instalado): `.venv\Scripts\python.exe tools/build_windows.py`. El resultado aparece en `work/releases/<versión>/` y además reemplaza `dist/Beatly`, la copia que abre «Abrir Beatly.bat».
- Publicar una versión: sube `VERSION` en `descargador/core.py`, anota los cambios en `CHANGELOG.md`, compila, haz commit y push, y crea la Release `v<versión>` en GitHub con el ZIP y esas notas.
- Gráficos de marca e interfaz (logo, icono, piezas redondeadas): `tools/render_brand.py` (requiere Pillow). Las imágenes ya generadas están en `assets/beatly/`.

| Carpeta | Contenido |
| --- | --- |
| `descargador/` | Núcleo (`core.py`: cola, descargas, conversión), lectura de listas, fuentes y la interfaz Tkinter (`gui.py`) |
| `assets/` | Logo, icono, piezas de interfaz y fuentes Space Grotesk (licencia OFL) |
| `tools/` | Build de Windows y render de gráficos |
| `tests/` | Tests con pytest |

Consulta el [CHANGELOG](CHANGELOG.md) para ver las mejoras por versión.

# Cambios

## 0.2.3

- **Se descartan las canciones de 4:00 o más.** A la mayoría de los oyentes no les gusta escuchar canciones tan largas. Beatly revisa la duración antes de descargar (también en los enlaces de búsqueda), así que no se gasta tiempo ni espacio en ellas.
- **Aviso al terminar:** una ventana lista las canciones descartadas con su duración, y el estado final indica cuántas fueron. En la tabla quedan en naranja como «Descartada · 4 min o más», sin marcar, y «Reintentar fallidas» no las vuelve a seleccionar.
- La barra lateral recuerda la regla: «Se descartan las canciones de 4:00 o más».
- Al compilar, la copia `dist\Beatly` (la que abre «Abrir Beatly.bat») se reemplaza automáticamente por la versión nueva.

## 0.2.2

- **Listas en Word (.docx):** se leen las tablas y los párrafos del documento, con sus hipervínculos. El título sale de la celda de la canción aunque el enlace diga solo «YouTube video» o «YouTube search».
- **Enlaces de búsqueda de YouTube** (`youtube.com/results?search_query=…`): cada uno cuenta como una canción distinta y, al descargar, baja el primer resultado de esa búsqueda.
- Probado con una lista real en Word: reconoce las 100 canciones (34 videos y 66 búsquedas), y se comprobó la descarga real de una búsqueda y de un video.

## 0.2.1

### Rediseño completo con la marca Beatly
- Nueva paleta: Noche `#15123A`, Azul violeta `#5B4CF0`, Violeta `#8B7CFF` y Lila `#B3A9FF`.
- Tipografía Space Grotesk incluida en la app (Light, Regular, Medium y Bold, licencia OFL), con Segoe UI como respaldo.
- Nuevo logo e icono: versión para fondo oscuro («beat» en blanco + «ly» en lila) e icono `.ico` de 16 a 256 px.
- Nueva distribución: barra lateral (Agregar música, Guardar en, Audio), buscador tipo píldora arriba, «Tu lista» con acciones en chips y una barra inferior con el progreso y los botones de descarga.
- Botones, campos, desplegables, casillas, barra de desplazamiento y barra de progreso con esquinas redondeadas y estados de hover, pulsado y desactivado.

### Mejoras de uso
- **Progreso de la tarea completa:** la barra y un porcentaje visible van de 0 a 100 % sobre todas las canciones seleccionadas, incluidas las de playlists que se expanden durante la descarga. El estado muestra «Descargando canción X de Y».
- **Nombre de la carpeta de destino:** nuevo campo con el nombre de la subcarpeta donde se guarda la música. Por defecto toma el nombre del archivo de la lista cargada, se limpia de caracteres no válidos en Windows y muestra una vista previa de la ruta final. «Abrir» abre esa subcarpeta. El nombre se recuerda entre sesiones.
- **Seguimiento en la tabla:** la lista se desplaza sola hasta la canción que se está descargando y la resalta.

### Correcciones
- FLAC con «Normalizar volumen» fallaba con FFmpeg reciente («invalid block size») porque loudnorm trabaja a 192 kHz; ahora el audio se devuelve a 48 kHz tras normalizar.

### Build
- El ZIP portátil incluye las fuentes de la marca.

## 0.2.0

ZIP portátil anterior al rediseño. Funciones principales:

- Carga de listas TXT, CSV, TSV, JSON, XLSX, M3U y M3U8 con extracción de enlaces de YouTube, SoundCloud y Vimeo.
- Pegar enlaces, expandir playlists y buscar en YouTube desde la app.
- Descarga a MP3, M4A, WAV o FLAC, con normalización opcional a −16 LUFS.
- Historial que evita repetir descargas, cola recuperable al reabrir, Reintentar fallidas, Detener e informe CSV.
- Sesión opcional de YouTube mediante cookies.txt.
- Ejecutable portátil con Python, FFmpeg y Node incluidos.

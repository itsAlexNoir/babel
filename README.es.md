<p align="center">
  <img src="desktop/icon/babel.svg" alt="Logotipo de Babel" width="160">
</p>

<h1 align="center">Babel — Gestor de catálogo de biblioteca</h1>

[English](README.md) · **Español**

Una aplicación local para gestionar el catálogo de tu biblioteca. Registra libros, márcalos como prestados o archivados, sube portadas y extrae los datos de un libro a partir de fotos con OCR. Funciona como app de Docker, como **app de macOS** y como **app independiente para Android**, y la interfaz está en **español e inglés**.

**Tecnología:** FastAPI (Python) · SvelteKit (TypeScript) · SQLite · Tesseract OCR · Docker · pywebview (aplicación de macOS) · Capacitor (app de Android)

> **Nota sobre la plataforma:** esta guía es para macOS con Apple Silicon (M4/M3/M2/M1). Las imágenes de Docker se construyen de forma nativa para `linux/arm64`.

---

## Inicio rápido con Docker

### 1. Instalar los requisitos

```bash
# Homebrew (si aún no lo tienes)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# CLI de Docker, plugins Compose y Buildx, y Colima (entorno de ejecución ligero de Docker)
brew install docker docker-compose docker-buildx colima

# Registra los plugins Compose y Buildx para que funcione `docker compose`
mkdir -p ~/.docker/cli-plugins
ln -sfn /opt/homebrew/opt/docker-compose/bin/docker-compose ~/.docker/cli-plugins/docker-compose
ln -sfn /opt/homebrew/opt/docker-buildx/bin/docker-buildx ~/.docker/cli-plugins/docker-buildx
```

### 2. (Una sola vez) Arreglar la conexión con el CDN de Docker Hub

Docker Hub sirve las capas de las imágenes a través del CDN de Cloudflare, que en algunas redes está bloqueado. Configura un mirror en el daemon para evitar los tiempos de espera agotados:

```bash
mkdir -p ~/.colima/default
cat > ~/.colima/default/daemon.json << 'EOF'
{
  "registry-mirrors": ["https://mirror.gcr.io"]
}
EOF
```

### 3. Iniciar el entorno de Docker

```bash
colima start --dns 8.8.8.8
```

> Colima debe estar en marcha antes de usar cualquier comando `docker`. Tras reiniciar el equipo, ejecuta `colima start` otra vez.

### 4. Construir y ejecutar

```bash
docker compose up --build
```

- **Interfaz:** <http://localhost:3000>
- **Documentación de la API:** <http://localhost:8000/docs>

Para usar otros puertos del equipo, copia `.env.example` a `.env` y define `FRONTEND_PORT` / `BACKEND_PORT`, o pásalos en la propia línea:

```bash
FRONTEND_PORT=4000 BACKEND_PORT=9000 docker compose up --build
```

Los datos se guardan en el equipo, en `./data_library/`: la base de datos SQLite en `data_library/db/babel.db` y las portadas en `data_library/uploads/`. Consulta [Dónde se guardan los datos](#dónde-se-guardan-los-datos).

Para detenerlo:

```bash
docker compose down
```

---

## Entorno de desarrollo (sin Docker)

### Requisitos

```bash
# Gestor de paquetes de Python
brew install uv

# Node.js 20+
brew install node

# Tesseract OCR
brew install tesseract
```

### Backend

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

La documentación de la API está en <http://localhost:8000/docs>

El backend lee y escribe en la misma carpeta `data_library/` que usa Docker, así que una ejecución local y los contenedores ven el mismo catálogo. Detén el backend de Docker (`docker compose stop backend`) antes de ejecutar el local, para que dos servidores no escriban en el mismo archivo SQLite.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

La aplicación está en <http://localhost:5173> (Vite redirige las peticiones de la API al backend)

---

## Idioma de la interfaz

La interfaz está en español e inglés. La primera vez usa el idioma de tu navegador o sistema (español si es español; inglés en cualquier otro caso). Con el selector **EN · ES** de la cabecera puedes cambiarlo en cualquier momento; la elección se recuerda en ese navegador.

- Las fechas y los números siguen el idioma elegido.
- Los nombres de idioma de los libros (`Spanish`, `Inglés`…) se muestran en el idioma de la interfaz. El dato guardado no cambia.
- Los errores del servidor llegan como códigos (`backend/app/errors.py`) y la interfaz los traduce.
- Los textos están en `frontend/src/lib/i18n/` (`en.ts` es la fuente; `es.ts` está tipado contra él, así que `npm run check` falla si falta una clave).
- Los nombres de campo de las exportaciones CSV/JSON se mantienen en inglés para que se puedan volver a importar.

---

## Importar desde un archivo CSV

Si ya tienes un catálogo en un archivo CSV, `backend/import_csv.py` puede rellenar la base de datos en un solo paso.

### Formato CSV esperado

El script espera estas cabeceras de columna (el mismo formato de la hoja de cálculo original de Babel):

```text
autor/a, título, título original, editorial, traductor/a, año publicacion, año edicion, idioma, etiquetas
```

| Columna CSV | Campo en la BD | Notas |
| --- | --- | --- |
| `autor/a` | Autor | Opcional: si está vacío, se usa `AA.VV.` |
| `título` | Título | Obligatorio: las filas sin él se omiten |
| `título original` | Título original | Se omite si es igual al título |
| `editorial` | Editorial | |
| `año publicacion` | Fecha de publicación | Texto libre; sirven valores solo con el año, como `1951` |
| `año edicion` | Fecha de edición | |
| `idioma` | Idioma | |
| `traductor/a` | Notas (traductor/a) | Se une al campo de notas |
| `etiquetas` | Notas (etiquetas) | Se une al campo de notas |
| `isbn` | ISBN | Opcional. Se quitan guiones y espacios; los ISBN no válidos se ignoran. Si existe, se usa para detectar duplicados |

Todos los libros se importan con el estado **Disponible**.

### Ejecutar la importación

**Paso 1: simulacro** (muestra lo que se importaría, sin escribir nada):

```bash
cd backend
uv run python import_csv.py /ruta/a/tu_catalogo.csv --dry-run
```

Imprime cada línea que se añadiría, se omitiría por duplicada o se omitiría por falta de datos. Revisa la salida antes de seguir.

**Paso 2: importación real:**

```bash
uv run python import_csv.py /ruta/a/tu_catalogo.csv
```

Al final se imprime un resumen:

```text
==================================================
  Added:            312
  Skipped (dup):      4
  Skipped (empty):    1
  Errors:             0
==================================================
```

### Detección de duplicados

El script busca duplicados de dos maneras:

- **En la base de datos:** se omite cualquier libro que ya esté con el mismo `title`, `author`, `publisher`, `publishing_date`, `edition_date` y `language` (sin distinguir mayúsculas).
- **Dentro del CSV:** si esa misma combinación aparece más de una vez en el archivo, solo se importa la primera.

Volver a importar el mismo archivo es seguro: todas las filas se detectarán como duplicadas y se omitirán.

El script escribe en `data_library/db/babel.db`, la misma base de datos que usa el backend de Docker. No hace falta copiar nada después; recarga la aplicación para ver los libros nuevos.

### Dentro de Docker

Si la aplicación se ejecuta con Docker Compose, copia el CSV al contenedor y ejecuta allí el script:

```bash
docker compose cp /ruta/a/tu_catalogo.csv backend:/tmp/catalogue.csv
docker compose exec backend uv run python import_csv.py /tmp/catalogue.csv --dry-run
docker compose exec backend uv run python import_csv.py /tmp/catalogue.csv
```

---

## Aplicación de escritorio (macOS)

Babel también funciona como aplicación nativa de Mac, `Babel.app`. No necesita Docker ni navegador. La aplicación inicia el backend FastAPI en un puerto libre de `127.0.0.1` y muestra la interfaz en su propia ventana. FastAPI también sirve el frontend, construido como aplicación estática de una sola página.

### Construir e instalar

```bash
brew install uv node librsvg tesseract   # librsvg dibuja el icono; tesseract es para escanear fotos
desktop/build-macos-app.sh --install     # construye desktop/dist/Babel.app y la copia a /Applications
```

Quita `--install` para construirla sin instalarla. El script:

1. construye el frontend con `BABEL_TARGET=desktop` (`adapter-static`)
2. dibuja el icono a partir de `desktop/icon/babel.svg`
3. empaqueta la aplicación con PyInstaller (`desktop/babel.spec`)
4. la firma ad hoc para este Mac

Cierra Babel antes de reinstalarla.

Para ejecutar la aplicación de escritorio desde el repositorio sin empaquetarla:

```bash
(cd frontend && BABEL_TARGET=desktop npm run build)
cd backend && uv run --group desktop python -m app.desktop
```

### Datos, registros y primer arranque

| Ruta | Contenido |
| --- | --- |
| `~/Library/Application Support/Babel/db/babel.db` | El catálogo de la aplicación de escritorio |
| `~/Library/Application Support/Babel/uploads/covers/` | Sus portadas |
| `~/Library/Logs/Babel/babel.log` | Registro del servidor y de la aplicación |

La primera vez que arranca Babel, `Application Support/Babel/db/babel.db` aún no existe. Babel copia entonces la base de datos y las portadas de la carpeta `data_library/` de este repositorio. La copia usa la API de copia de seguridad de SQLite, así que es segura aunque Docker esté en marcha. Después, la aplicación de escritorio y Docker/desarrollo tienen catálogos **separados**. Para empezar de nuevo desde `data_library/`, cierra Babel, borra `~/Library/Application Support/Babel/db/babel.db` y vuelve a abrirla.

Solo puede haber un Babel abierto a la vez; un segundo muestra un aviso y se cierra. Los avisos del sistema salen en español si el idioma de macOS es español. Exportar y Copia de seguridad abren un cuadro nativo para guardar. El escaneo usa `tesseract` de Homebrew. Si falta, Babel muestra un aviso al arrancar y todo lo demás sigue funcionando.

---

## App para Android

Babel también funciona en Android como **app independiente**: el catálogo, el escaneo con OCR y las búsquedas en Open Library funcionan en el móvil sin servidor ni internet (solo la búsqueda de portadas y metadatos necesita conexión). Se instala desde un archivo (un APK), no desde Play Store. El móvil y el Mac mantienen catálogos **separados** y los unes con un botón, por cable USB. Nada pasa por la nube.

### Compilar e instalar

```bash
# una sola vez: JDK 21 y el SDK de Android (Android Studio instala el SDK)
brew install --cask temurin@21

mobile/build-apk.sh --install     # compila un APK firmado y lo instala en el móvil conectado
mobile/build-apk.sh               # solo compilar: mobile/dist/Babel.apk
mobile/build-apk.sh --debug       # compilación de depuración, para pruebas
mobile/install-on-phone.sh        # volver a instalar mobile/dist/Babel.apk
```

La primera compilación de release crea tu clave de firma en `~/.babel-signing/` y guarda su contraseña en el Llavero de macOS (elemento `babel-android-keystore`). **Haz copia de ambos.** Una actualización solo se instala sobre la app anterior si está firmada con la misma clave; si no, hay que desinstalar antes, y eso borra el catálogo del móvil (sincroniza antes).

El móvil necesita la **depuración por USB**: Ajustes → Acerca del teléfono → toca *Número de compilación* 7 veces; luego Ajustes → Opciones de desarrollador → *Depuración por USB*. Conecta el cable y pulsa *Permitir* en el móvil. En los Samsung, además: desactiva *Auto Blocker* si rechaza la instalación y elige *Instalar de todos modos* si Play Protect lo pregunta.

### Sincronizar con el móvil

1. Conecta el móvil con el cable y desbloquéalo.
2. En la app de escritorio, abre **Datos → Sincronizar con el móvil** y pulsa el botón.

El Mac abre la app en el móvil y los dos catálogos se fusionan libro a libro: gana la edición más reciente de cada libro, los borrados cuentan como ediciones y las portadas se copian en ambos sentidos. La primera vez, los libros que existen en ambos lados (mismo ISBN, o mismo título y autor) se emparejan en lugar de duplicarse. Antes de cada sincronización el Mac copia su base de datos a `backups/`, junto a la carpeta de datos (se guardan las últimas 10). La transferencia solo va por el cable, mediante `adb reverse`, y está protegida con un token de un solo uso.

Si hay más de un dispositivo conectado, define `BABEL_ADB_SERIAL` con el número de serie del móvil (`adb devices`).

### Notas de desarrollo

- La compilación para Android usa la misma app web que la de escritorio. `BABEL_TARGET=android` cambia el cliente HTTP por una copia en TypeScript del backend (`frontend/src/lib/backend/local/`) sobre SQLite, y compila en `frontend/build-android/`.
- El analizador del OCR existe dos veces (Python y TypeScript). `cd backend && uv run python tools/gen_ocr_fixtures.py` regenera los casos de prueba compartidos y `npm test` (en `frontend/`) comprueba que el analizador de TypeScript responde igual que el de Python. Ejecútalo tras cambiar cualquiera de los dos.
- Pruebas del backend: `cd backend && uv run --group dev pytest`.
- Icono de la app: `mobile/make-android-icons.sh` lo genera desde `desktop/icon/babel.svg` (requiere `brew install librsvg`).

## Dónde se guardan los datos

En las ejecuciones con Docker y de desarrollo, todos los datos persistentes están en `data_library/`, en la raíz del repositorio. Esta carpeta está ignorada por git. La aplicación de macOS guarda su propia copia en `~/Library/Application Support/Babel` (consulta [Datos, registros y primer arranque](#datos-registros-y-primer-arranque)).

| Ruta | Contenido |
| --- | --- |
| `data_library/db/babel.db` | Base de datos SQLite (el catálogo) |
| `data_library/uploads/covers/` | Portadas |

Dos variables de entorno controlan estas rutas. [`backend/app/database.py`](backend/app/database.py) define ambas, y todo el backend las importa de ahí.

| Variable | Valor por defecto (ejecución local) | Valor en Docker |
| --- | --- | --- |
| `BABEL_DATA_DIR` | `<repo>/data_library/db` | `/app/data`, montado desde `./data_library/db` |
| `BABEL_UPLOAD_DIR` | `<repo>/data_library/uploads` | `/app/uploads`, montado desde `./data_library/uploads` |

Los valores locales por defecto y los montajes de Docker apuntan a las mismas carpetas del equipo. El servidor, `import_csv.py` y `dump_db.py` usan una sola base de datos, tanto si se ejecutan en el equipo como en un contenedor.

### Solución de problemas: la aplicación muestra el catálogo vacío

**Síntoma:** la aplicación arranca, pero el catálogo está vacío o `GET /api/books/stats` devuelve `"total": 0`, y sabes que habías importado libros.

**Causa:** el backend lee un `babel.db` distinto del que contiene tus libros. Antes de diciembre de 2026, el valor local por defecto de `BABEL_DATA_DIR` era `backend/`, no `data_library/db/`. Si ejecutaste `import_csv.py` en el equipo, los libros fueron a `backend/babel.db`. Docker nunca monta ese archivo. En su primer arranque, el backend de Docker no encontró base de datos en `data_library/db/` y creó una vacía.

**Comprobación:** cuenta las filas de cada archivo candidato.

```bash
sqlite3 data_library/db/babel.db "select count(*) from books"
sqlite3 backend/babel.db "select count(*) from books"   # ubicación antigua, si existe
```

**Solución:** si el archivo antiguo tiene tus libros y el montado está vacío, mueve el antiguo a su sitio.

```bash
docker compose stop backend
mv data_library/db/babel.db data_library/db/babel.db.empty-bak
cp -p backend/babel.db data_library/db/babel.db
docker compose start backend
curl -s localhost:8000/api/books/stats    # el total debe coincidir con tu recuento de filas
```

Los dos archivos deben tener el mismo esquema. Compáralos con `diff <(sqlite3 backend/babel.db .schema) <(sqlite3 data_library/db/babel.db .schema)`. El backend añade las columnas que falten al arrancar, así que un archivo más antiguo también sirve. Cuando la aplicación muestre tus libros, borra `backend/babel.db` para que nadie edite la copia obsoleta.

Si ambos archivos están vacíos, vuelve a ejecutar la importación del CSV. Consulta [Importar desde un archivo CSV](#importar-desde-un-archivo-csv).

---

## Uso de la aplicación

### 1. Añadir un libro a mano

1. Haz clic en **Catálogo** en la navegación superior y luego en **Añadir libro**.
2. Rellena al menos **Título** y **Autor/a**. Los demás campos (editorial, fechas, idioma, notas) son opcionales.
3. En las fechas puedes escribir solo el año (`1605`), año y mes (`2023-05`) o la fecha completa (`2023-05-15`). Es útil sobre todo en los clásicos reeditados muchas veces: usa **Publicación original** para el año de la primera edición y **Fecha de publicación** para el ejemplar que tienes.
4. Las **Etiquetas** se escriben como fichas: escribe una etiqueta y pulsa <kbd>Enter</kbd> o <kbd>,</kbd> para añadirla; haz clic en la **×** de una ficha (o pulsa Retroceso con el campo vacío) para quitarla.
5. Haz clic en **Añadir libro**. El libro aparece en el catálogo.

### 2. Añadir una portada

En la página de detalle del libro tienes dos opciones:

- **Buscar portada:** busca el libro en [Open Library](https://openlibrary.org/) por ISBN, o por título y autor si no tiene ISBN, y descarga la portada automáticamente.
- **Subir…:** elige una imagen de tu equipo (JPEG, PNG o WebP).

Un libro sin portada muestra un marcador generado en lugar de un recuadro en blanco: una tarjeta teñida con su título, autor y editorial, cuyo color sale de un hash del título, de modo que el mismo libro siempre tiene el mismo tono.

### 3. Escanear un libro con OCR

Es la forma más rápida de añadir un libro cuando lo tienes en la mano.

1. Haz clic en **Escanear** en la navegación superior.
2. Arrastra y suelta (o haz clic para elegir) una o más fotos del libro. Las mejores son:
   - La **cubierta**: suele llevar el título y el autor.
   - La **portadilla** (primera página interior): a menudo trae la editorial y el año.
   - La **página de créditos** (reverso de la portadilla): trae el año de edición, el ISBN y los datos de la publicación original.
3. Haz clic en **Escanear N imágenes**. Tesseract extraerá el texto.
4. Aparece el formulario **Revisar y guardar**, rellenado con lo que el OCR haya podido identificar. Comprueba cada campo, corrige los errores y haz clic en **Guardar libro**.
5. Puedes desplegar **Ver texto OCR sin procesar** para ver exactamente lo detectado si un campo parece incorrecto.

> **Consejo:** cuanto más limpia y plana sea la foto, mejores serán los resultados. La buena iluminación importa más que la resolución.

### 4. Filtrar, ordenar y buscar en el catálogo

Prestados y Archivados no son páginas aparte: son vistas del mismo **Catálogo**, filtradas por estado. Los cuatro números de la parte superior (Volúmenes / En la estantería / Prestados / Archivados) hacen de filtro: haz clic en uno para reducir la lista y otra vez (o en **Borrar**) para volver a verlo todo. `/borrowed` y `/archived` siguen funcionando como enlaces directos a esas vistas.

- **Búsqueda:** la barra filtra por título, autor y editorial mientras escribes (espera una pausa antes de consultar).
- **Etiquetas:** haz clic en **+ Etiquetas** para ver el vocabulario de etiquetas por frecuencia y añadir una como filtro; las etiquetas de un libro también se pueden pulsar donde aparezcan (en una fila del catálogo o en el detalle) para filtrar por ellas. Los filtros de etiqueta activos se muestran como fichas que se pueden quitar.
- **Editorial / Idioma:** dos desplegables reducen aún más la lista; se rellenan con lo que hay en tu catálogo. «Spanish» y «Español» cuentan como el mismo idioma.
- **Orden:** por título, autor, editorial, año o añadidos recientemente, ascendente o descendente.
- **Cuadrícula o lista:** alterna entre la cuadrícula de portadas y una lista más densa, en forma de tabla.

Todos los filtros, el orden, el modo de vista y la página actual se guardan en la URL, así que una vista filtrada se puede guardar como marcador o compartir como enlace, y sobrevive a una recarga.

### 5. Prestar y devolver libros

- Abre la página de detalle de un libro, haz clic en **Prestar este libro**, escribe el nombre de quien lo toma y confirma. El estado cambia a prestado y el nombre aparece en su tarjeta y en el detalle.
- Para devolverlo, haz clic en **Devolver**, en el detalle o directamente en una fila del catálogo.
- El estado vuelve a *Disponible*.

### 6. Archivar libros

Usa el estado **Archivado** para los libros guardados fuera de la biblioteca (por ejemplo, en cajas en un trastero).

- Abre la página de detalle de un libro y haz clic en **Archivar**.
- Para recuperarlo, haz clic en **Restaurar**, en el detalle o directamente en una fila del catálogo.

### 7. Editar o eliminar un libro

Abre cualquier libro desde su tarjeta y luego:

- Haz clic en **Editar** para modificar cualquier campo, incluido el estado.
- Haz clic en **···** (arriba a la derecha) → **Eliminar libro…** y confirma en el cuadro de diálogo para borrar definitivamente el libro y su portada.

### 8. Modo oscuro

Haz clic en el icono de sol/luna de la navegación superior para cambiar entre claro y oscuro. Sin una elección explícita, la aplicación sigue el esquema de color de tu sistema; la elección se recuerda en cada navegador.

### 9. Cambiar de idioma

Haz clic en **EN** o **ES** en la cabecera. El cambio es inmediato, sin recargar la página. Consulta [Idioma de la interfaz](#idioma-de-la-interfaz).

---

## Funciones

- **Catálogo de libros:** añade, edita y elimina libros con título, autor, editorial, fechas, idioma, etiquetas y más
- **Filtrado unificado:** una sola vista del catálogo con facetas por estado (en la estantería / prestado / archivado), etiquetas, editorial e idioma, con orden, paginación y URL compartibles
- **Portadas:** súbelas a mano, búscalas automáticamente en Open Library o usa un marcador generado y teñido a partir del título
- **Escaneo con OCR:** sube fotos de los libros para extraer los metadatos con Tesseract OCR
- **Modo oscuro:** sigue el ajuste del sistema por defecto, con un interruptor manual
- **Fechas flexibles:** admite fechas con solo el año (p. ej., «1605») para los clásicos
- **Bilingüe:** interfaz completa en español e inglés, con selector en la cabecera

## Estructura del proyecto

```text
babel/
├── backend/           # FastAPI + SQLite
│   ├── app/
│   │   ├── main.py        # Punto de entrada
│   │   ├── database.py    # Configuración de SQLAlchemy
│   │   ├── models.py      # Modelo Book
│   │   ├── schemas.py     # Esquemas Pydantic
│   │   ├── errors.py      # Errores de la API como códigos (la interfaz los traduce)
│   │   ├── routers/       # Endpoints de la API
│   │   ├── services/      # Servicios de OCR y portadas
│   │   ├── sync/          # Sincronización con el móvil: fusión, adb, sesión (ver "App para Android")
│   │   └── desktop.py     # Lanzador de la app de macOS (pywebview)
│   ├── tests/             # pytest: fusión de la sincronización y API
│   ├── tools/             # gen_ocr_fixtures.py (casos de prueba del OCR compartidos)
│   ├── pyproject.toml     # Dependencias de Python (uv)
│   └── Dockerfile
├── frontend/          # SvelteKit
│   ├── src/
│   │   ├── routes/        # Páginas: /books es el catálogo unificado;
│   │   │                  # /borrowed y /archived redirigen a él
│   │   └── lib/
│   │       ├── components/    # BookCard, BookList, BookCover, TagInput, ...
│   │       ├── i18n/          # Traducciones (en.ts, es.ts) y t()
│   │       ├── coverPalette.ts  # Paleta de tonos de las portadas generadas
│   │       ├── api.ts          # Elige el backend: HTTP (escritorio) o en el dispositivo (Android)
│   │       ├── backend/        # http.ts, y local/ (SQLite + OCR + sincronización para Android)
│   │       └── types.ts
│   ├── android/           # Proyecto Capacitor (generado y luego editado)
│   └── Dockerfile
├── desktop/           # App de macOS: script de construcción, spec de PyInstaller, icono
├── mobile/            # Android: build-apk.sh, install-on-phone.sh, script del icono
├── data_library/      # Datos persistentes (ignorados por git)
│   ├── db/babel.db        # Base de datos SQLite
│   └── uploads/covers/    # Portadas
├── docs/
│   ├── index.html         # Página de documentación (inglés)
│   ├── index.es.html      # Página de documentación (español)
│   └── design-system.md   # Tokens de diseño y notas del tema oscuro
├── docker-compose.yml
├── README.md
└── README.es.md
```

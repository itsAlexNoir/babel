<p align="center">
  <img src="desktop/icon/babel.svg" alt="Babel logo" width="160">
</p>

<h1 align="center">Babel — Library Catalogue Manager</h1>

**English** · [Español](README.es.md)

A local library catalogue app for managing your book collection. Track books, mark them as borrowed or archived, upload covers, and extract book data from photos using OCR. It runs as a Docker app, a **macOS app** and a standalone **Android app**, and the interface is available in **English and Spanish**.

**Stack:** FastAPI (Python) · SvelteKit (TypeScript) · SQLite · Tesseract OCR · Docker · pywebview (macOS app) · Capacitor (Android app)

> **Platform note:** This guide targets macOS on Apple Silicon (M4/M3/M2/M1). The Docker images are built natively for `linux/arm64`.

---

## Quick Start with Docker

### 1. Install prerequisites

```bash
# Homebrew (if not already installed)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Docker CLI, Compose plugin, Buildx plugin, and Colima (lightweight Docker runtime)
brew install docker docker-compose docker-buildx colima

# Register the Compose and Buildx plugins so `docker compose` works
mkdir -p ~/.docker/cli-plugins
ln -sfn /opt/homebrew/opt/docker-compose/bin/docker-compose ~/.docker/cli-plugins/docker-compose
ln -sfn /opt/homebrew/opt/docker-buildx/bin/docker-buildx ~/.docker/cli-plugins/docker-buildx
```

### 2. (One-time) Fix Docker Hub CDN connectivity

Docker Hub serves image layers via Cloudflare CDN, which can be blocked on some networks. Configure a daemon mirror to avoid timeouts:

```bash
mkdir -p ~/.colima/default
cat > ~/.colima/default/daemon.json << 'EOF'
{
  "registry-mirrors": ["https://mirror.gcr.io"]
}
EOF
```

### 3. Start the Docker runtime

```bash
colima start --dns 8.8.8.8
```

> Colima must be running before any `docker` command. After a reboot just run `colima start` again.

### 4. Build and run

```bash
docker compose up --build
```

- **Frontend:** <http://localhost:3000>
- **Backend API docs:** <http://localhost:8000/docs>

To use different host ports, copy `.env.example` to `.env` and set `FRONTEND_PORT` / `BACKEND_PORT`, or pass them inline:

```bash
FRONTEND_PORT=4000 BACKEND_PORT=9000 docker compose up --build
```

Data persists on the host in `./data_library/`: the SQLite database in `data_library/db/babel.db` and cover images in `data_library/uploads/`. See [Where the data lives](#where-the-data-lives).

To stop:

```bash
docker compose down
```

---

## Development Setup (without Docker)

### Prerequisites

```bash
# Python package manager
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

API docs available at <http://localhost:8000/docs>

The backend reads and writes the same `data_library/` folder that Docker uses, so a local run and the containers see the same catalogue. Stop the Docker backend (`docker compose stop backend`) before you run the local one, so that two servers do not write to the same SQLite file.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

App available at <http://localhost:5173> (Vite proxies API requests to the backend)

---

## Interface language

The interface is in English and Spanish. The first time, it uses your browser or system language (Spanish if that is Spanish, English for anything else). The **EN · ES** switch in the header changes it at any time, and the choice is remembered in that browser.

- Dates and numbers follow the chosen language.
- Book language names (`Spanish`, `Inglés`…) are shown in the interface language. The stored value does not change.
- Server errors are sent as codes (`backend/app/errors.py`) and the interface translates them.
- The strings are in `frontend/src/lib/i18n/` (`en.ts` is the source; `es.ts` is typed against it, so `npm run check` fails when a key is missing).
- Field names in CSV/JSON exports stay in English so that they can be imported again.

---

## Importing from a CSV file

If you already have a book catalogue in a CSV file, `backend/import_csv.py` can populate the database in one step.

### Expected CSV format

The script expects the following column headers (the same format used in the original Babel spreadsheet):

```text
autor/a, título, título original, editorial, traductor/a, año publicacion, año edicion, idioma, etiquetas
```

| CSV column | DB field | Notes |
| --- | --- | --- |
| `autor/a` | Author | Optional — defaults to `AA.VV.` if blank |
| `título` | Title | Required — rows without this are skipped |
| `título original` | Original Title | Omitted if identical to title |
| `editorial` | Publisher | |
| `año publicacion` | Publishing Date | Free-text; year-only values like `1951` are fine |
| `año edicion` | Edition Date | |
| `idioma` | Language | |
| `traductor/a` | Notes (Translator) | Combined into the Notes field |
| `etiquetas` | Notes (Tags) | Combined into the Notes field |
| `isbn` | ISBN | Optional. Hyphens and spaces are stripped; invalid ISBNs are ignored. When present, it is used to detect duplicates |

All books are imported with status **Available**.

### Running the import

**Step 1 — dry run** (preview what will be imported, no changes written):

```bash
cd backend
uv run python import_csv.py /path/to/your_catalogue.csv --dry-run
```

This prints every line that would be added, skipped as a duplicate, or skipped due to missing data. Review the output before proceeding.

**Step 2 — real import:**

```bash
uv run python import_csv.py /path/to/your_catalogue.csv
```

A summary is printed at the end:

```text
==================================================
  Added:            312
  Skipped (dup):      4
  Skipped (empty):    1
  Errors:             0
==================================================
```

### Duplicate detection

The script checks for duplicates in two ways:

- **Against the database** — any book already in the DB with the same `title`, `author`, `publisher`, `publishing_date`, `edition_date`, and `language` (case-insensitive) is skipped.
- **Within the CSV** — if that same combination appears more than once in the file, only the first occurrence is imported.

Running the import a second time on the same file is safe — all rows will be detected as duplicates and skipped.

The script writes to `data_library/db/babel.db`, the same database the Docker backend uses. You do not need to copy anything after the import; reload the app to see the new books.

### Running inside Docker

If the app is running via Docker Compose, copy the CSV into the container and run the script there:

```bash
docker compose cp /path/to/your_catalogue.csv backend:/tmp/catalogue.csv
docker compose exec backend uv run python import_csv.py /tmp/catalogue.csv --dry-run
docker compose exec backend uv run python import_csv.py /tmp/catalogue.csv
```

---

## Desktop App (macOS)

Babel also runs as a native Mac app, `Babel.app`. It needs no Docker and no browser. The app starts the FastAPI backend on a free port on `127.0.0.1` and shows the interface in its own window. FastAPI also serves the frontend, built as a static single-page app.

### Build and install

```bash
brew install uv node librsvg tesseract   # librsvg renders the icon; tesseract is for photo scanning
desktop/build-macos-app.sh --install     # builds desktop/dist/Babel.app and copies it to /Applications
```

Leave out `--install` to only build. The script:

1. builds the frontend with `BABEL_TARGET=desktop` (`adapter-static`)
2. renders the icon from `desktop/icon/babel.svg`
3. packages the app with PyInstaller (`desktop/babel.spec`)
4. signs it ad hoc for this Mac

Quit Babel before you reinstall it.

To run the desktop app from the checkout without packaging it:

```bash
(cd frontend && BABEL_TARGET=desktop npm run build)
cd backend && uv run --group desktop python -m app.desktop
```

### Desktop data, logs and first run

| Path | Contents |
| --- | --- |
| `~/Library/Application Support/Babel/db/babel.db` | The desktop app's catalogue |
| `~/Library/Application Support/Babel/uploads/covers/` | Its cover images |
| `~/Library/Logs/Babel/babel.log` | Server and app log |

The first time Babel starts, `Application Support/Babel/db/babel.db` does not exist yet. Babel then copies the database and the covers from this repo's `data_library/`. The copy uses SQLite's backup API, so it is safe while Docker is running. After that, the desktop app and Docker/dev have **separate** catalogues. To start over from `data_library/`, quit Babel, delete `~/Library/Application Support/Babel/db/babel.db`, and open Babel again.

Only one Babel can run at a time; a second one shows an alert and exits. System alerts appear in Spanish when macOS is set to Spanish. Export and Backup open a native Save dialog. Scanning uses Homebrew's `tesseract`. If it is missing, Babel shows a warning at start-up and everything else keeps working.

---

## Android app

Babel also runs on Android as a **standalone app**: the catalogue, the OCR scan and the Open Library look-ups all work on the phone with no server and no internet (only the cover/metadata look-up needs a connection). It is installed from a file (an APK), not from the Play Store. The phone and the Mac keep **separate** catalogues and you merge them with one button, over a USB cable. Nothing goes through a cloud.

### Build and install

```bash
# one-time: JDK 21 and the Android SDK (Android Studio installs the SDK)
brew install --cask temurin@21

mobile/build-apk.sh --install     # builds a signed APK and installs it on the connected phone
mobile/build-apk.sh               # build only: mobile/dist/Babel.apk
mobile/build-apk.sh --debug       # debug build, for testing
mobile/install-on-phone.sh        # install mobile/dist/Babel.apk again
```

The first release build creates your signing key in `~/.babel-signing/` and keeps its password in the macOS Keychain (item `babel-android-keystore`). **Back both up.** An update can only be installed over the old app if it is signed with the same key; otherwise you must uninstall first, which erases the phone's catalogue (sync before you do).

The phone needs **USB debugging**: Settings → About phone → tap *Build number* 7 times; then Settings → Developer options → *USB debugging*. Connect the cable and tap *Allow* on the phone. On Samsung phones also: turn off *Auto Blocker* if it refuses the install, and choose *Install anyway* if Play Protect asks.

### Sync with the phone

1. Connect the phone with the cable and unlock it.
2. In the desktop app, open **Data → Sync with phone** and press the button.

The Mac opens the app on the phone, and the two catalogues are merged by book: the newest edit of each book wins, deletions count as edits, and covers are copied both ways. The first time, books that exist on both sides (same ISBN, or same title and author) are matched, not duplicated. Before every sync the Mac copies its database to `backups/` next to the data folder (the last 10 are kept). The transfer runs only on the cable, through `adb reverse`, and is protected by a one-time token.

If you have more than one device attached, set `BABEL_ADB_SERIAL` to the phone's serial (`adb devices`).

### Development notes

- The Android build uses the same web app as the desktop one. `BABEL_TARGET=android` swaps the HTTP client for a TypeScript copy of the backend (`frontend/src/lib/backend/local/`) on SQLite, and builds to `frontend/build-android/`.
- The OCR parser exists twice (Python and TypeScript). `cd backend && uv run python tools/gen_ocr_fixtures.py` regenerates the shared test cases, and `npm test` (in `frontend/`) checks that the TypeScript parser gives the same answers as Python. Run it after changing either parser.
- Backend tests: `cd backend && uv run --group dev pytest`.
- App icon: `mobile/make-android-icons.sh` renders it from `desktop/icon/babel.svg` (needs `brew install librsvg`).

## Where the data lives

For Docker and development runs, all persistent data is in `data_library/` at the repository root. This folder is git-ignored. The macOS app keeps its own copy in `~/Library/Application Support/Babel` (see [Desktop data, logs and first run](#desktop-data-logs-and-first-run)).

| Path | Contents |
| --- | --- |
| `data_library/db/babel.db` | SQLite database (the catalogue) |
| `data_library/uploads/covers/` | Cover images |

Two environment variables control these paths. [`backend/app/database.py`](backend/app/database.py) defines both, and every part of the backend imports them from there.

| Variable | Default (local run) | Value in Docker |
| --- | --- | --- |
| `BABEL_DATA_DIR` | `<repo>/data_library/db` | `/app/data`, mounted from `./data_library/db` |
| `BABEL_UPLOAD_DIR` | `<repo>/data_library/uploads` | `/app/uploads`, mounted from `./data_library/uploads` |

The local defaults and the Docker mounts point at the same host folders. The server, `import_csv.py` and `dump_db.py` all use one database, whether they run on the host or in a container.

### Troubleshooting: the app shows an empty catalogue

**Symptom:** the app starts, but the catalogue is empty or `GET /api/books/stats` returns `"total": 0`. You know that you imported books.

**Cause:** the backend is reading a different `babel.db` from the one that holds your books. Before December 2026 the local default for `BABEL_DATA_DIR` was `backend/`, not `data_library/db/`. If you ran `import_csv.py` on the host, the books went into `backend/babel.db`. Docker never mounts that file. On its first start, the Docker backend found no database in `data_library/db/` and created an empty one.

**Check:** count the rows in each candidate file.

```bash
sqlite3 data_library/db/babel.db "select count(*) from books"
sqlite3 backend/babel.db "select count(*) from books"   # legacy location, if it exists
```

**Fix:** if the legacy file has your books and the mounted file is empty, move the legacy file into place.

```bash
docker compose stop backend
mv data_library/db/babel.db data_library/db/babel.db.empty-bak
cp -p backend/babel.db data_library/db/babel.db
docker compose start backend
curl -s localhost:8000/api/books/stats    # total should match your row count
```

Both files must have the same schema. Compare them with `diff <(sqlite3 backend/babel.db .schema) <(sqlite3 data_library/db/babel.db .schema)`. The backend adds missing columns at startup, so an older file also works. When the app shows your books, delete `backend/babel.db` so that nobody edits the stale copy.

If both files are empty, run the CSV import again. See [Importing from a CSV file](#importing-from-a-csv-file).

---

## Using the App

### 1. Adding a book manually

1. Click **Catalogue** in the top navigation, then **Add book**.
2. Fill in at least **Title** and **Author**. All other fields (publisher, dates, language, notes) are optional.
3. For dates, you can enter just a year (`1605`), a year and month (`2023-05`), or a full date (`2023-05-15`). This is especially useful for classics that have been republished many times — use **Original Publication** for the first edition year and **Publishing Date** for the copy you own.
4. **Tags** are entered as chips: type a tag and press <kbd>Enter</kbd> or <kbd>,</kbd> to add it, click the **×** on a chip (or press Backspace with an empty input) to remove it.
5. Click **Add Book**. The book appears in the catalogue.

### 2. Adding a cover image

From the book's detail page you have two options:

- **Fetch Cover** — Looks the book up on [Open Library](https://openlibrary.org/) by ISBN, or by title and author if it has no ISBN, and downloads the cover automatically.
- **Upload** — Click the Upload button to pick an image from your computer (JPEG, PNG, or WebP).

A book with no cover on file shows a generated placeholder instead of a blank box — a tinted card built from its title, author and publisher, colored by a hash of the title so the same book always gets the same tint.

### 3. Scanning a book with OCR

This is the fastest way to add a book when you have a physical copy in hand.

1. Click **Scan** in the top navigation.
2. Drag and drop (or click to browse) one or more photos of the book. The best shots to use are:
   - The **front cover** — usually contains the title and author.
   - The **title page** (inside front) — often has publisher and year.
   - The **copyright page** (verso of title page) — has edition year, ISBN, and original publication info.
3. Click **Scan X image(s)**. Tesseract will extract the text.
4. The **Review & Save** form appears pre-filled with whatever the OCR could identify. Check each field, correct any mistakes, and click **Save Book**.
5. You can expand **View raw OCR text** to see exactly what was detected if a field looks wrong.

> **Tip:** The cleaner and flatter the photo, the better the results. Good lighting matters more than resolution.

### 4. Filtering, sorting and searching the catalogue

Borrowed and Archived aren't separate pages — they're views of the same **Catalogue**, filtered by status. The four numbers at the top of the page (Volumes / On shelf / On loan / Archived) double as that filter: click one to narrow the list, click it again (or **Clear**) to go back to everything. `/borrowed` and `/archived` still work as direct links into those filtered views.

- **Search** — the search bar filters by title, author and publisher as you type (debounced, so it waits for a pause before querying).
- **Tags** — click **+ Tags** to browse the tag vocabulary by frequency and add one as a filter; a book's tags are also clickable anywhere they appear (on a catalogue row or a book's detail page) to filter by that tag directly. Active tag filters show as removable chips.
- **Publisher / Language** — two dropdowns narrow the list further; both are populated from what's actually in your catalogue.
- **Sort** — by title, author, publisher, year, or recently added, ascending or descending.
- **Grid or list view** — toggle between cover-grid and a denser table-style list.

Every filter, the sort order, the view mode and the current page are all stored in the URL, so a filtered view can be bookmarked or shared as a link, and survives a page reload.

### 5. Borrowing and returning books

- Open a book's detail page and click **Lend this book**, enter the borrower's name, and confirm. The book's status changes to on loan and the borrower's name is shown on its card and detail page.
- To return it, click **Return** — either on the detail page or directly from a catalogue row.
- The book's status returns to *Available*.

### 6. Archiving books

Use the **Archived** status for books stored outside the library (e.g., in boxes in storage).

- Open a book's detail page and click **Archive**.
- To bring it back, click **Restore** — either on the detail page or directly from a catalogue row.

### 7. Editing or deleting a book

Open any book from its card, then:

- Click **Edit** to modify any field, including status.
- Click **···** (top right) → **Delete book…** and confirm in the dialog to permanently remove the book and its cover image.

### 8. Dark mode

Click the sun/moon icon in the top navigation to switch between light and dark. Without an explicit choice, the app follows your OS-level color scheme setting; the toggle's choice is remembered per-browser.

### 9. Changing language

Click **EN** or **ES** in the header. The change is immediate, with no page reload. See [Interface language](#interface-language).

---

## Features

- **Book catalogue** — Add, edit, delete books with title, author, publisher, dates, language, tags, and more
- **Unified filtering** — One catalogue view faceted by status (on shelf / on loan / archived), tags, publisher and language, with sort, pagination and shareable URLs
- **Cover images** — Upload covers manually, auto-fetch from Open Library, or fall back to a generated placeholder tinted from the book's title
- **OCR scanning** — Upload photos of books to extract metadata via Tesseract OCR
- **Dark mode** — Follows the OS setting by default, with a manual toggle
- **Flexible dates** — Supports year-only dates (e.g., "1605") for classics
- **Bilingual** — The whole interface in English and Spanish, with a switch in the header

## Project Structure

```text
babel/
├── backend/           # FastAPI + SQLite
│   ├── app/
│   │   ├── main.py        # App entry point
│   │   ├── database.py    # SQLAlchemy setup
│   │   ├── models.py      # Book model
│   │   ├── schemas.py     # Pydantic schemas
│   │   ├── errors.py      # API errors as codes (the UI translates them)
│   │   ├── routers/       # API endpoints
│   │   ├── services/      # OCR + cover services
│   │   ├── sync/          # Phone sync: merge, adb, session (see "Android app")
│   │   └── desktop.py     # macOS app launcher (pywebview)
│   ├── tests/             # pytest: sync merge and API
│   ├── tools/             # gen_ocr_fixtures.py (shared OCR test cases)
│   ├── pyproject.toml     # Python dependencies (uv)
│   └── Dockerfile
├── frontend/          # SvelteKit
│   ├── src/
│   │   ├── routes/        # Pages — /books is the unified catalogue;
│   │   │                  # /borrowed and /archived redirect into it
│   │   └── lib/
│   │       ├── components/    # BookCard, BookList, BookCover, TagInput, ...
│   │       ├── i18n/          # Translations (en.ts, es.ts) and t()
│   │       ├── coverPalette.ts  # Generated-cover tint palette
│   │       ├── api.ts          # Picks the backend: HTTP (desktop) or on-device (Android)
│   │       ├── backend/        # http.ts, and local/ (SQLite + OCR + sync for Android)
│   │       └── types.ts
│   ├── android/           # Capacitor project (generated, then edited)
│   └── Dockerfile
├── desktop/           # macOS app: build script, PyInstaller spec, icon
├── mobile/            # Android: build-apk.sh, install-on-phone.sh, icon script
├── data_library/      # Persisted data (git-ignored)
│   ├── db/babel.db        # SQLite database
│   └── uploads/covers/    # Cover images
├── docs/
│   ├── index.html         # Standalone project docs page (English)
│   ├── index.es.html      # Same page in Spanish
│   └── design-system.md   # Frontend design tokens & dark-theme notes
├── docker-compose.yml
├── README.md
└── README.es.md
```

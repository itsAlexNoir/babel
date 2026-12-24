import re
import unicodedata
from difflib import SequenceMatcher

from PIL import Image
import pytesseract

from ..isbn import find_isbn
from ..schemas import OCRResult


OCR_LANG = "spa+eng"

YEAR_RE = re.compile(r"\b(1[4-9]\d{2}|20[0-2]\d)\b")

# Phrases that appear on copyright / legal pages (matched on accent-free lowercase text).
COPYRIGHT_MARKERS = [
    "derechos reservados",
    "all rights reserved",
    "titulo original",
    "original title",
    "publicado originalmente",
    "originally published",
    "first published",
    "primera edicion",
    "first edition",
    "isbn",
    "deposito legal",
    "copyright",
]

# Labels for credits that are not the author: a © line under one of these
# belongs to the translator, the cover artist, etc.
TRANSLATOR_LABELS = ["traduccion", "traducido por", "translation", "translated by", "translator"]
OTHER_CREDIT_LABELS = [
    "imagen de portada", "imagen de cubierta", "portada", "cubierta",
    "cover image", "cover design", "cover art", "cover", "diseno", "design",
    "ilustracion", "illustration", "fotografia", "photograph", "photo",
    "formacion", "maquetacion", "composicion", "typesetting", "correccion",
]

LEGAL_SUFFIX_RE = re.compile(
    r",?\s*\b(?:s\.?\s*a\.?(?:\s*(?:de|pr|dc)\s*c\.?\s*v\.?)?|s\.?\s*l\.?(?:\s*u\.?)?|"
    r"inc\.?|ltd\.?|llc|gmbh|s\.?\s*p\.?\s*a\.?|s\.?\s*r\.?\s*l\.?)(?=\W|$).*$",
    re.IGNORECASE,
)
COMPANY_WORDS = [
    "editorial", "ediciones", "editores", "editions", "press", "publishing",
    "publishers", "books", "verlag", "group", "grupo", "libros",
]
COUNTRY_SUFFIX_RE = re.compile(
    r"\s+(?:espana|españa|mexico|méxico|argentina|chile|colombia|peru|perú|usa|uk)\s*$",
    re.IGNORECASE,
)

# "Copyright ©", "©", "(c)", and OCR misreadings such as "right O" or "Copyright o".
COPYRIGHT_HOLDER_RE = re.compile(
    r"^(?:.*?\b(?:copy)?right\b\s*(?:©|\(c\)|[o0]\b)?|\s*(?:©|\(c\)))\s*(?P<holder>.+)$",
    re.IGNORECASE,
)
# A line that starts with an "O" standing in for a misread ©, e.g. "O Inga Pellisa".
MISREAD_SYMBOL_RE = re.compile(r"^[O0©]\s+(?P<holder>[A-ZÁÉÍÓÚÑ].+)$")


def extract_text_from_image(image: Image.Image) -> str:
    """Run Tesseract OCR on a PIL Image and return the extracted text."""
    return pytesseract.image_to_string(image, lang=OCR_LANG)


def _fold(text: str) -> str:
    """Lowercase and strip accents, for keyword matching that tolerates OCR accents."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _clean_value(text: str) -> str:
    return text.strip().strip(" ,.;:-–—|]").strip()


def _tidy_name(name: str) -> str:
    """Turn OCR small-caps output like 'Aubrey MAGEE' into 'Aubrey Magee'."""
    words = []
    for word in name.split():
        letters = [c for c in word if c.isalpha()]
        mixed_caps = len(letters) > 1 and sum(c.isupper() for c in letters) > 1
        words.append(word.capitalize() if mixed_caps else word)
    return " ".join(words)


def _strip_years(text: str) -> str:
    return _clean_value(YEAR_RE.sub("", text))


def _value_after_label(lines: list[str], index: int, label_re: re.Pattern[str]) -> str | None:
    """Return the text after a label on the same line, or the next line if the label stands alone."""
    rest = _clean_value(label_re.sub("", lines[index], count=1))
    if len(rest) >= 2:
        return rest
    if index + 1 < len(lines):
        nxt = _clean_value(lines[index + 1])
        if nxt:
            return nxt
    return None


def is_copyright_page(raw_text: str) -> bool:
    folded = _fold(raw_text)
    hits = sum(1 for marker in COPYRIGHT_MARKERS if marker in folded)
    return hits >= 2 or ("©" in raw_text and hits >= 1)


def _is_company(text: str) -> bool:
    folded = _fold(text)
    return bool(LEGAL_SUFFIX_RE.search(text)) or any(
        re.search(rf"\b{w}\b", folded) for w in COMPANY_WORDS
    )


def _company_name(text: str) -> str:
    name = LEGAL_SUFFIX_RE.sub("", text)
    name = re.sub(r"^(?:editorial|ediciones|grupo)\s+", "", name, flags=re.IGNORECASE)
    name = COUNTRY_SUFFIX_RE.sub("", _strip_years(name))
    return _tidy_name(_clean_value(name))


def _credit_label(folded_line: str) -> str | None:
    """Classify a line as a credit label ('translator' / 'other') if it is one."""
    for label in TRANSLATOR_LABELS:
        if folded_line.startswith(label):
            return "translator"
    for label in OTHER_CREDIT_LABELS:
        if folded_line.startswith(label):
            return "other"
    return None


def parse_copyright_page(raw_text: str) -> OCRResult:
    """Extract fields from a copyright / legal page (Spanish or English)."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    folded = [_fold(line) for line in lines]
    result = OCRResult(raw_text=raw_text)

    # OCR mangles these labels ("Título OTigina]"), so match only their stable start.
    original_title_re = re.compile(r"^\s*(?:t[ií]tulo\s+o\S*|original\s+title)\s*:?", re.IGNORECASE)
    originally_by_re = re.compile(
        r"(?:publicad[oa]\s+originalmente\s+(?:por|en)|originally\s+published\s+(?:by|in))\s+(?P<rest>.+)",
        re.IGNORECASE,
    )

    company_candidates: list[str] = []
    website: str | None = None
    pending_label: str | None = None

    for i, (line, fline) in enumerate(zip(lines, folded)):
        if not result.original_title and original_title_re.match(fline):
            value = _value_after_label(lines, i, original_title_re)
            if value:
                result.original_title = value
            continue

        if match := originally_by_re.search(line):
            if years := YEAR_RE.findall(match.group("rest")):
                result.original_pub_date = result.original_pub_date or years[0]
            continue

        if not result.original_pub_date and "first published" in fline:
            if years := YEAR_RE.findall(line):
                result.original_pub_date = years[0]

        if not result.publishing_date and re.search(r"primera edicion|first edition|edicion:", fline):
            if years := YEAR_RE.findall(line):
                result.publishing_date = years[-1]

        if site := re.search(r"\bw{2,3}\s*\.\s*([a-z0-9-]+)\s*\.", fline):
            website = website or site.group(1)

        label = _credit_label(fline)
        if label:
            pending_label = label
            # "Traducción de Inga Pellisa" / "Translated by X" on a single line.
            if label == "translator" and not result.translator:
                inline = re.sub(r"^\S+(?:\s+(?:de|por|by))?", "", line, count=1, flags=re.IGNORECASE)
                inline = re.sub(r"^\s*(?:©|\(c\)|[O0]\s)", "", _clean_value(inline))
                if len(_clean_value(inline)) > 3:
                    result.translator = _tidy_name(_clean_value(inline))
                    pending_label = None
            continue

        holder_match = COPYRIGHT_HOLDER_RE.match(line) or MISREAD_SYMBOL_RE.match(line)
        if holder_match:
            holder = _strip_years(holder_match.group("holder"))
            holder = re.sub(r"^(?:©|\(c\)|[o0])\s+", "", holder, flags=re.IGNORECASE)
            if pending_label == "translator" and not result.translator:
                result.translator = _tidy_name(holder)
            elif pending_label is None:
                if _is_company(holder):
                    company_candidates.append(holder)
                elif not result.author and len(holder.split()) <= 5:
                    result.author = _tidy_name(holder)
            pending_label = None
            continue

        if _is_company(line) and not re.search(r"derechos|rights|permiso|permission", fline):
            company_candidates.append(line)
        pending_label = None

    if company_candidates:
        names = [_company_name(c) for c in company_candidates]
        names = [n for n in names if len(n) >= 3]
        if names:
            if website:
                # The publisher's own website is the most reliable hint; pick the closest name.
                def score(n: str) -> float:
                    compact = re.sub(r"[^a-z0-9]", "", _fold(n))
                    return SequenceMatcher(None, compact, website).ratio()
                result.publisher = max(names, key=score)
            else:
                result.publisher = names[0]

    if not result.original_pub_date or not result.publishing_date:
        years = sorted(set(YEAR_RE.findall(raw_text)))
        if years:
            result.publishing_date = result.publishing_date or years[-1]
            if len(years) >= 2:
                result.original_pub_date = result.original_pub_date or years[0]

    result.language = _detect_language(raw_text)
    result.isbn = find_isbn(raw_text)
    # A copyright page rarely shows the edition's own title; leave it for the user
    # rather than filling it with a legal notice.
    return result


def _detect_language(raw_text: str) -> str | None:
    text = _fold(raw_text)
    explicit = {
        "english": "English", "spanish": "Spanish", "espanol": "Spanish",
        "french": "French", "francais": "French", "german": "German",
        "deutsch": "German", "italian": "Italian", "italiano": "Italian",
        "portuguese": "Portuguese", "portugues": "Portuguese",
    }
    for pattern, lang in explicit.items():
        if re.search(rf"\b{pattern}\b", text):
            return lang
    markers = {
        "Spanish": ["derechos reservados", "edicion", "traduccion", "publicado", "impreso en"],
        "English": ["all rights reserved", "first published", "translated by", "printed in"],
    }
    scores = {lang: sum(m in text for m in ms) for lang, ms in markers.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None


def parse_book_data(raw_text: str) -> OCRResult:
    """Parse raw OCR text and attempt to extract structured book fields."""
    if is_copyright_page(raw_text):
        return parse_copyright_page(raw_text)

    lines = [line.strip() for line in raw_text.strip().splitlines() if line.strip()]

    result = OCRResult(raw_text=raw_text)

    if not lines:
        return result

    # Heuristic: the first prominent line is often the title
    result.title = lines[0] if lines else None

    # Look for author patterns: "by Author", "By Author Name"
    for i, line in enumerate(lines):
        by_match = re.match(r"^[Bb]y\s+(.+)$", line)
        if by_match:
            result.author = by_match.group(1).strip()
            break

    # If no "by" pattern, the second line is often the author
    if not result.author and len(lines) > 1:
        candidate = lines[1]
        # If it looks like a name (2-4 capitalized words, no numbers)
        if re.match(r"^[A-Z][a-z]+(?:\s+[A-Z]\.?\s*)?(?:\s+[A-Z][a-z]+){0,3}$", candidate):
            result.author = candidate

    # Look for publisher patterns
    publisher_keywords = [
        "press", "publishing", "publishers", "books", "editions",
        "editorial", "verlag", "ediciones", "edition",
    ]
    for line in lines:
        if any(kw in line.lower() for kw in publisher_keywords):
            result.publisher = line
            break

    # Extract year patterns (4-digit numbers between 1400 and 2029)
    years = YEAR_RE.findall(raw_text)
    if years:
        # If multiple years, smallest is likely original pub date, largest is edition
        sorted_years = sorted(set(years))
        if len(sorted_years) >= 2:
            result.original_pub_date = sorted_years[0]
            result.publishing_date = sorted_years[-1]
        else:
            result.publishing_date = sorted_years[0]

    result.language = _detect_language(raw_text)
    result.isbn = find_isbn(raw_text)

    return result


FIELDS = [
    "title", "original_title", "author", "translator", "publisher",
    "original_pub_date", "publishing_date", "language", "isbn",
]


def merge_texts(texts: list[str]) -> OCRResult:
    """Parse each recognised text on its own and merge the results.

    Parsing per text lets a cover photo supply the title while a copyright-page
    photo supplies the author, original title, and dates. Copyright-page results
    win for the fields they fill, since they are labelled explicitly there.
    The Android app has a TypeScript copy of this (frontend/src/lib/backend/local/ocr).
    """
    texts = [t for t in texts if t.strip()]
    parsed = [(is_copyright_page(t), parse_book_data(t)) for t in texts]
    parsed.sort(key=lambda item: not item[0])  # copyright pages first

    merged = OCRResult(raw_text="\n---\n".join(texts))
    for _, part in parsed:
        for field in FIELDS:
            if getattr(merged, field) is None and getattr(part, field) is not None:
                setattr(merged, field, getattr(part, field))
    return merged


def process_images(images: list[Image.Image]) -> OCRResult:
    """OCR each image, then merge what was read (see merge_texts)."""
    return merge_texts([extract_text_from_image(img) for img in images])

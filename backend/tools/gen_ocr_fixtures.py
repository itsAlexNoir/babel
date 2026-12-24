"""Write the test cases that keep the Android OCR parser identical to this one.

    cd backend && uv run python tools/gen_ocr_fixtures.py

The TypeScript parser (frontend/src/lib/backend/local/ocr/parser.ts) is a port
of app/services/ocr_service.py. This script runs the Python parser on a set of
texts and saves the answers; parity.test.ts checks the port gives the same
ones. Run it again after changing the Python parser or adding texts.
"""

import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.isbn import clean_isbn, find_isbn, isbn_search_term, is_valid_isbn, normalize_isbn  # noqa: E402
from app.services.ocr_service import (  # noqa: E402
    _detect_language, _fold, is_copyright_page, merge_texts, parse_book_data,
)

OUT = Path(__file__).resolve().parents[2] / "frontend/src/lib/backend/local/ocr/fixtures.json"

TEXTS = {
    "es_copyright_basic": """Título original: The Left Hand of Darkness
© Ursula K. Le Guin, 1969
© de la traducción: Matilde Horne, 1973
© Editorial Minotauro, S.A., 2005
Primera edición: marzo de 2005
Derechos reservados
ISBN 978-84-450-7447-4
""",
    "es_copyright_ocr_noise": """Título OTigina]: La tregua
Copyright O Mario BENEDETTI, 1960
Traducción de Inga Pellisa
Ediciones Alfaguara, S.A. España
www.alfaguara.com
Derechos reservados © 1999, Santillana
Primera edición: 1999
Depósito legal: M-12345-1999
""",
    "en_copyright_penguin": """First published in Great Britain in 1949 by Secker & Warburg
This edition published in Penguin Books 2000
Copyright © George Orwell, 1949
All rights reserved
Penguin Books Ltd
www.penguin.com
ISBN-10: 0-14-118776-1
Printed in England
""",
    "en_copyright_translated": """Originally published in Spanish as Cien años de soledad
Copyright © 1967 by Gabriel García Márquez
Translation copyright © 1970 by Gregory Rabassa
Translated by Gregory Rabassa
First Edition 1970
All rights reserved
Harper & Row, Publishers, Inc.
ISBN 0-06-011418-1
""",
    "es_publicado_originalmente": """Publicado originalmente en inglés por Random House en 1962
Copyright © 1962 Anthony BURGESS
Imagen de portada: Foto de Dave Alan
Traducido por Ana Nuño
Grupo Editorial Planeta, S. A. de C. V.
México
Primera edición: 2012
""",
    "es_two_companies_site": """© Anagrama, 2010
Editorial Anagrama S.A.
Pedró de la Creu, 58
Editorial Seix Barral
www.anagrama-ed.es
Derechos reservados
Primera edición: octubre de 2010
""",
    "es_translator_label_alone": """Traducción
Francisco Torres Oliver
© Herederos de Italo Calvino
Ediciones Siruela, S.L.
Edición: 2007
Título original: Il barone rampante
ISBN: 978-84-9841-110-0
""",
    "es_name_small_caps": """Copyright © Aubrey MAGEE 1998
All rights reserved
First published in 1998
Ediciones del Viento
""",
    "es_cover_simple": """El nombre de la rosa
Umberto Eco
Editorial Lumen
1980
""",
    "en_cover_by": """The Old Man and the Sea
by Ernest Hemingway
Scribner Publishing
1952
""",
    "en_cover_two_words": """Dune
Frank Herbert
Chilton Books
1965 2005
""",
    "cover_no_author": """CIEN AÑOS DE SOLEDAD
Edición conmemorativa
Real Academia Española
2007
""",
    "cover_many_years": """Orgullo y prejuicio
Jane Austen
Ediciones Cátedra
Edición 1813 - 1994 - 2012
""",
    "blank": "",
    "whitespace": "   \n \n\t\n",
    "single_line": "Rayuela",
    "formfeed_end": "Ficciones\nJorge Luis Borges\nEditorial Alianza\n1944\n\x0c",
    "formfeed_middle": "Título original: Ficciones\x0c© Jorge Luis Borges, 1944\nAlianza Editorial, S.A.\nDerechos reservados\n",
    "crlf": "Title Here\r\nAuthor Name\r\nSome Press\r\n1999\r\n",
    "isbn_only": "Algún libro\nISBN 9788437604947\n",
    "isbn_bad_check": "Libro\nISBN 978-84-376-0494-8\n",
    "french_text": "Le Petit Prince\nAntoine de Saint-Exupéry\nÉditions Gallimard\nFrançais 1943\n",
    "german_text": "Der Process\nFranz Kafka\nVerlag Die Schmiede\nDeutsch 1925\n",
    "portuguese": "Ensaio sobre a cegueira\nJosé Saramago\nEditorial Caminho\nportugues 1995\n",
    "copyright_marker_and_symbol": "© 2001 Alguien Más\nISBN 978-0-307-47472-8\n",
    "company_legal_suffixes": """© Penguin Random House Grupo Editorial, S.A.U.
Ediciones B, S.L.
Editorial Planeta SA España
Harper Collins Publishers LLC
Derechos reservados
Primera edición 2018
""",
    "accented_company": """© Editorial Perú, 2001
Ediciones Ñandú S.A. México
Derechos reservados © 2001
Primera edición: 2001
""",
    "translator_inline_en": """Copyright © 2015 Elena Ferrante
Translation by Ann Goldstein
Europa Editions
www.europaeditions.com
First edition 2015
All rights reserved
""",
    "original_title_next_line": """Título original
Pedro Páramo
© Juan Rulfo, 1955
Editorial RM
Derechos reservados
""",
    "cover_text_with_digits": """Fahrenheit 451
Ray Bradbury
Ballantine Books
1953
""",
    "es_first_edition_two_years": """Primera edición: marzo de 1998, reimpresión 2003
© Autor Ejemplo, 1998
Editorial Tusquets, S.A.
Derechos reservados
""",
    "en_first_published_two_years": """First published 1932, reprinted 1999
Copyright © Aldous Huxley
Chatto & Windus Ltd
All rights reserved
""",
    "es_originalmente_two_years": """Publicado originalmente por Gallimard en 1942 y 1947
© Albert Camus
Primera edición: 1996
Derechos reservados
""",
    "weird_unicode": "ÁÉÍÓÚ ñÑ ü\nÆgir Þórr\n© Søren Kierkegaard, 1843\nDerechos reservados\nEditorial Ørsted S.A.\n",
}

COMBOS = {
    "cover_plus_copyright": ["es_cover_simple", "es_copyright_basic"],
    "copyright_plus_cover_reversed": ["es_copyright_ocr_noise", "es_cover_simple"],
    "three_images": ["en_cover_by", "en_copyright_penguin", "blank"],
    "only_blank": ["blank", "whitespace"],
}

RATIOS = [
    ("alfaguara", "alfaguara"), ("alfaguara", "alfa"), ("anagramaed", "anagrama"),
    ("editorialanagrama", "anagrama"), ("seixbarral", "anagrama"), ("", ""), ("abc", ""),
    ("minotauro", "minotauro"), ("penguinbooks", "penguin"), ("xyz", "abc"),
    ("abcabcabc", "abc"), ("aaaa", "aa"), ("planeta", "planet"), ("random house", "randomhouse"),
]

ISBN_INPUTS = ["978-84-450-7447-4", "0-14-118776-1", " 9788437604947 ", "123", "", "  ", "ISBN 0-306-40615-2", "080442957X", "080442957x", "978 84 376 0494 7"]
ISBN_SEARCHES = ["ISBN 978-84", "9788437", "abcde", "12345", "isbn-13: 978-0", "El nombre", "1 2 3 4 5"]


def isbn_result(value):
    try:
        return {"ok": clean_isbn(value)}
    except ValueError as e:
        return {"error": str(e)}


def main() -> None:
    cases = []
    for name, text in TEXTS.items():
        cases.append({
            "name": name,
            "text": text,
            "is_copyright": is_copyright_page(text),
            "language": _detect_language(text),
            "fold": _fold(text),
            "parsed": parse_book_data(text).model_dump(),
        })
    combos = []
    for name, keys in COMBOS.items():
        texts = [TEXTS[k] for k in keys]
        combos.append({"name": name, "texts": texts, "merged": merge_texts(texts).model_dump()})
    data = {
        "cases": cases,
        "combos": combos,
        "ratios": [{"a": a, "b": b, "ratio": SequenceMatcher(None, a, b).ratio()} for a, b in RATIOS],
        "isbn": {
            "clean": [{"input": v, "result": isbn_result(v)} for v in ISBN_INPUTS],
            "find": [{"input": t, "result": find_isbn(t)} for t in TEXTS.values()],
            "search": [{"input": s, "result": isbn_search_term(s)} for s in ISBN_SEARCHES],
            "valid": [{"input": normalize_isbn(v), "result": is_valid_isbn(normalize_isbn(v))} for v in ISBN_INPUTS],
        },
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(cases)} texts, {len(combos)} merges)")


if __name__ == "__main__":
    main()

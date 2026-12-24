"""API errors as stable codes.

The backend never sends user-facing prose: it sends ``{"code": ..., **params}``
and the frontend translates it (see frontend/src/lib/i18n). Keep the codes in
sync with the ``error.*`` keys in the frontend dictionaries.
"""

from fastapi import HTTPException


def api_error(status_code: int, code: str, **params: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, **params})

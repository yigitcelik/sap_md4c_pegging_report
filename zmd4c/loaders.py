"""Girdi dosyalarini DataFrame olarak yukleyen yukleyiciler."""

from __future__ import annotations

import pandas as pd


def load_excel(path: str) -> pd.DataFrame:
    """Excel dosyasini (.xlsx/.xls) DataFrame olarak yukler."""
    return pd.read_excel(path)


def load_input(path: str) -> pd.DataFrame:
    """Uzantiya gore yukler: .numbers -> load_numbers, aksi halde Excel."""
    if str(path).lower().endswith(".numbers"):
        return load_numbers(path)
    return load_excel(path)


def load_numbers(path: str) -> pd.DataFrame:
    """Apple Numbers dosyasini DataFrame olarak yukler (opsiyonel bagimlilik)."""
    try:
        from numbers_parser import Document
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "Numbers dosyalari icin 'numbers-parser' gerekir: pip install numbers-parser"
        ) from exc
    doc = Document(path)
    table = doc.sheets[0].tables[0]
    rows = list(table.rows())
    if not rows:
        return pd.DataFrame()
    headers = [
        str(c.value).strip() if c.value is not None else f"col{i}"
        for i, c in enumerate(rows[0])
    ]
    data = []
    for row in rows[1:]:
        vals = [c.value for c in row]
        if all(v is None or (isinstance(v, str) and str(v).strip() == "") for v in vals):
            continue
        data.append(vals)
    if not data:
        return pd.DataFrame(columns=headers)
    df = pd.DataFrame(data, columns=headers[: len(data[0])])
    df.columns = [c.strip() if isinstance(c, str) else c for c in df.columns]
    return df

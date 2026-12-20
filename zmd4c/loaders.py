import pandas as pd
from typing import Optional

def load_excel(path: str) -> pd.DataFrame:
    """Excel dosyasını DataFrame olarak yükler."""
    return pd.read_excel(path)


def load_numbers(path: str) -> Optional[pd.DataFrame]:
    """Apple Numbers dosyasını DataFrame olarak yükler."""
    try:
        from numbers_parser import Document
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
    except ImportError:
        print("numbers-parser module not available. Install with 'pip install numbers-parser'")
        return None


def normalize_pyp(val) -> Optional[str]:
    if pd.isna(val) or val is None or str(val).strip() == "":
        return None
    return str(val).strip()


def is_empty(val) -> bool:
    return val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == ""


def clean_oge(val) -> str:
    """mip_oge değerini string olarak temizler (222222.0 → '222222')."""
    if pd.isna(val) or val is None:
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s
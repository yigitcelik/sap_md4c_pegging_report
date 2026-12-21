"""examples/golden altindaki ornek girdilerden referans ZMD4C ciktilarini uretir.

Kullanim:
    python scripts/regenerate_golden.py

Uretilen dosyalar tests/test_smoke.py::test_golden_zmd4c icin referanstir.
Referansi guncellemek regresyon korumasini gecici kaldirir; farklari
incelemeden commit'lemeyin.
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "examples" / "inputs"
GOLDEN_DIR = ROOT / "examples" / "golden"

DEFAULT_REFERENCE_DATE = datetime(2026, 12, 20)


def main() -> None:
    parser = argparse.ArgumentParser(description="Referans ZMD4C ciktilarini uretir")
    parser.add_argument(
        "--reference-date",
        default=DEFAULT_REFERENCE_DATE.strftime("%Y-%m-%d"),
        help="Referans tarihi (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--order",
        action="append",
        default=None,
        help="Uretilecek siparis; verilmezse cikislar.xlsx'teki tum siparisler",
    )
    args = parser.parse_args()

    from zmd4c import ZMD4CGenerator, clean_oge, load_input

    reference_date = datetime.strptime(args.reference_date, "%Y-%m-%d")

    cikislar = load_input(str(INPUTS / "cikislar.xlsx"))
    if args.order:
        orders = list(args.order)
    else:
        col = [c for c in cikislar.columns if str(c).lower() in ("mip_oge", "oge")]
        assert len(col) == 1, f"siparis kolonu belirsiz: {list(cikislar.columns)}"
        orders = sorted({clean_oge(v) for v in cikislar[col[0]] if clean_oge(v)})

    gen = ZMD4CGenerator(
        load_input(str(INPUTS / "girisler.xlsx")),
        cikislar,
        load_input(str(INPUTS / "depo.xlsx")),
        load_input(str(INPUTS / "bom.xlsx")),
        lead_times=load_input(str(INPUTS / "lead_times_ornek.xlsx")),
        reference_date=reference_date,
    )

    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for order in orders:
        if not re.fullmatch(r"[\w.-]+", order):
            print(f"ATLANDI {order}: dosya adi guvenli degil")
            continue
        try:
            result = gen.generate_for_order(order)
        except ValueError as exc:
            print(f"ATLANDI {order}: {exc}")
            continue
        out = GOLDEN_DIR / f"zmd4c_{order}.xlsx"
        result.to_excel(out, index=False)
        print(f"URETILDI {out.relative_to(ROOT)} ({len(result)} satir)")


if __name__ == "__main__":
    main()

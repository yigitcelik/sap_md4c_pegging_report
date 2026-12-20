"""ZMD4C pegging raporu komut satari arayuzu."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from . import load_input
from .generator import ZMD4CGenerator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ZMD4C Pegging Generator")
    parser.add_argument("--girisler", required=True, help="Girisler dosyasi (.xlsx/.xls/.numbers)")
    parser.add_argument("--cikislar", required=True, help="Cikislar dosyasi (.xlsx/.xls/.numbers)")
    parser.add_argument("--depo", required=True, help="Depo dosyasi (.xlsx/.xls/.numbers)")
    parser.add_argument("--bom", required=True, help="BOM dosyasi (.xlsx/.xls/.numbers)")
    parser.add_argument("--lead-times", required=True, help="Lead time dosyasi (.xlsx/.xls/.numbers)")
    parser.add_argument("--order", required=True, help="Siparis numarasi (mip_oge)")
    parser.add_argument(
        "--reference-date",
        default=None,
        help="Referans tarihi (YYYY-MM-DD). Verilmezse bugun kullanilir.",
    )
    parser.add_argument("--out", required=True, help="Cikti dosyasi (.xlsx)")
    return parser


def main() -> None:
    args = build_parser().parse_args()

    girisler = load_input(args.girisler)
    cikislar = load_input(args.cikislar)
    depo = load_input(args.depo)
    bom = load_input(args.bom)
    lead_times = load_input(args.lead_times)

    if args.reference_date:
        reference_date = datetime.strptime(args.reference_date, "%Y-%m-%d")
    else:
        reference_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    gen = ZMD4CGenerator(
        girisler,
        cikislar,
        depo,
        bom,
        lead_times=lead_times,
        reference_date=reference_date,
    )
    result = gen.generate_for_order(args.order)

    out_path = Path(args.out)
    if out_path.parent and not out_path.parent.exists():
        out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() not in (".xlsx", ".xls"):
        raise ValueError("Cikti dosyasi .xlsx veya .xls olmali: " + args.out)

    result.to_excel(out_path, index=False)
    print(f"ZMD4C raporu olusturuldu: {out_path}")


if __name__ == "__main__":
    main()

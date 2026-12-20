import argparse
import pandas as pd
from zmd4c import ZMD4CGenerator, load_excel
from datetime import datetime
import os


def main():
    parser = argparse.ArgumentParser(description='ZMD4C Pegging Generator')
    parser.add_argument('--girisler', required=True, help='Girisler dosyası (xlsx)')
    parser.add_argument('--cikislar', required=True, help='Cikislar dosyası (xlsx)')
    parser.add_argument('--depo', required=True, help='Depo dosyası (xlsx)')
    parser.add_argument('--bom', required=True, help='BOM dosyası (xlsx)')
    parser.add_argument('--lead-times', required=True, help='Lead times dosyası (xlsx)')
    parser.add_argument('--order', required=True, help='Sipariş numarası')
    parser.add_argument('--reference-date', required=True, help='Referans tarihi (YYYY-MM-DD)')
    parser.add_argument('--out', required=True, help='Çıktı dosyası (xlsx)')

    args = parser.parse_args()

    # Load data
    girisler = load_excel(args.girisler)
    cikislar = load_excel(args.cikislar)
    depo = load_excel(args.depo)
    bom = load_excel(args.bom)
    lead_times_df = load_excel(args.lead_times)

    # Convert reference date
    reference_date = datetime.strptime(args.reference_date, '%Y-%m-%d')

    # Create generator
    gen = ZMD4CGenerator(
        girisler, cikislar, depo, bom,
        lead_times=lead_times_df,
        reference_date=reference_date
    )

    # Generate report for order
    result = gen.generate_for_order(args.order)

    # Save result
    result.to_excel(args.out, index=False)

    print(f"ZMD4C raporu başarıyla oluşturuldu: {args.out}")

if __name__ == "__main__":
    main()
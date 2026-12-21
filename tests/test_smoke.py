"""Smoke + golden testleri (evals.json davranislarini karsilar)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

# Referans ciktisi bu tarih icin uretildi; stok/projeS bitis tarihleri
# reference_date'e bagli oldugundan testler sabit tarih kullanmali.
GOLDEN_REFERENCE_DATE = __import__("datetime").datetime(2026, 12, 20)

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "examples" / "inputs"
OUTPUTS = ROOT / "examples" / "outputs"


def test_import_package():
    from zmd4c import ZMD4CGenerator, load_excel, load_input

    assert ZMD4CGenerator is not None
    assert callable(load_excel)
    assert callable(load_input)


def test_cli_help():
    out = subprocess.run(
        [sys.executable, "-m", "zmd4c", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stderr
    assert "--order" in out.stdout


@pytest.mark.skipif(not INPUTS.exists(), reason="ornek girdiler yok")
def test_example_inputs_load():
    from zmd4c import load_input

    names = ("girisler.xlsx", "cikislar.xlsx", "depo.xlsx", "bom.xlsx", "lead_times_ornek.xlsx")
    for name in names:
        df = load_input(str(INPUTS / name))
        assert len(df) > 0, name + " bos"


def load_input_df(name: str):
    from zmd4c import load_input

    return load_input(str(INPUTS / name))


def _norm_series(series):
    """Sayisal/tarih/farkli formatli ayni degerleri esitleyen normalizasyon."""
    import datetime as _dt

    import pandas as _pd

    out = []
    for val in series.tolist():
        if val is None or (isinstance(val, float) and _pd.isna(val)) or str(val).strip() in ("", "NaT", "nan", "NaN"):
            out.append("")
            continue
        if isinstance(val, (_pd.Timestamp, _dt.datetime, _dt.date)):
            ts = _pd.Timestamp(val)
            out.append(ts.date().isoformat() if ts.normalize() == ts else ts.isoformat())
            continue
        try:
            f = float(val)
        except (TypeError, ValueError):
            out.append(str(val).strip())
            continue
        out.append(str(int(f)) if f == int(f) else repr(f))
    return out


def _generate(order: str):
    from zmd4c import ZMD4CGenerator, load_input

    gen = ZMD4CGenerator(
        load_input(str(INPUTS / "girisler.xlsx")),
        load_input(str(INPUTS / "cikislar.xlsx")),
        load_input(str(INPUTS / "depo.xlsx")),
        load_input(str(INPUTS / "bom.xlsx")),
        lead_times=load_input(str(INPUTS / "lead_times_ornek.xlsx")),
        reference_date=GOLDEN_REFERENCE_DATE,
    )
    return gen.generate_for_order(order)


GOLDEN_ORDER = "222222"

# Siparis girdide yoksa golden karsilastirmasi anlamsizlasir.
GOLDEN_REQUIRED_ORDERS = {GOLDEN_ORDER}


def _report_key(series_row) -> tuple:
    return tuple(series_row)


@pytest.mark.skipif(not INPUTS.exists(), reason="ornek girdiler yok")
def test_golden_zmd4c():
    """evals.json / basic_order_pegging: uretilen rapor referans cikti ile ayni olmali.

    Girdi dosyalari degistiginde bu test bilerek kirilir: once girdideki
    siparislerin hepsi icin rapor uretilir, sonra GOLDEN_REQUIRED_ORDERS
    guncellenir (boylece "girdi degisti ama golden hâlâ eski girdiyi kose"
    sessiz gecmez).
    """
    import pandas as pd

    from zmd4c import ZMD4CGenerator

    golden_path = OUTPUTS / f"zmd4c_{GOLDEN_ORDER}.xlsx"
    if not golden_path.exists():
        pytest.skip(f"referans cikti yok: {golden_path}")

    # Girdide golden'i uretilebilecek siparisler hâlâ var mi?
    cikislar = load_input_df("cikislar.xlsx")
    oge_col = [c for c in cikislar.columns if "oge" in c.lower()][0]
    orders_in_inputs = {
        str(v).replace(".0", "", 1) if str(v).endswith(".0") else str(v)
        for v in cikislar[oge_col]
    }
    missing_orders = GOLDEN_REQUIRED_ORDERS - orders_in_inputs
    assert not missing_orders, (
        f"Golden girdisi {GOLDEN_ORDER} siparisini bekliyor ama girdide yok: "
        f"{sorted(missing_orders)}. Once girdileri guncelleyip referansi yeniden uretin."
    )

    golden = pd.read_excel(golden_path)

    gir = load_input_df("girisler.xlsx")
    cik = cikislar
    dep = load_input_df("depo.xlsx")
    bom = load_input_df("bom.xlsx")
    lt = load_input_df("lead_times_ornek.xlsx")
    gen = ZMD4CGenerator(gir, cik, dep, bom, lead_times=lt, reference_date=GOLDEN_REFERENCE_DATE)
    result = gen.generate_for_order(GOLDEN_ORDER)

    assert list(result.columns) == list(golden.columns), (
        "Kolon semasi referans ile ayni degil: "
        f"uretilen={list(result.columns)} referans={list(golden.columns)}"
    )

    a = [_report_key(r) for r in zip(*[_norm_series(result[c]) for c in result.columns])]
    b = [_report_key(r) for r in zip(*[_norm_series(golden[c]) for c in golden.columns])]
    assert sorted(a) == sorted(b), (
        "Rapor icerigi referans ile ayni degil.\n"
        f"uretilen satir sayisi={len(a)} referans={len(b)}\n"
        f"sadece uretilende={sorted(set(a) - set(b))[:5]}\n"
        f"sadece referansta={sorted(set(b) - set(a))[:5]}"
    )


@pytest.mark.skipif(not INPUTS.exists(), reason="ornek girdiler yok")
def test_no_explosion_without_ara_cikis():
    """evals.json: stokla kapanan malzeme patlatilmaz (seviye atlamamali)."""
    try:
        result = _generate("222222")
    except ValueError:
        pytest.skip("siparis 222222 ornek girdilerde yok")
    assert result["seviye"].min() == 0

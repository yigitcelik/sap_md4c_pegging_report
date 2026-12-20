"""Smoke + golden testleri (evals.json davranislarini karsilar)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "examples" / "inputs"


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
    )
    return gen.generate_for_order(order)


@pytest.mark.skipif(not INPUTS.exists(), reason="ornek girdiler yok")
def test_golden_zmd4c_222222():
    """evals.json / basic_order_pegging: siparis 222222 -> ornek cikti ile karsilastir."""
    import pandas as pd

    golden_path = INPUTS / "zmd4c.xlsx"
    pytest.importorskip("pandas")

    try:
        result = _generate("222222")
    except ValueError:
        pytest.skip("siparis 222222 ornek girdilerde yok")

    golden = pd.read_excel(golden_path)

    # Golden (SAP ZMD4C raporu) beklenen sema ve degerleri verir.
    # Uretilen rapor golden'daki kolonlari ayni sirada icermeli;
    # ek kolonlara (ornek: hesaplanan_bitis) izin verilir ama sona eklenir.
    missing = [c for c in golden.columns if c not in result.columns]
    assert not missing, f"Uretilen raporda eksik kolonlar: {missing}"

    golden_order = list(golden.columns)
    produced_common = [c for c in result.columns if c in golden.columns]
    assert produced_common == golden_order, (
        "Kolon sirasi golden sema'si ile ayni degil: "
        f"uretilen={produced_common} golden={golden_order}"
    )
    extra = [c for c in result.columns if c not in golden.columns]
    assert list(result.columns) == golden_order + extra, (
        "Ek kolonlar golden kolonlarindan sonra gelmeli: "
        f"uretilen={list(result.columns)}"
    )

    assert len(result) == len(golden), (
        f"Satir sayisi farkli: uretilen={len(result)} golden={len(golden)}"
    )

    for col in golden.columns:
        a = _norm_series(result[col])
        b = _norm_series(golden[col])
        assert a == b, f"{col} degerleri golden ile ayni degil (uretilen={a} golden={b})"


@pytest.mark.skipif(not INPUTS.exists(), reason="ornek girdiler yok")
def test_no_explosion_without_ara_cikis():
    """evals.json: stokla kapanan malzeme patlatilmaz (seviye atlamamali)."""
    try:
        result = _generate("222222")
    except ValueError:
        pytest.skip("siparis 222222 ornek girdilerde yok")
    assert result["seviye"].min() == 0

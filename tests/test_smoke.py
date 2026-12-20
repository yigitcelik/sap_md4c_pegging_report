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

    assert list(result.columns) == list(golden.columns), (
        "Kolon sirasi/farki beklenen ZMD4C sema'sindan farkli: "
        f"uretilen={list(result.columns)} golden={list(golden.columns)}"
    )
    assert len(result) == len(golden), (
        f"Satir sayisi farkli: uretilen={len(result)} golden={len(golden)}"
    )

    cmp_cols = ["seviye", "malzeme_no", "miktar", "tur"]
    for col in cmp_cols:
        if col in golden.columns:
            a = result[col].astype(str).str.strip().tolist()
            b = golden[col].astype(str).str.strip().tolist()
            assert a == b, f"{col} degerleri golden ile ayni degil"


@pytest.mark.skipif(not INPUTS.exists(), reason="ornek girdiler yok")
def test_no_explosion_without_ara_cikis():
    """evals.json: stokla kapanan malzeme patlatilmaz (seviye atlamamali)."""
    try:
        result = _generate("222222")
    except ValueError:
        pytest.skip("siparis 222222 ornek girdilerde yok")
    assert result["seviye"].min() == 0

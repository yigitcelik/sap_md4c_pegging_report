import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "examples" / "inputs"


def test_import_package():
    import zmd4c
    from zmd4c import ZMD4CGenerator, load_excel

    assert ZMD4CGenerator is not None
    assert callable(load_excel)


def test_cli_help():
    out = subprocess.run(
        [sys.executable, "-m", "zmd4c.cli", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0
    assert "--order" in out.stdout


@pytest.mark.skipif(not INPUTS.exists(), reason="example inputs yok")
def test_example_inputs_load():
    from zmd4c import load_excel

    for name in ("girisler.xlsx", "cikislar.xlsx", "depo.xlsx", "bom.xlsx", "lead_times_ornek.xlsx"):
        df = load_excel(str(INPUTS / name))
        assert len(df) > 0, f"{name} bos"

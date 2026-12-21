"""Smoke + golden testleri (evals.json davranislarini karsilar)."""

from __future__ import annotations

import math
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

pytest.importorskip("pandas")

import pandas as pd  # noqa: E402

from zmd4c import ZMD4CGenerator, clean_oge, load_excel, load_input  # noqa: E402

# Referans ciktisi bu tarih icin uretildi; stok/projeS bitis tarihleri
# reference_date'e bagli oldugundan testler sabit tarih kullanmali.
GOLDEN_REFERENCE_DATE = datetime(2026, 12, 20)

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "examples" / "inputs"
OUTPUTS = ROOT / "examples" / "outputs"
GOLDEN = ROOT / "examples" / "golden"

GOLDEN_ORDER = "222222"

INPUT_FILES = (
    "girisler.xlsx",
    "cikislar.xlsx",
    "depo.xlsx",
    "bom.xlsx",
    "lead_times_ornek.xlsx",
)


# ---------------------------------------------------------------- yardımcilar


def load_input_df(name: str) -> pd.DataFrame:
    return load_input(str(INPUTS / name))


def order_column(df: pd.DataFrame, source: str) -> str:
    """Siparis alanini net sec: once tam ad, yoksa tek aday; belirsizse hata."""
    for exact in ("mip_oge", "oge"):
        if exact in df.columns:
            return exact
    candidates = [c for c in df.columns if "oge" in str(c).lower()]
    assert len(candidates) == 1, (
        f"{source} icinde siparis alani belirsiz, 'oge' iceren kolonlar: {candidates}"
    )
    return candidates[0]


def orders_in_inputs() -> set[str]:
    cikislar = load_input_df("cikislar.xlsx")
    return {clean_oge(v) for v in cikislar[order_column(cikislar, "cikislar")]}


def _norm_series(series: pd.Series) -> list[str]:
    """Ayni anlama gelen farkli formatlari (0 / 0.0 / Timestamp) esitler.

    Yalnizca gercek bos degerler (None/NaN/NaT/NA) bos string'e cevrilir;
    "nan"/"NaT" gibi METIN hucreler aynen karsilastirilir, boylece bir
    regresyonun str(NaN) sizdirmasi bos hucreyle maskelenmez.
    """
    out = []
    for val in series.tolist():
        if val is None:
            out.append("")
            continue
        try:
            if pd.isna(val):
                out.append("")
                continue
        except (TypeError, ValueError):  # ornek: liste/dict hucre
            pass
        if isinstance(val, pd.Timestamp):
            out.append(
                val.date().isoformat() if val.normalize() == val else val.isoformat()
            )
            continue
        if isinstance(val, (datetime, date)):
            ts = pd.Timestamp(val)
            out.append(
                ts.date().isoformat() if ts.normalize() == ts else ts.isoformat()
            )
            continue
        if isinstance(val, bool):
            out.append(str(int(val)))
            continue
        if isinstance(val, (int, float)):
            if isinstance(val, float) and not math.isfinite(val):
                out.append(repr(val))
            else:
                out.append(str(int(val)) if float(val) == int(val) else repr(float(val)))
            continue
        try:
            f = float(val)
        except (TypeError, ValueError):
            out.append(str(val).strip())
            continue
        if isinstance(val, str) and not str(val).strip():
            out.append("")
            continue
        out.append(str(int(f)) if f == int(f) else repr(f))
    return out


def _rows(df: pd.DataFrame) -> list[tuple]:
    return list(zip(*[_norm_series(df[c]) for c in df.columns]))


def _generate(order: str) -> pd.DataFrame:
    gen = ZMD4CGenerator(
        load_input_df("girisler.xlsx"),
        load_input_df("cikislar.xlsx"),
        load_input_df("depo.xlsx"),
        load_input_df("bom.xlsx"),
        lead_times=load_input_df("lead_times_ornek.xlsx"),
        reference_date=GOLDEN_REFERENCE_DATE,
    )
    return gen.generate_for_order(order)


# ------------------------------------------------------------------- smoke'lar


def test_import_package():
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


def test_example_inputs_load():
    for name in INPUT_FILES:
        path = INPUTS / name
        assert path.exists(), f"ornek girdi eksik: {path}"
        df = load_input(str(path))
        assert len(df) > 0, f"{name} bos"


# ------------------------------------------------------- el ile dogrulanabilir


def test_basic_order_pegging():
    """evals.json / basic_order_pegging — referans dosyaya bagimli degil.

    Beklenen degerler BOM'dan el ile hesaplandi (bom.xlsx, siparis 222222):
      AB-0000-0040 x3 -> AD-0000-0040 = 3*2 = 6, AD-0000-0050 = 3*4 = 12
      AD-0000-0040 x6 -> MP-0000-0040 = 6*3 = 18 (10 sastrm + 8 stok)
      MP-0000-0040 x10 -> MC-0000-0180 = 10*1 = 10
    PYP eslesmesi (munferit_toplu=1): depo AD-0000-0050 D partisi PYP1.
    """
    assert GOLDEN_ORDER in orders_in_inputs(), (
        f"siparis {GOLDEN_ORDER} cikislar.xlsx icinde yok; ornek girdiler degisti"
    )

    result = _generate(GOLDEN_ORDER)

    assert result["seviye"].min() == 0
    assert len(result) == 6

    def qty(level: str, material: str, source: str) -> float:
        rows = result[
            (result["seviye"] == level)
            & (result["malzeme_no"] == material)
            & (result["tur"] == source)
        ]
        assert len(rows) == 1, f"{level}/{material}/{source} tek satir olmali"
        return float(rows.iloc[0]["miktar"])

    assert qty(0, "AB-0000-0040", "plnsip") == 3
    assert qty(1, "AD-0000-0040", "uretsip") == 6
    assert qty(2, "MP-0000-0040", "sastrm") == 10
    assert qty(2, "MP-0000-0040", "stok") == 8
    assert qty(3, "MC-0000-0180", "sat") == 10
    assert qty(1, "AD-0000-0050", "projes") == 12


def test_early_vs_late_demand():
    """evals.json — 44deneme2'de AD-0000-0050 deposu PYP1 oldugu icin projeS."""
    result = _generate("44deneme2")
    row = result[result["malzeme_no"] == "AD-0000-0050"]
    assert len(row) == 1
    assert row.iloc[0]["tur"] == "projes"


def test_no_explosion_without_ara_cikis():
    """evals.json — stokla kapanan malzeme patlatilmaz, seviye 0'dan baslar."""
    result = _generate(GOLDEN_ORDER)
    stok_rows = result[result["tur"] == "stok"]
    assert len(stok_rows) >= 1
    # Stok satirlarinin altina inilmez: stok satiri yaprak seviyede kalmali
    assert result["seviye"].min() == 0
    assert set(result["seviye"]) <= {0, 1, 2, 3}


# --------------------------------------------------------------------- golden


def test_golden_zmd4c():
    """Uretilen rapor, gozden gecirilmis referans cikti ile birebir ayni olmali.

    Referans (examples/outputs/zmd4c_222222.xlsx) `python scripts/regenerate_golden.py`
    ile yeniden uretilir; kodu degistirdikten sonra referansi guncellemek
    regresyon korumasini gecici olarak kaldirir, bu yuzden farklar insan
    onayindan gecmelidir.
    """
    golden_path = GOLDEN / f"zmd4c_{GOLDEN_ORDER}.xlsx"
    assert golden_path.exists(), (
        f"Referans cikti bulunamadi: {golden_path}. "
        "Bu test sessizce atlanmamali; referans repoda commit'lenmis olmalidir "
        "(python scripts/regenerate_golden.py ile uretilir)."
    )

    assert GOLDEN_ORDER in orders_in_inputs(), (
        f"Referans {GOLDEN_ORDER} siparisini bekliyor ama girdide yok. "
        "Once girdileri guncelleyip referansi yeniden uretin."
    )

    golden = pd.read_excel(golden_path)
    result = _generate(GOLDEN_ORDER)

    assert list(result.columns) == list(golden.columns), (
        "Kolon semasi referans ile ayni degil: "
        f"uretilen={list(result.columns)} referans={list(golden.columns)}"
    )

    a = _rows(result)
    b = _rows(golden)
    assert len(b) > 0, f"Referans cikti bos/korup: {golden_path}"
    assert len(a) > 0, "Uretilen rapor bos"
    assert a == b, (
        "Rapor icerigi/sirasi referans ile ayni degil "
        "(kod mu degisti, girdi mi? girdi degistiyse referansi yeniden uretin).\n"
        f"uretilen satir sayisi={len(a)} referans={len(b)}\n"
        f"sadece uretilende={sorted(set(a) - set(b))[:5]}\n"
        f"sadece referansta={sorted(set(b) - set(a))[:5]}"
    )


def test_golden_up_to_date():
    """Commit'lenmis ornek ciktilar guncel girdilerle uretilenle ayni olmali.

    KOD degismisse ama referans/eser ciktilar eski girdileri yansitiyorsa bu
    test kirilir ve `python scripts/regenerate_golden.py` + tekrar calistirmayi
    soyluyor.
    """
    for order in (GOLDEN_ORDER, "44DENEME", "44deneme2"):
        expected = GOLDEN / f"zmd4c_{order}.xlsx"
        if not expected.exists():
            continue
        result = _generate(order)
        stale = _rows(result) != _rows(pd.read_excel(expected))
        artifact = OUTPUTS / f"zmd4c_{order}.xlsx"
        assert not stale, (
            f"{expected.name} guncel girdilerle uretilen raporla farkli. "
            "Kodu degistirdiyseniz farklari inceleyin, sonra "
            "`python scripts/regenerate_golden.py` calistirin."
        )
        if artifact.exists():
            assert _rows(pd.read_excel(artifact)) == _rows(result), (
                f"{artifact.name} bayat; ornek ciktilari yeniden uretin."
            )

---
name: zmd4c-pegging
description: "Generate hierarchical ZMD4C pegging reports from girisler, cikislar, depo and BOM data for a given order. Use when the user asks to create, generate or calculate a ZMD4C file, pegging report, material coverage tree, or needs allocation of supplies to demands with PYP and priority rules."
type: workflow
lifecycle: active
---

# ZMD4C Pegging — Hierarchical Material Coverage Report

Generate a multi-level pegging report (ZMD4C) that shows how a specific order’s requirements are covered by stock and receipts, following date priority, source priority and PYP matching rules.

## When to Use

- User provides `girisler`, `cikislar`, `depo`, `bom` files (Excel primary; Numbers optional) and asks for the ZMD4C of a specific order (`mip_oge`).

## CLI (preferred)

```bash
python -m zmd4c \
  --girisler examples/inputs/girisler.xlsx \
  --cikislar examples/inputs/cikislar.xlsx \
  --depo examples/inputs/depo.xlsx \
  --bom examples/inputs/bom.xlsx \
  --lead-times examples/inputs/lead_times_ornek.xlsx \
  --order 222222 --reference-date 2026-12-20 \
  --out examples/outputs/zmd4c_222222.xlsx
```

Python API lives in the `zmd4c` package (`zmd4c/__init__.py`). Behavioral evals are mirrored in `tests/test_smoke.py`.
- User wants to understand or regenerate the allocation logic that produces a ZMD4C-style hierarchical report.

## Core Workflow

1. Load the input tables with `zmd4c.load_input` (Excel `.xlsx`/`.xls` primary; `.numbers` optional via `load_numbers`).
2. Instantiate `ZMD4CGenerator(girisler_df, cikislar_df, depo_df, bom_df)`.
3. Call `generate_for_order(order_no)` — returns a DataFrame with columns:
   `seviye, malzeme_no, miktar, oge, pln_termin, ihtiyac_termin, tur, hesap_tayini, PYP, hesaplanan_bitis, gecikme_gun`.
4. Optionally export to Excel/Numbers.

## Lead Time / Finish Date Calculation

Pass optional `lead_times` (dict: malzeme_no → days) and `reference_date`:

```python
lead_times = {"AB-0000-0040": 5, "AD-0000-0040": 3, "MP-0000-0040": 2}
gen = ZMD4CGenerator(gir, cik, dep, bom, lead_times=lead_times, reference_date=datetime(2026, 12, 20))
```

- Leaf source finish = natural date only (`pln_termin` or `reference_date` for stock). Lead time is **not** added.
- Parent finish = max(children finishes) + own lead time
- Lead time is applied only when the material has lower-level components.
- `gecikme_gun` = max(0, hesaplanan_bitis − ihtiyac_termin)

## Key Rules (implemented in the script)

- **Source priority** (highest first):  
  1. ProjeS / Stok (depo)  
  2. Üretsip / SAStrm without own ara-çıkış  
  3. Üretsip / SAStrm with own ara-çıkış  
  4. SAT  
  5. plnsip
- Demands are processed earliest-date first.
- `munferit_toplu = 1` → source PYP must match demand PYP.
- Partial allocation is allowed.
- Lower BOM levels are exploded **only** when the covering order has at least one ara-çıkış (`sprzv`, `ik_iht`, `fu_iht` …). Stock-only coverage never explodes further.
- Ana çıkış types (`Sprs`, `Biriht`, `teslimat`, `Sekterakus`) do not count as “own exit” for priority.

## Package Location

The implementation lives in the `zmd4c` package at the repository root.

```python
from zmd4c import ZMD4CGenerator, load_input, load_excel, load_numbers

gir = load_input("examples/inputs/girisler.xlsx")
cik = load_input("examples/inputs/cikislar.xlsx")
dep = load_input("examples/inputs/depo.xlsx")
bom = load_input("examples/inputs/bom.xlsx")

gen = ZMD4CGenerator(gir, cik, dep, bom)
result = gen.generate_for_order("222222")
```

Numbers files are still supported with `load_numbers("girisler.numbers")` (requires the optional `numbers-parser` package).

## Common Issues

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Order not found | `mip_oge` stored as float | Use `clean_oge` (already handled) |
| Wrong PYP matching | `munferit_toplu` not 1 | Check source data |
| Missing lower levels | No ara-çıkış for that order | Expected behaviour |
| Duplicate stock lines | Aggregation key mismatch | Check type+oge+pyp key |

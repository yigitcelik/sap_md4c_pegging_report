#!/usr/bin/env python3
"""
ZMD4C Generator
================
Girisler, Cikislar, Depo ve BOM verilerinden belirli bir sipariş (mip_oge)
için hiyerarşik kapsama (pegging) raporu üretir.

Kurallar:
- Kaynak önceliği (yüksek → düşük):
  1. ProjeS (depo PYP dolu) / Stok (depo PYP boş)
  2. Kendisine çıkışı olmayan Üretsip / SAStrm
  3. Kendisine çıkışı olan Üretsip / SAStrm
  4. SAT
  5. plnsip
- "Kendisine çıkışı olan" kontrolü sadece Ara Çıkış türleri (sprzv, ik_iht, fj_iht) ile yapılır.
  Ana Çıkış türleri: Sprs, Biriht, teslimat, Sekterakus
  Ara Çıkış türleri → Girişler: üretsip, plnsip, sastrm, SAT
- İhtiyaçlar tarih sırasına göre (erken olan önce) kaynak alır.
- Kısmi atama yapılabilir.
- Münferit_toplu = 1 olan ihtiyaçlarda kaynak PYP’si sipariş PYP’si ile aynı olmalıdır.
- Alt seviye patlatma: Sadece o siparişe bağlı bir **ara çıkış** (sprzv, ik_iht, fj_iht vb.) varsa yapılır.
  Stokla kapanan veya ara çıkışı olmayan emirlerin altı patlatılmaz.
- Seviye 0 = istenen siparişin kendisi.
"""

from __future__ import annotations

import pandas as pd
from datetime import datetime
from collections import defaultdict
from typing import Optional, Union


def load_numbers(path: str) -> pd.DataFrame:
    """Apple Numbers dosyasını DataFrame olarak yükler (opsiyonel bağımlılık)."""
    try:
        from numbers_parser import Document
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "Numbers dosyaları için 'numbers-parser' gerekir: pip install numbers-parser"
        ) from exc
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


class ZMD4CGenerator:
    # Diyagramdan gelen sınıflandırma
    ANA_CIKIS_TYPES = {"sprs", "biriht", "teslimat", "sekterakus"}
    ARA_CIKIS_TYPES = {"sprzv", "ik_iht", "ik.iht", "fj_iht", "fj.iht"}
    GIRIS_FROM_ARA = {"uretsip", "plnsip", "sastrm", "sat"}

    def __init__(
        self,
        girisler_df: pd.DataFrame,
        cikislar_df: pd.DataFrame,
        depo_df: pd.DataFrame,
        bom_df: pd.DataFrame,
        lead_times: Optional[Union[dict, pd.DataFrame]] = None,
        reference_date: Optional[datetime] = None,
    ):
        self.girisler = girisler_df.copy()
        self.cikislar = cikislar_df.copy()
        self.depo = depo_df.copy()
        self.bom = bom_df.copy()
        # malzeme_no -> gün cinsinden üretim/tedarik süresi
        self.lead_times = self._parse_lead_times(lead_times)
        self.reference_date = reference_date or datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        self._prepare()

    @staticmethod
    def _parse_lead_times(lead_times: Optional[Union[dict, pd.DataFrame]]) -> dict:
        """lead_times'ı dict'e çevirir. DataFrame ise malzeme_no + lead_time kolonları bekler."""
        if lead_times is None:
            return {}
        if isinstance(lead_times, dict):
            return {str(k).strip(): int(v) for k, v in lead_times.items()}
        if isinstance(lead_times, pd.DataFrame):
            # Kolon adlarını normalize et
            df = lead_times.copy()
            df.columns = [c.lower().strip() for c in df.columns]
            mat_col = "malzeme_no" if "malzeme_no" in df.columns else df.columns[0]
            lt_col = None
            for cand in ("lead_time", "leadtime", "sure", "gun", "sure_gun", "lt"):
                if cand in df.columns:
                    lt_col = cand
                    break
            if lt_col is None and len(df.columns) >= 2:
                lt_col = df.columns[1]
            if lt_col is None:
                return {}
            result = {}
            for _, row in df.iterrows():
                mat = str(row[mat_col]).strip()
                try:
                    result[mat] = int(float(row[lt_col]))
                except (ValueError, TypeError):
                    pass
            return result
        return {}

    def _prepare(self):
        # turu/tur normalizasyonu (cikislar tek internal adla çalışsın)
        if "turu" not in self.cikislar.columns and "tur" in self.cikislar.columns:
            self.cikislar["turu"] = self.cikislar["tur"]
        if "tur" not in self.cikislar.columns and "turu" in self.cikislar.columns:
            self.cikislar["tur"] = self.cikislar["turu"]

        # PYP normalize
        for df in (self.girisler, self.cikislar, self.depo):
            for col in ("pyp", "PYP"):
                if col in df.columns:
                    df[col] = df[col].apply(normalize_pyp)

        # Tarihler
        if "pln_termin" in self.girisler.columns:
            self.girisler["pln_termin"] = pd.to_datetime(
                self.girisler["pln_termin"], errors="coerce"
            )
        if "iht_tarihi" in self.cikislar.columns:
            self.cikislar["iht_tarihi"] = pd.to_datetime(
                self.cikislar["iht_tarihi"], errors="coerce"
            )

        # Mutlak miktar
        self.cikislar["miktar_abs"] = self.cikislar["miktar"].abs()

        # BOM haritası: parent → [(child, qty_per), ...]
        self.bom_map: dict[str, list[tuple[str, float]]] = defaultdict(list)
        level_stack: dict[int, str] = {}
        for _, row in self.bom.iterrows():
            lvl = float(row["seviye"]) if not is_empty(row["seviye"]) else 0.0
            mat = str(row["malzeme_no"]).strip()
            qty = float(row["miktar"]) if not is_empty(row["miktar"]) else 1.0
            if lvl == 0:
                level_stack = {0: mat}
            else:
                parent_lvl = int(lvl) - 1
                parent = level_stack.get(parent_lvl)
                if parent:
                    self.bom_map[parent].append((mat, qty))
                level_stack[int(lvl)] = mat

    @staticmethod
    def get_source_priority(source_type: str, has_own_exit: bool = False) -> int:
        """Düşük sayı = yüksek öncelik."""
        st = (source_type or "").lower()
        if st in ("projes", "stok"):
            return 1
        if st in ("uretsip", "sastrm"):
            return 2 if not has_own_exit else 3
        if st == "sat":
            return 4
        if st == "plnsip":
            return 5
        return 9

    def has_exit_for_order(self, mip_oge) -> bool:
        """Sadece ara çıkış türleri (sprzv, ik_iht, fj_iht) 'kendisine çıkışı olan' sayılır."""
        oge = clean_oge(mip_oge)
        if not oge:
            return False
        mask = self.cikislar["mip_oge"].apply(clean_oge).eq(oge)
        if not mask.any():
            return False
        turu_col = "turu" if "turu" in self.cikislar.columns else "tur"
        related_turus = self.cikislar.loc[mask, turu_col].astype(str).str.lower().str.strip()
        return related_turus.isin(self.ARA_CIKIS_TYPES).any()

    def allocate_all(self) -> dict:
        """
        Tüm malzemeler için global atama yapar.
        Dönüş: {(malzeme, demand_index): [allocation_dict, ...]}
        """
        allocations: dict = defaultdict(list)

        materials = (
            set(self.cikislar["malzeme_no"].astype(str))
            | set(self.girisler["malzeme_no"].astype(str))
            | set(self.depo["malzeme_no"].astype(str))
        )

        for mat in materials:
            demands = self.cikislar[self.cikislar["malzeme_no"].astype(str) == mat].copy()
            if demands.empty:
                continue
            demands = demands.sort_values("iht_tarihi").reset_index(drop=True)

            supplies: list[dict] = []

            # Depo (en yüksek öncelik)
            depo_rows = self.depo[self.depo["malzeme_no"].astype(str) == mat]
            for _, r in depo_rows.iterrows():
                pyp = normalize_pyp(r.get("PYP") or r.get("pyp"))
                stype = "projes" if pyp else "stok"
                supplies.append(
                    {
                        "type": stype,
                        "priority": 1,
                        "qty": float(r["miktar"]),
                        "remaining": float(r["miktar"]),
                        "oge": None,
                        "pln_termin": None,
                        "pyp": pyp,
                        "source": "depo",
                    }
                )

            # Girişler
            gir_rows = self.girisler[self.girisler["malzeme_no"].astype(str) == mat]
            for _, r in gir_rows.iterrows():
                oge = r.get("mip_oge")
                has_exit = self.has_exit_for_order(oge)
                stype = str(r["tur"]).lower() if not is_empty(r["tur"]) else "unknown"
                prio = self.get_source_priority(stype, has_exit)
                pyp = normalize_pyp(r.get("pyp") or r.get("PYP"))
                supplies.append(
                    {
                        "type": stype,
                        "priority": prio,
                        "qty": float(r["miktar"]),
                        "remaining": float(r["miktar"]),
                        "oge": oge,
                        "pln_termin": r.get("pln_termin"),
                        "pyp": pyp,
                        "source": "giris",
                    }
                )

            # Öncelik + tarih
            supplies.sort(key=lambda s: (s["priority"], s["pln_termin"] or datetime.max))

            # Tarih sırasına göre ihtiyaçlara ata
            for d_idx, d_row in demands.iterrows():
                need = float(d_row["miktar_abs"])
                demand_pyp = normalize_pyp(d_row.get("PYP") or d_row.get("pyp"))
                munferit = d_row.get("munferit_toplu")
                require_pyp = not is_empty(munferit) and float(munferit) == 1.0

                for s in supplies:
                    if need <= 0:
                        break
                    if s["remaining"] <= 0:
                        continue
                    if require_pyp and s["pyp"] != demand_pyp:
                        continue
                    alloc = min(need, s["remaining"])
                    if alloc > 0:
                        allocations[(mat, d_idx)].append(
                            {
                                "source": s,
                                "qty": alloc,
                                "demand_row": d_row,
                            }
                        )
                        s["remaining"] -= alloc
                        need -= alloc

        return allocations

    def generate_for_order(self, order_no: str) -> pd.DataFrame:
        """Belirtilen sipariş için ZMD4C DataFrame'i üretir."""
        order_no = clean_oge(order_no)

        order_rows = self.girisler[
            self.girisler["mip_oge"].apply(clean_oge) == order_no
        ]
        if order_rows.empty:
            raise ValueError(f"Sipariş bulunamadı: {order_no}")

        order = order_rows.iloc[0]
        top_mat = str(order["malzeme_no"]).strip()
        top_qty = float(order["miktar"])
        top_pyp = normalize_pyp(order.get("pyp") or order.get("PYP"))
        top_tur = str(order["tur"]).lower() if not is_empty(order["tur"]) else "plnsip"
        top_pln = order.get("pln_termin")

        allocations = self.allocate_all()

        # Üst seviye ihtiyaç termini: plan tarihinden sonra veya en geç eşleşen talep
        top_demands = self.cikislar[
            (self.cikislar["malzeme_no"].astype(str) == top_mat)
            & (self.cikislar["miktar_abs"] == top_qty)
        ].copy()
        top_ihtiyac_termin = None
        if not top_demands.empty:
            if pd.notna(top_pln):
                later = top_demands[top_demands["iht_tarihi"] >= top_pln]
                if not later.empty:
                    top_ihtiyac_termin = later.sort_values("iht_tarihi").iloc[0][
                        "iht_tarihi"
                    ]
            if top_ihtiyac_termin is None:
                top_ihtiyac_termin = top_demands.sort_values("iht_tarihi").iloc[-1][
                    "iht_tarihi"
                ]

        results: list[dict] = []

        def add_row(
            seviye,
            malzeme,
            miktar,
            oge,
            pln_termin,
            ihtiyac_termin,
            tur,
            hesap_tayini,
            pyp,
            hesaplanan_bitis=None,
        ):
            gecikme = None
            if hesaplanan_bitis is not None and ihtiyac_termin is not None and pd.notna(ihtiyac_termin):
                delta = (hesaplanan_bitis - ihtiyac_termin).days
                gecikme = delta if delta > 0 else 0
            results.append(
                {
                    "seviye": seviye,
                    "malzeme_no": malzeme,
                    "miktar": miktar,
                    "oge": clean_oge(oge) if not is_empty(oge) else None,
                    "pln_termin": pln_termin,
                    "ihtiyac_termin": ihtiyac_termin,
                    "tur": tur,
                    "hesap_tayini": hesap_tayini if not is_empty(hesap_tayini) else None,
                    "PYP": pyp if not is_empty(pyp) else None,
                    "hesaplanan_bitis": hesaplanan_bitis,
                    "gecikme_gun": gecikme,
                }
            )

        def get_lead_time(mat: str) -> int:
            return int(self.lead_times.get(str(mat).strip(), 0))

        def base_finish(src: dict, malzeme: str) -> datetime:
            """Kaynağın kendi doğal bitiş tarihi."""
            if src["type"] in ("projes", "stok"):
                return self.reference_date
            pln = src.get("pln_termin")
            if pln is not None and pd.notna(pln):
                return pln
            return self.reference_date

        # Seviye 0 — önce alt seviyeleri hesapla, sonra kendi bitişini belirle
        hesap = "Q" if top_pyp else None

        def explode(parent_mat: str, parent_qty: float, parent_oge: str, level: float, parent_ihtiyac):
            """Alt seviyeleri patlatır. (latest_finish, rows) döner."""
            rows = []
            child_finishes = []

            for child_mat, qty_per in self.bom_map.get(parent_mat, []):
                req_qty = parent_qty * qty_per

                child_demands = self.cikislar[
                    (self.cikislar["malzeme_no"].astype(str) == child_mat)
                    & (self.cikislar["mip_oge"].apply(clean_oge) == clean_oge(parent_oge))
                ]
                ihtiyac_termin = (
                    child_demands.iloc[0]["iht_tarihi"] if not child_demands.empty else None
                )

                covered_map: dict = defaultdict(lambda: {"qty": 0.0, "source": None})
                for (mat, _), alloc_list in allocations.items():
                    if mat != child_mat:
                        continue
                    for a in alloc_list:
                        if clean_oge(a["demand_row"].get("mip_oge")) == clean_oge(parent_oge):
                            src = a["source"]
                            key = (
                                src["type"],
                                clean_oge(src.get("oge")),
                                str(src.get("pyp") or ""),
                            )
                            covered_map[key]["qty"] += a["qty"]
                            if covered_map[key]["source"] is None:
                                covered_map[key]["source"] = src

                def display_key(item):
                    return 2 if item[0][0] in ("projes", "stok") else 1

                for key, info in sorted(covered_map.items(), key=display_key):
                    if req_qty <= 0:
                        break
                    use_qty = min(req_qty, info["qty"])
                    if use_qty <= 0:
                        continue
                    src = info["source"]
                    tur = src["type"]
                    oge = src.get("oge")
                    pln = src.get("pln_termin")
                    pyp = src.get("pyp")
                    hesap_row = "Q" if pyp else None

                    sub_rows = []
                    exploded = False
                    if oge and self.bom_map.get(child_mat):
                        has_ara = self.cikislar[
                            (self.cikislar["mip_oge"].apply(clean_oge) == clean_oge(oge))
                            & (self.cikislar["turu"].astype(str).str.lower().str.strip().isin(self.ARA_CIKIS_TYPES))
                        ].shape[0] > 0
                        if has_ara:
                            sub_finish, sub_rows = explode(child_mat, use_qty, oge, level + 1.0, ihtiyac_termin)
                            # Alt seviyesi var → en geç alt bitiş + kendi lead time
                            row_finish = sub_finish + pd.Timedelta(days=get_lead_time(child_mat))
                            exploded = True
                    if not exploded:
                        # Yaprak seviye → sadece doğal bitiş (pln_termin veya referans), lead time ekleme
                        row_finish = base_finish(src, child_mat)

                    # Bu satırı ekle
                    gecikme = None
                    if row_finish is not None and ihtiyac_termin is not None and pd.notna(ihtiyac_termin):
                        delta = (row_finish - ihtiyac_termin).days
                        gecikme = delta if delta > 0 else 0
                    row = {
                        "seviye": level,
                        "malzeme_no": child_mat,
                        "miktar": use_qty,
                        "oge": clean_oge(oge) if not is_empty(oge) else None,
                        "pln_termin": pln,
                        "ihtiyac_termin": ihtiyac_termin,
                        "tur": tur,
                        "hesap_tayini": hesap_row if not is_empty(hesap_row) else None,
                        "PYP": pyp if not is_empty(pyp) else None,
                        "hesaplanan_bitis": row_finish,
                        "gecikme_gun": gecikme,
                    }
                    rows.append(row)
                    rows.extend(sub_rows)  # alt satırlar hemen ardından
                    child_finishes.append(row_finish)
                    req_qty -= use_qty

            latest = max(child_finishes) if child_finishes else self.reference_date
            return latest, rows

        # Alt ağacı hesapla
        children_latest, child_rows = explode(top_mat, top_qty, order_no, 1.0, top_ihtiyac_termin)
        if child_rows:
            # Alt seviyesi var → en geç alt bitiş + kendi lead time
            top_finish = children_latest + pd.Timedelta(days=get_lead_time(top_mat))
        else:
            # Yaprak → sadece pln_termin
            top_finish = top_pln if top_pln is not None and pd.notna(top_pln) else self.reference_date

        top_row = {
            "seviye": 0.0,
            "malzeme_no": top_mat,
            "miktar": top_qty,
            "oge": order_no,
            "pln_termin": top_pln,
            "ihtiyac_termin": top_ihtiyac_termin,
            "tur": top_tur,
            "hesap_tayini": hesap,
            "PYP": top_pyp,
            "hesaplanan_bitis": top_finish,
            "gecikme_gun": (top_finish - top_ihtiyac_termin).days if top_ihtiyac_termin is not None and pd.notna(top_ihtiyac_termin) and (top_finish - top_ihtiyac_termin).days > 0 else 0,
        }

        all_rows = [top_row] + child_rows
        return pd.DataFrame(all_rows)

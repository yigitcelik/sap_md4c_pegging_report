# SAP MD4C Pegging Raporu Üretici

Bu proje, ZMD4C pegging algoritmasını uygulayan bir araçtır. Girisler, Cikislar, Depo ve BOM verilerinden belirli bir sipariş için hiyerarşik kapsama (pegging) raporu üretir.

## Kurulum

```bash
pip install -r requirements.txt
```

## Kullanım

```bash
python -m zmd4c \
  --girisler examples/inputs/girisler.xlsx \
  --cikislar examples/inputs/cikislar.xlsx \
  --depo examples/inputs/depo.xlsx \
  --bom examples/inputs/bom.xlsx \
  --lead-times examples/inputs/lead_times_ornek.xlsx \
  --order 222222 \
  --reference-date 2026-12-20 \
  --out examples/outputs/zmd4c_222222.xlsx
```

Testler:

```bash
pip install pytest
python -m pytest tests -q
```

## Girdi Dosyaları

| Dosya | Açıklama |
|---|---|
| girisler.xlsx | Giriş emirleri (uretsip, plnsip, sastrm, SAT) |
| cikislar.xlsx | Çıkış emirleri (sprs, biriht, teslimat, sekterakus, sprzv, ik_iht, fu_iht) |
| depo.xlsx | Stok verileri |
| bom.xlsx | BOM (Bill of Materials) verileri |
| lead_times_ornek.xlsx | Malzeme başına üretim/tedarik süresi |

## Kurallar

- Kaynak önceliği (yüksek → düşük):
  1. ProjeS (depo PYP dolu) / Stok (depo PYP boş)
  2. Kendisine çıkışı olmayan Üretsip / SAStrm
  3. Kendisine çıkışı olan Üretsip / SAStrm
  4. SAT
  5. plnsip
- "Kendisine çıkışı olan" kontrolü sadece Ara Çıkış türleri (sprzv, ik_iht, fu_iht) ile yapılır.
  Ana Çıkış türleri: Sprs, Biriht, teslimat, Sekterakus
  Ara Çıkış türleri → Girişler: üretsip, plnsip, sastrm, SAT
- İhtiyaçlar tarih sırasına göre (erken olan önce) kaynak alır.
- Kısmi atama yapılabilir.
- Münferit_toplu = 1 olan ihtiyaçlarda kaynak PYP’si sipariş PYP’si ile aynı olmalıdır.
- Alt seviye patlatma: Sadece o siparişe bağlı bir **ara çıkış** (sprzv, ik_iht, fu_iht vb.) varsa yapılır.
  Stokla kapanan veya ara çıkışı olmayan emirlerin altı patlatılmaz.
- Seviye 0 = istenen siparişin kendisi.

## Örnek dosyaların yeri

| Klasör | İçerik |
|---|---|
| `examples/inputs/` | Girdi örnekleri (girisler, cikislar, depo, bom, lead_times) |
| `examples/golden/` | Testlerin karşılaştırdığı, gözden geçirilmiş referans çıktılar |
| `examples/outputs/` | CLI ile üretilmiş örnek çıktılar |

Referansı yeniden üretmek için:

```bash
python scripts/regenerate_golden.py
```

Kodda iş kuralı değiştirdiyseniz çıkan farkları **incelemeden** referansı
güncellemeyin; `test_golden_zmd4c` o durumda bilerek kırılır.

## Geliştirme

Bu proje, zmd4c-pegging skill'ının bir parçasıdır. Daha fazla bilgi için [SKILL.md](skill/SKILL.md) dosyasına bakabilirsiniz.
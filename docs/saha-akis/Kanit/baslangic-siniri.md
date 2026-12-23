# Günün ilk dakikası ve tarama metni

İkinci incelemede bulunan iki hata ve onlara bitişik sınırlar. Bütün günler sentetiktir. Bu düzeltme turu sonradan bağımsız incelemeden geçti, kapsamı [sürüm notundadır](../SURUM.md#bağımsız-incelemenin-kapsamı).

## Bulgular

1. **İlk dakikada çıkan hazır araç.** Gün 06:00–18:00. L1 baştan hazır, G1 06:00'da hazırlıksız başlar. Motor doğru atar: L1 06:00'da çıkar. Denetim, L1'in hazır hattındaki sıfır dakikalık duruşunu (06:00–06:00) atladığı için onu yerinde görmüyor, `bos_yedek` ve `dakika_sirasi` diyerek doğru kaydı reddediyordu. Komut ve gecikme taraması bu yüzden hata veriyordu.
2. **Azalan aksama.** Bir araç geç gelince daha az görev aksıyorsa metin bunu söylemiyordu.
3. **Aynı yer numarası.** Bitişik sınırlar taranırken bulundu. İki araç hazır hattında yalnız tek bir dakikada karşılaşıyorsa (biri o dakikada girip çıkıyor ya da biri girerken öteki aynı dakikada çıkıyor), ikisine aynı yer numarası yazılmış bozuk kayıt kabul edilebiliyordu. Kökü benzerdir: aralık karşılaştırması tek dakikalık karşılaşmayı görmüyordu.

## Aynı test, iki kod

Komut, `tests` klasöründe: `python -B -X utf8 -m unittest -v test_akis_sinir`

| | Önce | Sonra |
|---|---|---|
| Çıkış kodu | 1 | 0 |
| Sonuç | 23 testin 21'i kaldı | 23 test, `OK` |
| `akis_denetim.py` | `ec937c13ee91dbea` | `cae23b3ded07eb5f` |
| `akis_karar.py` | `2bb6b6ae89780808` | `3c6cf095b2b185c5` |
| `akis.py` (motor) | `48be566f6a640e98` | `48be566f6a640e98` |
| `test_akis_sinir.py` | `c8341c29b9cf9d1d` | `c8341c29b9cf9d1d` |
| `saha-akis` komutu, 1. bulgunun günü | çıkış 2, kayıt yok | çıkış 0, kayıt `4fd06c5619730d9d` |
| `saha-akis-dogrula` | çıkış 2 | çıkış 0, bayt bayt aynı |

Eski kodda geçen 2 test, eski denetimin de doğru reddettiği bozuk kayıtlardır. Kalan her testin hata satırı: [baslangic-siniri.json](baslangic-siniri.json). Günün girdisi: [baslangic-siniri-girdi.json](baslangic-siniri-girdi.json).

## Değişen yer

- `akis_denetim.py:79`: sıfır dakikalık duruş da kayda girer. Koşul gevşetilmedi: gün başında yerinde sayılmak için araç yine baştan hazır olmalıdır.
- `akis_denetim.py:391` ve `akis_denetim.py:432`: yer numarası olay sırasıyla izlenir, tutulan numaraya giren reddedilir.
- `akis_karar.py:247`: artış, azalış ve sayı aynıyken değişen görev ayrı yazılır.

Azalış örneği, elle çözülen günden: "L2 geç kalınca önerilen düzende aksayan görev sayısı artmıyor, şu gecikmelerde azalıyor: 51–60 dk (aksayan görev yok). 60 dakikaya kadar her dakika denendi."

## Bitişik sınırlar

Birkaç dakikalık günlerde görevlerin bütün birleşimleri kuruldu: bir ve iki hazır araç, yedek, hazırlık 0 ve 1, eş saatli görev, bir dakikada dönüp yeniden kalkış, son dakikada kalkış. Sıkışık günlerde bunlara gelen araçlar, dar hazır hattı ve zincir eklenir. Her günde motorun seçimi ayrı yazılmış tam aramayla, izi denetimle karşılaştırıldı.

| Günler | Gün | Görev | İlk dakikada çıkan araç | Şimdi ret veya fark | Önceki denetimin haksız reddi |
|---|---|---|---|---|---|
| 1 görev, 06:00 | 90 | 90 | 30 | 0 | 30 |
| 2 görev, 06:00 | 989 | 1978 | 649 | 0 | 559 |
| 3 görev, 06:00 | 2478 | 7434 | 2340 | 0 | 1824 |
| 2 görev, 4 dk | 3180 | 6360 | 1576 | 0 | 1416 |
| 2 görev, 00:00 | 989 | 1978 | 649 | 0 | 559 |
| 2 görev, 24:00 bitiş | 989 | 1978 | 649 | 0 | 559 |
| ilk dakika, sıkışık | 6000 | 40771 | 3903 | 0 | 3509 |
| **Toplam** | **14715** | 60589 | 9796 | **0** | 8456 |

Motorun kaydı 0 günde değişti: karar kuralı aynıdır.

**Bozuk kayıtlar.** 1800 sıkışık günün doğru kayıtları tek tek bozuldu. Hepsi reddedilmelidir.

| Bozma | Denenen | Şimdi kabul edilen | Önce kabul edilen |
|---|---|---|---|
| Bir dakika kayan yer değişimi | 98114 | 0 | 0 |
| Birlikte duranlara aynı numara, sıfır dakikalık duruş | 614 | 0 | 59 |
| Birlikte duranlara aynı numara | 7588 | 0 | 32 |
| İlk karşılanan görev açık bırakıldı | 1783 | 0 | 0 |

## Sınır

- Tarama bu gün biçimleriyle sınırlıdır, bütün girdiler için kanıt değildir.
- Motor ve tam arama aynı kural metninden yazıldı. Kuralın sahaya uygunluğu burada sınanmaz.

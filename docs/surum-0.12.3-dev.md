# Simulation Studio Pro 0.12.3-dev

Geliştirme sürümü, 29.12.2026. Önceki yayın 0.6.8'dir. Bütün örnekler uydurma veriyle çalışır.

Bu sürümle proje [MIT lisansına](../LICENSE) geçti.

## 0.6.8'e göre ne eklendi?

| Komut | Ne yapar? | Kılavuz |
|---|---|---|
| `firsat` | CSV veya XLSX dosyanızdan hangi simülasyonların kurulabileceğini ölçerek bulur | [firsat.md](../simulation-studio-pro/references/firsat.md) |
| `model` | Sözle anlatılan geliş, süre, ekip ve vardiyadan model kurar | [model.md](../simulation-studio-pro/references/model.md) |
| `canli` | Modeli 3B sayfaya çevirir, hat kapatma ve ekip eklemeyi tarayıcıda dener. [Örneği açın](https://obzeybek-web.github.io/simulation-studio-pro/canli/) | [canli.md](../simulation-studio-pro/references/canli.md) |
| `eniyi` | Hedefi tutan en düşük maliyetli düzeni arar | [eniyi.md](../simulation-studio-pro/references/eniyi.md) |
| `atolye`, `atolye-sina`, `karne` | Atölye formundan gelecek ayın aksama olasılığını kestirir, geçmişle sınar | [atolye.md](../simulation-studio-pro/references/atolye.md) |
| `kutuphane` | Farklı alanlar için hazır soru şablonları verir | [kutuphane.md](../simulation-studio-pro/references/kutuphane.md) |
| `pano` | En çok sekiz kararı tek sayfada toplar | [pano.md](../simulation-studio-pro/references/pano.md) |

- Kendi dosyanızla çalışan komutlar önce bilgisayarınızda onay ister.
- SimPy 4.1.2 pakete eklendi. Temel kullanım için ek paket kurulmaz.
- 0.6.8'deki hiçbir dosya silinmedi.

## Test özeti

- 1.237 birim testi koştu, hata yok. Beşi atlandı.
- Paketteki 255 dosya kilit listesiyle eşleşiyor.
- GPT-6.3 Astra son düzeltme turunu ayrı oturumda inceledi, sonuç uygun. Bu inceleme saha kabulü değildir.

## Bilinen eksikler

- macOS ve Linux'ta denenmedi.
- Bu sürümde üç hız ve boyut ölçümü (Z2, Z3 ve T10) yapılmadı.
- İkinci cihaz ve farklı tarayıcı motoru (T09b) ile yeni kullanıcı denemesi (T11b) açık.
- Saha, uzman ve emniyet kabulü yok.

Geri dönmek için [0.6.8 paketini](https://github.com/obzeybek-web/simulation-studio-pro/releases/tag/v0.6.8) kullanın.

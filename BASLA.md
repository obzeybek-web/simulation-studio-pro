# Simulation Studio Pro 0.6.1

> Bu belge önceki 0.6.1 sürümüne ve 0.6.0 saha modeline aittir. Güncel başlangıç: [README](README.md#kurulum). Aşağıdaki paket bağlantısı depodaki güncel dosyayı açar, `kontrol` da güncel sürümü yazar. O günkü paket [v0.6.1 sürümündedir](https://github.com/obzeybek-web/simulation-studio-pro/releases/tag/v0.6.1).

**Türkçe süreler ve 3B performans** · 22 Aralık 2026

[Canlı demoyu aç](https://obzeybek-web.github.io/simulation-studio-pro/) · [Çevrimdışı karşılaştırmayı indir](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.1/karsilastirma.html) · [4K karşılaştırma](Deney.mp4) · [Ölçekli örnek çizim](Deney/yerlesim.svg) · [Düzenlenebilir Blender sahnesi](Saha.blend)

## Önce 2028'e bakın

1. Karşılaştırmayı çift tıklayın. İnternet gerekmez. **2028** düğmesine basın. Solda dört hat, sağda beş hat görünür. Beşinci hat 2027’de sipariş edilmiştir.
2. Sağdaki planı **Ekip aktarımı** olarak değiştirin. Ek hat yokken tek başına ekip aktarımı darboğazı çözmez. 2028'de ortak kesinti altında iki tarafta da 376 iş karşılanamaz.
3. **D13** planına dönüp **2029**’u seçin. Ortak kesintiyi kapatıp açın. Bu değişiklik sağdaki açığı sıfırdan 10’a çıkarır. Yatırım sıralaması her iki koşula dayanır. Seçim kutusu yalnız ekrandaki koşulu değiştirir.
4. **2030** düğmesi ikinci kademeyi gösterir. Üstten görünüm iki yerleşimi karşılaştırır. Oynat düğmesi beş yılı 10 saniyede geçirir. Dar ekranda sahneler alt alta gelir.

**Saat yazımı** · CSV ve `--kesim` alanında saat on için `10:00` veya başlangıçtan itibaren `600` dakika girin. Birimsiz `10.00` girdisini okuyucu ondalık dakika olarak yorumlar ve 10 dakika kabul eder. Metinlerdeki noktalı saatleri doğrudan bu alanlara kopyalamayın.

## Bu deneyi ne için kullanabilirsiniz?

**Yöntemi sınamak için kullanın. Saha yatırımı için karar vermeyin.** Hangi yatırımın ne zaman gerektiğini sınamak için gerekli veriler ve mevcut sınırlar [koşullu fizibilite notunda](FIZIBILITE.md). [Hesap kaydı](Deney/sonuc.json) ve [test defteri](KABUL.md) aynı deneyi belgeler.

[Skill paketini](simulation-studio-pro.zip) yeni bir klasöre açın. İçteki `simulation-studio-pro` dizininde Python 3.12 ile çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py yorumla "A’yı 1 bin 500 dakika erkene al ve görevleri karşılaştır"
python -B -X utf8 scripts/lab.py saha ornek1
python -B -X utf8 scripts/lab.py saha-dogrula ornek1
```

İkinci komutta dakika ve hedef boş kalır, inceleme gerekir. Açık sayı için `1500 dakika` yazın. Son iki komut birbiriyle tutarlı üç dosya üretip kontrol eder. Deney dizinine başka dosya koymayın. Film ve Blender dosyası ek araçlarla bağımsız üretilir.

[Ana skill](simulation-studio-pro/SKILL.md) · [Veri sözlüğü ve tekrar üretim](simulation-studio-pro/references/saha.md) · [53 P3 kaydı](simulation-studio-pro/references/p3.csv) · [391 hedef](simulation-studio-pro/references/scope.csv)

Hesaplama yerel olarak çalışır. Saha deneyinin model sürümü ve kimliği 0.6.0 olarak korunur. `kontrol` komutu skill sürümünü 0.6.1 olarak gösterir. Geri dönmek için [0.6.0 paketini](https://github.com/obzeybek-web/simulation-studio-pro/releases/tag/v0.6.0) ayrı bir klasöre açın. Demo sunucuda Python çalıştırmaz. Gerçek arşive erişim gerekmez.

## English summary

This release fixes mixed Turkish duration inputs and improves large task reports. Open the offline page to compare investment timing and capacity. No operational or investment approval is implied.

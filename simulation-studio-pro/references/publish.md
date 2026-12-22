# E2 • Beş yıllık karar belgeleri

Paketin kökünde, mevcut bir yerel klasörün altında daha önce kullanılmamış bir hedef adı verin.

```text
python -B -X utf8 scripts/publish.py yeni_yayin
python -B -X utf8 scripts/publish.py ikinci_yayin --dosya examples/five.json --yerel-izin
python -B -X utf8 tests/test_publish.py -v
python -B -X utf8 tests/test_yayin_girdi.py -v
```

Yayın için python-docx, python-pptx, ReportLab, XlsxWriter, Pillow ve yerel Arial veya DejaVu Sans yazı tipinin normal ve kalın kesitleri gerekir. Geri okuma testi ayrıca pypdf ve openpyxl kullanır. Eksik paketler otomatik kurulmaz. Bağımlılık yoksa belge testi atlanır. Hedef denetimi bağımsız çalışır.

## Aynı sonucun dört görünümü

Tek hedef adıyla `publish.calistir([yeni_dizin])` paketteki özgün `examples/five.json` kimliğini denetler. Kendi sentetik planınızı yerelde okumaya izin verdiğinizde `publish.calistir([yeni_dizin, "--dosya", dosya, "--yerel-izin"])` kullanın. Komut satırında `scripts/lab.py yayin` aynı bağımsız değişkenleri kabul eder.

Girdi [yatırım şemasına](p2.md) uygun, en çok 32 KiB UTF-8 JSON olmalıdır. Gerçek, kişisel veya gizli veri kullanmayın. Girdi ve hedef yolunda UNC, simgesel bağlantı, Windows junction ve `..` kabul edilmez. Yalnız güvenilen yerel dizinleri kullanın. Yayıncı, dizinlerin işlem sırasında değiştirilmediğini varsayar.

Yayıncı `horizon.plan` sonucunu bir kez üretir. Uygun seçenek yoksa veya gösterilecek TL tutarı işaret ve ayraçlarla 12 karakteri geçerse yayın durur. Tek sayfalık PDF’de 8, sunumda 10 punto altına inmeyi gerektiren metin de reddedilir. Bunlar belge düzeninin sınırlarıdır. Hesap için `scripts/horizon.py yatirim` kullanılabilir. Belgeler aynı üst dizinde geçici olarak hazırlanır. Beşi de tamamlanınca yeni hedef adıyla görünür.

- `sonuc.json` yedi seçeneğin yıllık satırlarını ve iskonto senaryolarını içerir. Çıktı sözlüğündeki `sonuc_sha256` bu dosyanın bayt özetidir. Dört belgede aynı kimlik yazılıdır. JSON içindeki `girdi_sha256` ise modele giren veriye aittir.
- `karar.docx` düzenlenebilir tabloları, `karar.pdf` tek sayfalık özeti ve `karar.pptx` üç sunum sayfasını içerir.
- `karar.xlsx` içinde **Yillar** sayfası yedi seçenek için toplam 35 satır içerir. Yıl başı ödemesi yıl sayısının bir eksiği, yıl sonu net gideri ise yıl sayısı kadar dönem iskonto edilir. Kalıntı değeri net gider hesabında zaten düşülmüştür. **Karar** sayfasında maliyetler, baz plana göre farklar ve açık işler formülle hesaplanır. Formüllerin ilk sonuçları dosyaya kaydedilir.

Excel'de B3 oranını değiştirince formüller yeniden hesaplanır. Metinler, ihlaller, duyarlılık tablosu ve kimlik özgün deneye aittir. Düzenlenen belgelerde kimlik güncel içeriği doğrulamaz. Kuruş düzeyindeki yuvarlama en son uygulanır.

## Sonucu okuma

Vurgulu satırlar seçilen planı ve girişteki iskonto oranını gösterir. Yıllık döküm seçilen plana aittir. Alternatif, uygun seçenekler arasında ikinci sıradaki plandır. Yıldızlar eşit en düşük maliyetli seçenekleri, `(=n)` eşit plan sayısını belirtir. Eşitlikte liste sırası geçerlidir. Birden fazla aşım varsa H hizmet, B bütçe sınırını gösterir. Yanlarındaki sayılar aşımın gerçekleştiği yıllardır. Yıllık talep ve açık işler iş sayısıdır.

Özgün örnekte %10 yıllık reel iskontoda ilk yıl yatırımı baz plana göre 2.906,62 TL daha düşük bugünkü maliyetle tüm talebi karşılar. Yalnız `iskonto_bp` değeri 2000 yapılırsa %20 oranında ikinci yıl yatırımı öne geçer. Net fark 810,35 TL, alternatif üçüncü yıl yatırımıdır. Karşılaştırma 2027 TL cinsindendir. Beşinci yılın sonunda yalnızca etkin yatırımlara 500 TL kalıntı değeri uygulanır. Bilinen tek talep yolu üzerinden yapılan bu sentetik deney, saha tahmini veya yatırım tavsiyesi değildir.

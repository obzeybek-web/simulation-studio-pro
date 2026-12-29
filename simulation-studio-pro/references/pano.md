# Kararları birlikte incele

Pano, birden fazla taslağı tek onayla hesaplar. Kararları kartlarda özetler ve yazdırılabilir bir rapor hazırlar.
Komutları `scripts` klasöründen çalıştır.

## Hazır örneği aç

`python lab.py pano --ornek --cikti ornekpano`

Yerleşik `examples/model.json` ve `examples/eniyi.json` örneklerini birlikte çalıştırır.
İkisi de değişmemişse onay penceresi açılmaz. Örneklerin adları görünür.

## Kendi kararlarını karşılaştır

Önce [kütüphaneden](kutuphane.md) iki taslak oluştur.

`python lab.py kutuphane-kur --sablon bakim/usta-sayisi --deger usta=2 --cikti ekip`

`python lab.py kutuphane-kur --sablon bakim/onarim-kontrol --deger maliyet=850 --cikti gider`

`python lab.py pano --dosya ekip/taslak.json --dosya gider/taslak.json --yerel-izin --cikti kararlar`

Aynı panoda [model](model.md) ve [eniyi](eniyi.md) taslakları bulunabilir.
Kayıtlı taslak için `--dosya arsiv/kayit-0001.json` kullan.

1. Dosyaları görmek istediğin sırayla ver. Kartlar aynı sırayı izler.
2. Tek onay penceresinde her kararın model okumasını incele.
3. Süreleri, kaynakları, hedefleri ve varsayımları karşılaştır. Onayı kullanıcı verir.
4. Özet için `kararlar/pano.html`, ayrıntılar için `kararlar/rapor.html` dosyasını aç.

Hesap, pencerede gösterilen taslaklardan yeniden yapılır. Önceki sonuç dosyaları girdi olarak kullanılmaz.
Onaydan sonra diskte değişen taslağı hesaba katmak için komutu yeniden çalıştır.

## Kartları oku

Üstteki özet kararların kaçının hangi durumda olduğunu gösterir; adedi sıfır olan durumlar yazılmaz.

| Rozet | Anlamı |
|---|---|
| Karar hazır | Model öneri verdi ve aşağıdaki belirsizlikler yok. Aramada bu rozet, uygun planın belirlendiğini gösterir. Güven açıklamasını oku. |
| Karar açık | Sonuç belirsiz ya da öneriye rağmen daha iyi olabilecek bir seçeneğin koşulları belirsiz kaldı. Bir koşulu bile sağlamayan seçenek elenir. Amaç, adedi değiştirilen kaynağın sayısını azaltmak veya artırmaksa yalnız o yönde kesin olarak daha iyi seçenekler dikkate alınır. |
| Hedefi tutan yok | İncelenen seçeneklerin hiçbiri koşulları tutmadı. |
| Yalnız ölçüm | Karar veya amaç verilmediği için öneri yapılmadı. |

Her kartta yanıt ve en çok üç gösterge bulunur.

- Model kartında önerilen seçeneğin ilk ölçüleri görünür. Öneri yoksa kart, ölçülerin yalnız ilk seçeneğe ait olduğunu belirtir.
- En ucuz plan aramasında maliyet ve hedef ölçüleri görünür. Plan bulunamazsa denenen seçenek sayısını oku.
- Aralık verilmişse ortalamayla birlikte iki ucu da değerlendir. `En az` ifadesi üst sınırın hesaplanamadığını gösterir.
- Kart sayıları yuvarlanır. Hedefe çok yakın sayıda hane artar, yuvarlama hükmü ters göstermez. Gün, saat veya saniye karşılığı hedeften ayırt edilemiyorsa yazılmaz. Tam değer `rapor.html` tablosunda ve `sonuc` alanındadır. Pano altındaki bağlantı ayrıntılı raporu açar; iki dosya aynı klasörde kalmalıdır.
- `Hesaplanamadı` yazan ölçüyü sıfır kabul etme.
- Tek bir uygun seçenek bulunması, diğer uygun seçeneklere karşı üstünlüğünün ölçüldüğü anlamına gelmez.

## Ayrıntılı rapor ve PDF

`rapor.html` önce bütün kararların durumunu ve yanıtını tablo halinde gösterir.
Her kararın ayrı bölümünde sonuç tablosu, varsayımlar ve model okuması bulunur.

Model tablosunda her satır bir seçenektir. Arama tablosunda plan numarasını, hükmü, maliyeti ve hedefleri birlikte oku; önerilen veya aday plan satırı vurgulanıp işaretlenir.
Geri aramada maliyet sütununda `-` görünür. Ek plan sayısı belirtilmişse tabloda bütün planlar bulunmaz.

**PDF almak için** `rapor.html` dosyasını tarayıcıda aç, yazdırma komutunu seç ve hedefi PDF olarak ayarla.
A4 kâğıt kullan. Önizlemede satırların tamamını kontrol et. Program doğrudan PDF veya Word dosyası üretmez.

## Çıktılar ve gizlilik

Paylaşım kipinde `pano.html`, `rapor.html` ve `pano.json` yazılır.
JSON içindeki `ozet`, `kartlar` ve `sinir` alanlarını oku. Her kartın `sonuc` alanında kendi hesabının ayrıntıları vardır.

Kullanıcı taslaklarında paylaşılan çıktı takma adlar kullanır. Soru, kaynak dosya adı, dosya yolu ve rastgele sayı tohumu gösterilmez.
Gizlenmesi gereken bir değer bulunursa paylaşım çıktısı yazılmaz.
Çıktı ayrıca adları, soruları ve gerekçeleri değiştirilmiş bir kopyanın çıktısıyla karşılaştırılır. Fark varsa yine yazılmaz.

`python lab.py pano --dosya ekip/taslak.json --dosya gider/taslak.json --yerel-izin --yalniz-yerel --cikti ozelpano`

Yerel kipte `pano.yerel.html`, `rapor.yerel.html` ve `sonuc.yerel.json` yazılır. Ekranda yalnız `bitti` görünür.
Yerel sayfalarda gerçek adlar ve sorular vardır. Dosyaları yalnız kullanıcı açar. Yerel rapordan alınan PDF de bu bilgileri taşır.
Her iki HTML sayfası çevrimdışı açılır.

## Sınırlar

- 1–8 farklı içerikli taslak ver. `--ornek` ile `--dosya` birlikte kullanılmaz.
- `--cikti` için yeni bir klasör seç. Yerel girdilerde `--yerel-izin` gerekir.
- Hazır olmayan taslağı `model-denetle` veya `eniyi-denetle` ile incele.
- Her taslağın kendi yük sınırı geçerlidir. Pano toplamı en çok 8.000.000 beklenen hizmettir.
- Modelde her işlem aşaması, tekrar ve seçenek hesaba katılır. Rastgele aramada ek tekrarlar için ilk yükün dört katı ayrılır.
- Yük aşılırsa taslak sayısını veya tekrarları azalt. Tek başına çalışan büyük bir arama panoya sığmayabilir.
- Sonuçlar yalnız onaylanan modellere aittir. Saha ölçümünün yerine geçmez.
- Rastgele sonuçlar istatistikseldir. Her kararın güveni ayrıdır. Bütün kararların birlikte doğru olma güveni daha düşüktür.
- Kartlardaki kararların birbirine etkisi hesaplanmaz.

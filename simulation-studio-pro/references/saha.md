# P3 · Sentetik bakım sahası

**Yerel paket 0.12.3-dev · Deney modeli 0.6.0**

Paket sürümünü `kontrol` komutu gösterir. [Tek kaynak kaybı](kesinti.md) ve [aylık risk](rams.md) deneyleri ayrı üretilir. Saha modelinin, girdilerin ve görsellerin içeriği değişmediği için `sonuc.json` içindeki `surum` ve deney kimliği 0.6.0 ile korunur. Bu sayede önceki sahne ve film aynı kayda bağlı kalır.

 Amaç, iki ilave hattın hangi yılda işe yarayacağını ve hangi durumda hiçbir planın yeterli gelmediğini incelemek. Gerçek işletme kararı üretmez. Komutları skill kökünde, Python 3.12 ile çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py saha deney1
python -B -X utf8 scripts/lab.py saha-dogrula deney1
```

İlk komut yeni ve boşta olan bir klasör adı ister. İkinci komut aynı girdilerle üç dosyayı yeniden üretip bayt düzeyinde karşılaştırır. Dosyaların eksilmesi, değişmesi veya fazladan bir dosya doğrulamayı durdurur. `karsilastirma.html` dosyasını tek başına, internet olmadan açın. `sonuc.json` bütün seçenekleri ve hesapları, `yerlesim.svg` varsayımsal 96 × 56 m yerleşimi gösterir.

## Veri ve izin

Aşağıdaki seçeneklerle yalnız sentetik, yerel örneklerinizi okuyun. Canlı veritabanı ve kurum arşivi bağlantısı bulunmaz. Sadece `sentetik` etiketi bir kaydın gerçekten anonim olduğunu kanıtlamaz. Bu sürüme gerçek kayıt vermeyin.

```powershell
python -B -X utf8 scripts/lab.py saha deney2 --dosya examples/site.json --arsiv examples/archive.json --yerel-izin
python -B -X utf8 scripts/lab.py saha-dogrula deney2 --dosya examples/site.json --arsiv examples/archive.json --yerel-izin
```

İki dosya da isteğe bağlıdır. Belirtilmeyenler paket örneğinden alınır. Harici dosyada tam izin zorunlu. Her dosya UTF-8 JSON, en çok 32 KiB. Yinelenen anahtarlar kabul edilmez. Deney özeti kanonik veri, arşiv özeti, ölçüler, sürüm ve kararı kapsar. Kaynağın özgünlüğünü kanıtlamaz.

## R3 · Güvenilirlik

[Arşiv örneği](../examples/archive.json) tek başlangıçtan itibaren tam saatleri kullanır. İlk grup kesim saatine kadarki kayıtları, farklı ekipmanlardan oluşan ikinci grup sonraki dönemi içerir. Ekipman gözlem bilgisi ve olay kaydı ayrı tarihlenir. Her kayıt, teyit ve kapanan iş emri kendi dönem sınırına yetişmelidir. Başlangıç dahil, gözlem sonu hariç. Olaylar ve ekipmanlar tekil kimlik taşır.

- Arıza öncesinde pozitif hizmet şartı vardır. Yeni arıza önceki iş emri bitmeden başlayamaz. Bildirim tek başına arıza değildir.
- Maruziyet, ekipmanların çalıştığı toplam saattir. Duruş arıza ile dönüş arasında, etkin onarım ise tamir başlangıcıyla dönüş arasında sayılır. Ortalama onarım süresi yalnız kapanmış teyitli arızalarla hesaplanır.
- Kullanılabilirlik, hizmetin hizmet ve duruş toplamına oranıdır. Gözlenen arıza sıklığı tekrarları içerir. Açık emirler ve kesik izlem desteklenmez.
- Yaşam tablosu gözlem başlangıcından ilk arızaya kadar geçen süreyi kullanır. İlk arıza yoksa gözlem sonunda sağ sansür uygulanır. Aynı saatte önce arızalar, sonra sansürler risk kümesinden çıkar. Bu küçük örnek tahmin, bakım periyodu, emniyet veya ECM uygunluğu kanıtı sağlamaz.

## Y3 · Beş yıllık deney

[Plan girdisinde](../examples/site.json) ilk beş grup lokomotiftir. D1 ayrı kalır. İlk yılın başından itibaren beş eşit mutlak artış vardır. Yıl i için başlangıç lokomotif toplamı × (1 + 0,06 × i), en yakın tam sayıya ve tam yarımda yukarı yuvarlanır. Altı başlangıç grubu toplamı tutmalıdır. Filo hareketi bir talep tahmini değildir. Günlük görev, bakım ve arıza iş adetleri ayrı, birbirini dışlayan varsayımlardır. R3 örneği bu yüklere dönüştürülmez.

Bir iş, 15 zorunlu adımın her birinden bir günlük kapasite payı tüketir. Bu soyut modelde süre, vardiya, uygun ekip ve stok da eşdeğer iş/gün cinsinden birer üst sınırdır. Adımlardan biri tamamen kapanınca akış durur. Gerçek görev takvimi, farklı işlem yolları, sıra bekleme, tekil personel yetkileri ve araç ikamesi için yeterli bir model değildir. Gün sonunda karşılanamayan iş o günün hizmet açığıdır. Birikmiş bakım kuyruğu hesabı yapılmaz.

1. Önce ilk 30, 90 ve 365 gün için günlük sayım ile kapalı hesap kıyaslanır.
2. Normal ve ortak kesinti yolları tüm planlarda aynıdır. İkinci yolda her yılın ilk `ortak_gun` günü toplam kapasite bir eksilir, sıfırın altına düşmez. Bütçe, yıllık yatırım ödeneğidir. Açık sınırı her iki yolda da her yıl geçerli olmalıdır.
3. Y ekip aktarmaz, D ilk yıldan itibaren yıllık ek giderle ekip kapasitesini iki artırır. Sonraki rakamlar sipariş yıllarıdır. En çok iki kademe sırayla, farklı yıllarda sipariş edilir. Her biri `devre` yıl sonra iki hat işi/gün, ikincisi ayrıca iki ekip işi/gün kazandırır. Ufuk dışında açılacak kademe sipariş edilmez. Yalnız bu sonlu küme taranır.
4. Tutarlar fiyat yılının reel TL değerleridir. Oran baz puan, 1000 baz puan %10. Yıl başında yatırım, yıl sonunda işletme, bakım, devreye alma gideri ve iki yolun eşit ağırlıklı açık maliyeti iskonto edilir. Duruş gideri yalnız ek devreye alma bedelidir. Son yıl devredeki yatırımın kalan değeri düşülür. Plan karşılaştırması tam kesirle, sunum kuruşa yuvarlanarak yapılır. `ilk_gecis_kr` yalnız kazananın maliyeti artırıldığında ikincinin kesin olarak öne geçeceği ilk tam kuruştur.
5. Sınama için dosyanın bir kopyasında `sinir` değerini 9 yapın. Bu örnekte uygun plan kalmaz. Tek bir arıza yolu, bütün olası geleceklerin güven düzeyini vermez.

## V3 · İki görünüm, çizim ve film

Web sahnesinde birim metredir. İki kamera birlikte hareket eder. Yıl başı yatırım ile hattın açılması ayrı gösterilir. Bir yıllık durum filmde iki saniyedir. H5 ve H6 yalnız devrede oldukları yıllarda görünür. Ek yerleşim ölçüleri çizim varsayımıdır. Lokomotifler temsili ölçek nesneleridir. SVG tüm seçeneklerin yerini gösterir. Blender dosyası seçilen planın düzenlenebilir, sadeleştirilmiş karşılığıdır. Web ve Blender farklı ayrıntı düzeyi ve kamera kullanır.

Yerel Blender 5.3, Node.js, Chrome ve Node tarafından çözülebilen playwright-core 1.66.0 varsa aşağıdaki örnek yeniden oluşturulabilir. Örnek konumlar yenidir. Video kaydedici yalnız paket örneğini yeniden doğrular. Kendi değişik arşivinizle gelen sonuçtan video üretmez. Blender dosyasını oluştururken de doğrulanmış yerel sonuç kullanın.

```powershell
blender --background --factory-startup --python-exit-code 1 --python scripts/blender_site.py -- deney1/sonuc.json saha.blend --yerel-izin
node scripts/capture_site.js deney1 kareler --yerel-izin
blender --background --factory-startup --python-exit-code 1 --python scripts/encode_site.py -- kareler film.mp4 --yerel-izin
```

4K MP4 için ilk adım yerine doğrudan ikinci ve üçüncü adım kullanılabilir. Kareleri ve çıktıları deney klasörü dışında tutun. Tekil ekipman hareket fiziği, gerçek ölçü, dış çekim, HDRI, hava durumu, kişisel koruyucu donanım değerlendirmesi ve saha kararı yoktur. Tarayıcıda 3B hızlandırma yoksa rakamlar erişilebilir kalır.

[53 P3 kaydı](p3.csv) · [Kilit](lock.json) · [Three.js bildirimi](../assets/LICENSE-three.txt)

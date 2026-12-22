# 0.6.1 ile süreleri ve karşılaştırmaları denetleme

Python 3.12'de tüm işlemleri skill kökünden `scripts/lab.py` ile başlatın. Aşağıdaki örnekler yalnız sentetik girdi içerir. Windows PowerShell'de Türkçe kesme işareti olan metinleri çift tırnak içine alın.

0.6.1 sürümü `1 bin 500 dakika` gibi karışık ifadelerde son sayıdan süre üretmez. Önizlemede süre, birim ve hedef boş kalır. Öneri yürütülmez. `1500 dakika` veya `1,5 saat` gibi tek değer yazın. Saat on için `10:00` kullanın. Kesim alanında `10.00` on dakika okunur.

0.6.0 sürümü bölünmüş süreyi ve tam üç haneli ayırıcıyı tablo ve kesim girişinde de reddeder. [Yeni sentetik bakım deneyi](saha.md).

## Türkçe isteğin anlamını kontrol edin

```powershell
python -B -X utf8 scripts/lab.py yorumla "Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma."
python -B -X utf8 scripts/lab.py yorumla "Beklemeyi yarıya indir, ekip ekleme"
python -B -X utf8 scripts/lab.py yorumla "Bir ekip ekle ve ekip ekleme"
python -B -X utf8 scripts/lab.py butce --ornek rail --amac "B’Yİ 12 DAKİKA ERKENE AL VE GÖREVLERİ KARŞILAŞTIR"
```

İlk komutta hedeflenen azalma 90 dakikadır. Kaynak isteği `ekle`, kaynak yasağı kapalı, kapsamlı deney yasağı açıktır. İkincide kaynak isteği `yasak`. Üçüncüde `çelişki` ve inceleme gerekir. Dördüncüde B için 12 dakika bütçe önizlemesi yapılır. Kaynak eklemek isteyen bir cümle görev motorunda kendiliğinden uygulanmaz.

- Sürelerde noktadan veya virgülden sonra tam üç rakam varsa yorumlayıcı açıklama ister. Örneğin `1.000 dakika` için sayı tahmin edilmez. Bin dakikayı `1000 dakika`, bir buçuk saati `1,5 saat` yazın. `--aralik`, `--hazir` ve `--saniye` de belirsiz yazımı reddeder. Yapılandırılmış dosyalarda süreleri tam dakika olarak girin.
- `kuyruk`, `dogrula` ve `izle` serbest `--amac` almaz.
- Türkçe büyük harf, kesme işareti ve tek süre desteklenir. Tanınmayan cümlecik, çelişki, tam dakikaya çevrilemeyen veya negatif süre öneriyi durdurur. `calistir`, `dosya_izni` ve `kapsamli_izin` yorumlamada her zaman kapalıdır.
- `kesfet` ve `yonlendir` açıklamayı inceleyebilir. `dene`, `butce` ve `yuk` için açık görev kalıbı, desteklenen sözlük sorusu veya kodu gerekir. `--amac` verilmediğinde görev karşılaştırması varsayılandır. Eski `studio.py` geriye dönük uyumluluk içindir. Yeni izin ve dil kontrollerini bu eski girişten beklemeyin.
- Varsayılan zaman sınırıyla aynı değerler normalleştirilir. Geçmişteki kimlikler yeniden yazılmaz. İzinleri kısaltmayın.

## Sektörün kararını değiştiren girdiyi bulun

```powershell
python -B -X utf8 scripts/lab.py alan --alan 287
python -B -X utf8 scripts/lab.py kiyas --dosya examples/enerji.json --yerel-izin
```

Üç saat boyunca 7 kW tüketimde üretim 5 kW'tan 7 kW'a çıkınca net enerji −6 kWh'ten 0 kWh'e döner. Yalnız `uretim_kw` değişir. Çıktıda iki karar, iki hesap, değişen alanlar ve girdi özeti bulunur. Bunlar sabit varsayımlar altında karşılaştırmadır.

Diğer 19 alan için `examples/enerji.json` yapısını koruyun. `alan` numarasını ve `baz` ile `aday` sözlüklerini `examples/sectors.json` içindeki ilgili alanla eşleyin. En az bir değeri değiştirin. Sadece `kiyas-1`, `sentetik` ve en fazla 32 KiB boyutlu yerel JSON kabul edilir. Karışık alan, fazladan anahtar, tekrarlı anahtar, yanlış birim veya aynı iki kayıt reddedilir.

## İsteğe bağlı ikinci hesap

```powershell
python -B -X utf8 scripts/lab.py optimizasyon
python -B -X utf8 scripts/lab.py coz cp-sat
python -B -X utf8 scripts/lab.py coz highs --dosya examples/optimize.json --yerel-izin
```

İlk komut ek paket gerektirmez. Diğer iki komut için ilgili Python ortamında sırasıyla OR-Tools 9.15.6755 veya highspy 1.16.1 sınandı. Bu paketler arşivde yoktur, otomatik yüklenmez. Seçim tam olarak 324 satırdan biridir. Her satır ikili değişkene bağlanır. Vardiya hizmeti, bütçe ve açık süre kısıtları altında ek gider küçültülür. 194 numaralı hedef için iki çözücü en düşük tutarı tam sayımla karşılaştırır. Üç yöntem aynı vardiya tablosuna dayanır. Eşit tutarlarda ekranda sözlük sırası kullanılır. Uygunsuzluk ile kesinti ayrıdır. Süre sınırı çözücü aramasına aittir. Sıfır sürede arama yapılmaz. Başka optimizasyon soruları için genel çözücü API'si sunulmaz.

## İki farklı iskonto oranıyla belge üretin

```powershell
python -B -X utf8 scripts/lab.py yatirim --dosya examples/five20.json --yerel-izin
python -B -X utf8 scripts/lab.py panel analiz20.html --dosya examples/five20.json --yerel-izin
python -B -X utf8 scripts/lab.py yayin rapor20 --dosya examples/five20.json --yerel-izin
```

[Belge bağımlılıkları](publish.md) yalnız üçüncü komut için gerekir. Aynı veri ile grafik 129 ve sonuç kaydının girdi özetleri karşılaştırılabilir. Panelde ilk 16 karakter görünür, komut çıktısı tam özeti verir. Bütün paneli paylaşmadan önce yerel maliyet verisinin dosyaya gömüldüğünü göz önünde bulundurun. Grafik 129 negatif maliyet, tümü sıfır değer veya 100.000.000 TL ve üzerinde tutarı reddeder. Diğer grafikler ve akış ağı kendi sentetik örnekleridir.

## Sınamalar

`python -B -X utf8 -m unittest discover -s tests -v`. Node.js ağ mantığı için kullanılır. Belge ve çözücü testleri kendi bağımlılıkları eksikse atlanır. `kontrol` paket içindeki dosyaları sayar ve kilitle karşılaştırır. Ürettiğiniz raporları kaynak klasörü dışında saklayın. scripts, tests, references, examples, agents veya assets altında kendi oluşturduğunuz ek bir dosya varsa paket kontrolü de bu farkı bildirir.

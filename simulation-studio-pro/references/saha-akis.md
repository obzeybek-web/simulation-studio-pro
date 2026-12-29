# Döner köprü, manevra, ambar, kritik parça ve serbest bırakma aynı saatte

0.6.8 ile eklenen yerel ve sentetik P3 deneyi. 0.6.9-dev yalnız 3B görünümü genişletti, 0.12.3-dev hesabı değiştirmedi; araç, köprü ve görevli gövdelerini ortak modellere bağladı ve ilk ekranı kısalttı. Python 3.12 ile bu paketin skill dizininde çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py saha-akis akis1
python -B -X utf8 scripts/lab.py saha-akis-dogrula akis1
```

Yeni klasör için kullanılmamış bir ad seçin. Komut `saha-akis.html` ve `saha-akis.json` yazar, birkaç saniye sürer. Doğrulama bütün senaryoları yeniden çözer ve iki dosyayı bayt bayt karşılaştırır. Başarısızsa sonucu kullanmayın. HTML tek başına, internetsiz açılır.

[Örnek günü](../examples/saha-akis.json) kopyalayıp değiştirmek için dosyayı iki komutta da açık izinle verin. `kaynak` alanı `sentetik`, `birim` alanı `dk` kalmalıdır.

```powershell
python -B -X utf8 scripts/lab.py saha-akis akis2 --dosya gun.json --yerel-izin
python -B -X utf8 scripts/lab.py saha-akis-dogrula akis2 --dosya gun.json --yerel-izin
```

## Ne sorar?

[Rota deneyi](rota.md) hatlar arasında sabit geçiş süresi sayar. Burada geçiş bir iştir: köprü, manevra aracı ve ekip aynı anda tutulur, hedef yer boş değilse araç yerinden çıkamaz. Parça ambardan gelmeden onarım, yetkili olmadan serbest bırakma başlamaz. Böylece bir öğedeki bekleme öbürünün yerini doldurur. Üç soru sorulur.

- Hangi görev, ihtiyaç anında uygun bir araçla karşılanamaz ve zincir nereden başlar?
- Yalnız stoku artırmak yeter mi, yoksa darboğaz başka öğeye mi kayar?
- Aynı koşullarda hangi düzen daha az görev aksatır, bu sonucu ne değiştirir?

## Hesap ve seçim kuralı

Zaman tam sayı dakikadır. Aralıklarda başlangıç dahil, bitiş hariçtir. **Aynı dakikada sıra bağlayıcıdır:** pencereler, biten işler ve boşalan yerler, gelen lokomotif ve ikmal, öncelik sırasıyla başlayan işler, en son görev ataması. Hazırlığı 0 olan görevde araç atandığı dakikada kalkar. Yerine sıradaki hazır araç girer, kalan görevler ona da açılır. Bu, yeni yer açılmayınca biter. Gün başında hazır duran araç ilk dakikada da çıkabilir, hazır hattındaki duruşu o zaman sıfır dakikadır. Olay listesi bu sırayla yazılır, aksayan görevin satırı dakikanın sonundadır.

1. **Manevra.** Araç park hattından köprüyle gelir, lokomotifi bağlar, köprüden geçirir, bırakır ve park hattına döner. Köprü her harekete önceki hareketin bıraktığı açıdan başlar ve kısa yönden döner.
2. **Yer.** Lokomotif her an tek yerdedir. Yeni yeri boş değilse eskisini doldurur. Giriş hatları doluysa dışarıda bekler.
3. **İş.** Hat açık, yetkili ekip boş ve parça hatta olmalıdır. İş bölünmez, bütün süre pencereye sığmalıdır. Kapalı hatta araç gönderilmez.
4. **Parça.** Önce ayrılır, sonra toplanır, hatta teslim edilir, iş başlarken tüketilir. Ayrılan parça geri alınmaz. İkmal, görevli kabul edince rafa girer.
5. **Son test ve serbest bırakma** her rotanın sonuna motor tarafından eklenir. Girdi, koşul veya düzen bunları çıkaramaz. Test kalırsa yeniden iş ve yeni test gerekir, hak bitince araç bloke olur.
6. **Görev.** Atama ihtiyaç anında yapılır. Önce o dakikada en çok görev, sonra bilinen sonraki görevler, sonra plan gözetilir. En çok görev, aynı dakikada boşalan yerler de sayılarak bulunur: tek uygun araç yer açmayacak bir göreve erken verilmez. Görevden dönüp yer bulamayan araç saha dışında bekler, yere girmeden görev alamaz. Tam o dakikada hazır olmak yeterlidir. Uygun yedek görevi zamanında alırsa görev aksamış sayılmaz.

Sevk yalnız o ana kadar olanı ve yayımlanmış görev planını bilir. Test sonucu, geliş ve ikmal gerçekleşince öğrenilir. Bu her kayıtta sınanır: sonradan öğrenilen bilgi değiştirilir, önceki olaylardan biri bile değişirse kayıt üretilmez.

Yazmadan önce ayrı bir olay izi denetimi yer, açı, süre, vardiya, yetki, yürüme, stok dengesi, parça başına sıra, test kuralı, çifte tahsis ve boş kaynak varken bekleme arar. Yer değişen her dakikayı ayrıca kurar, olay listesini yazıldığı sırayla oynatır, aynı anda duran iki aracın aynı yer numarasını almasını reddeder. Pay, gecikme, araç başına bekleme ve doluluk toplamlarını izden ikinci kez hesaplar. İhlal varsa kayıt üretilmez. Kaynak sınamaları ve gecikme taramasının her dakikası da bu denetimden geçer. Tarama artışı, azalışı ve sayı aynıyken değişen görevi ayrı ayrı yazar.

**Karşılaştırma.** Düzenler sırasıyla temel koşulda aksayan görev, koşulların en kötüsü, koşulların toplamı ve değişiklik sayısıyla sıralanır. Bu bir maliyet veya uygunluk sıralaması değildir. Hiçbir düzen mevcuttan iyi değilse öneri çıkmaz.

**Darboğaz.** Her alt kaynak bir kez bir adet artırılır, bir kez devre dışı bırakılır. Artırılınca en çok kazandıran kaynak darboğazdır. Aynı anda tutulan kaynaklar tek tek artırılınca etkisiz görünebilir, bu yüzden birlikte de artırılır.

## Sonuç nasıl okunur?

| Alan | Anlamı |
|---|---|
| `karar.durum` | `kosullu`: önerilen düzende temel koşulda aksama yok. `kismi`: aksama azalıyor, bitmiyor. `mudahalesiz`: denenen hiçbir düzen daha iyi değil, öneri yok |
| `karar.yalin` | Temel koşulda aynı sonucu daha az değişiklikle veren düzen. Hangi koşulda geride kaldığı gerekçede yazar |
| `gorevler[].durum` | `plan`, `yedek` veya `acik`. Yalnız `acik` aksamadır |
| `gorevler[].zincir` | Aksayan veya yedeğe kalan görevde en uzun iki beklemeden geriye giden nedenler |
| `gorevler[].yalniz` | Plandaki araç sahada tek başına olsa ne zaman hazır olurdu |
| `lokomotifler[].bekleme` | Beklenen her aralık ve o anda sağlanmayan bütün koşullar |
| `bekleme_dk`, `bekleme_ogesi` | Yalnız hazır olana kadarki bekleme. `sahada` ile aynı aralıktır, onu aşamaz. Araç başına ve toplam |
| `donus_bekleme_dk` | Hazır aracın görevden dönünce hazır hattında yer beklediği süre. Öbür toplama katılmaz |
| `kilit` | Birbirinin yerini bekleyen araçlar. Dışarıdan müdahale olmadan çözülmez |
| `stok` | Dakika, parça, hareket, adet, araç, raf, ayrılan, hatta, tüketilen |
| `sinama` | Her kaynağın bir fazlası ve yokluğu |
| `kapida` | Ufuk sonunda kabul edilmemiş ikmal |

`saha-akis.json` girdiyi, girdi ve kod özetlerini, bütün senaryoları ve deney kimliğini taşır. HTML aynı kaydı gösterir. 3B yerleşim ve ara pozlar temsilidir, durumlar kayıttandır.

### Kamera, ışık ve hava

| Seçim | Seçenekler |
|---|---|
| Kamera | Genel bakış, birinci şahıs, üçüncü şahıs. İki sahne aynı saati ve aynı bağıl pozu kullanır |
| Kimin yerinden | Köprü başındaki sabit gözlemci, lokomotif kabini veya çalışan. Listede bütün düzenlerin çalışanları vardır. Seçilen kişi o düzende yoksa ya da o saatte sahada değilse genel bakış kalır ve bu yazılır |
| Işık | Saate göre gece ve gündüz veya sabit gündüz. Sabit gündüz ve açık hava 0.6.8 görüntüsünün aynısıdır |
| Hava | Açık, yağmur, sis, gün içinde değişen örnek |

Hepsi yalnız görüntüdür. Hiçbir süreyi, olayı veya kararı değiştirmez ve `saha-akis.json` dosyasına yazılmaz. Her kare yalnız saatten hesaplanır, geri sarınca aynı görüntü çıkar. Saat durunca yağmur da durur.

Çevre ışığı bu sayfada hesaplanan doğrusal bir göktür, fotoğraf veya ölçüm değildir. Beyazın çok üstüne çıkan değerler yalnız gündüz açık havada, güneşin çevresinde bulunur. Gece ve yağmurda gök bu anlamda yüksek aralıklı değildir. Gün doğumu 06.00 ve gün batımı 18.00 varsayımdır.

Saatli ışıkta, yağmurda ve şahıs kameralarında aynı yüzeyli parçalar tek seferde çizilir ve sönük ışık hesaplanmaz. Bu yalnız ekran kartının yükünü azaltır, ayrıntı ve çözünürlük düşürülmez. Akıcılık yine bilgisayara ve o andaki yüke bağlıdır.

## Örnekte sonuç hangi koşulda değişir?

Mevcut düzende G3 aksar, G1 yedekle kurtulur. Stok, erken serbest bırakma veya erken ambar tek başına yetmez. Stok ile erken serbest bırakma birlikte yeter. Öneri buna erken ambar ve test hattında ayar ekler, çünkü ilk testte kalma ve uzun onarım koşullarında daha az görev aksar.

- Köprü sabah bir saat kapalıysa, ambar 09:00'a kadar yoksa veya köprü yavaşken ambar geç açılırsa önerilen düzende de görev aksar.
- L3 en az 190 dakika geç gelirse G3 yine aksar. 240 dakikaya kadar her dakika denendi, sonuç düzenli değişmezse aralıklar ayrı yazılır.
- İkinci manevra ekibi ve aracı tek köprüde hiçbir olayı değiştirmez.
- Mevcut düzende L2 ilk testte kalırsa onarım ve test hatları birbirini kilitler.

## Sınırlar

- Süreler sabittir. Belirsizlik yalnız yazılı koşullarla sınanır, olasılık verilmez.
- Manevra aracı her hareketten sonra park hattına döner. Hareket birleştirme, iki araçla taşıma ve köprü üstünde bekletme yoktur. Giriş ve hazır hatlarında her yer ayrı koldur.
- Makas, frenleme, emniyet mesafesi ve park eden aracın hat ağzını kapatması hesaplanmaz.
- Boşalan hazır yerine öncelik sırasındaki ilk araç girer. Kalan göreve daha uygun olan arkadaki araç öne alınmaz.
- Görevden dönen araç yeniden bakıma girmez. Görev sırasında arıza yoktur.
- Sevk kuralı sabittir, en iyi sırayı aramaz. Denenmeyen bir düzen daha iyi olabilir.
- B kipidir: en çok 2.400 değerlendirme, 8 lokomotif, 8 görev, 8 koşul, 12 düzen. Aynı anda en çok 4 görev. Gece yarısını aşan gün yoktur.
- Maliyet, mevzuat, yetki belgesi ve emniyet uygunluğu kapsam dışıdır.

Bütün adlar, süreler, yetkiler ve stoklar kurgudur. Bağlayıcı saha kararı yoktur. T09b, T11b ve T13b açık kalır.

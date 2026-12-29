# Filo büyürken yatırım takvimi

0.6.6 ile eklenen, 0.12.3-dev paketinde hesabı değişmeyen modeller `filo-1.1` ve `filo-yatirim-1.2`. Yalnız yerel ve sentetik P3 deneyi. Python 3.12 ile bu paketin skill dizininde çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py yatirim-butce
python -B -X utf8 scripts/lab.py yatirim yatirim1
python -B -X utf8 scripts/lab.py yatirim-dogrula yatirim1
python -B -X utf8 scripts/lab.py yatirim-belge yatirim1 belge1
```

Kullanılmamış klasör adları seçin. `yatirim-butce` hiçbir benzetim yapmadan iş planını gösterir. `yatirim`, `yatirim.html` ve `yatirim.json` yazar. `yatirim-dogrula` kayıttaki iş planını aynı girdiden yeniden benzetir ve iki dosyayı bayt bayt karşılaştırır, önbelleği okumaz. Başarısızsa sonucu kullanmayın. `yatirim-belge` aynı kayıttan yönetici özeti, fizibilite raporu ve sunum üretir. HTML dosyaları tek başına, çevrimdışı açılır.

**`yatirim` artık B kipinde koşar** ve büyük örnekte 50 planın 12 tanesini dener. Bütün kümeyi taramak ayrı bir seçimdir, [kipler](#b-ve-c-kipi) bölümüne bakın. Yöntemi elde izlemek için küçük örneği kullanın, birkaç saniyede biter ve 10 planın tamamı sayılır.

```powershell
python -B -X utf8 scripts/lab.py yatirim kucuk1 --dosya examples/yatirim-kucuk.json --yerel-izin
```

Kendi sentetik girdinizi aynı seçeneklerle verin. Dosya en çok 32 KiB olur ve `kaynak` alanı `sentetik` kalır. Klasör adı verilmeyen `yatirim` komutu önceki beş yıllık ufuk hesabıdır, değişmedi ([maliyet](p2.md)).

## B ve C kipi

| | B, varsayılan | C, yalnız kullanıcının açık seçimi |
|---|---|---|
| Ne için? | Hızlı ön arama | Geniş tarama ve bağımsız teyit |
| Komut | `yatirim KLASÖR` | `yatirim KLASÖR --mod C --kapsamli-onay` |
| Aday plan | En çok 12 | Bütün küme, en çok 72 |
| Değerlendirme (plan × tekrar × olağan ve kesintili yol) | 2.400 | 20.000, `--degerlendirme` 1.000–40.000 |
| Süre | 60 sn, `--saniye` 5–60 | 600 sn, `--saniye` 60–3.600 |
| İşçi süreç | 2, `--isci` 1–2 | 2, `--isci` 1–16 |
| Bellek hedefi | 2.048 MiB | 2.048 MiB, `--bellek-mib` 512–16.384 |
| Bağımsız teyit payı | Yok | %20, `--teyit-payi` 5–50 |
| Aday başına tekrar | En çok 200 | En çok 200 |

**C'yi yalnız komut satırındaki iki seçenek birlikte başlatır.** Girdi dosyasındaki bir alan, kayıt, süre aşımı veya B'nin belirsiz çıkması C'yi açamaz. Asistan, kullanıcı açıkça istemeden bu iki seçeneği yazmaz ve önce `yatirim-butce --mod C` ile bütçeyi gösterir. B ve C ayrı klasöre yazılır, biri ötekini değiştirmez.

**0.6.5-dev'den geçiş.** O sürümde `yatirim KLASÖR` 50 planın tamamını tarıyordu. Aynı kapsam artık C ile alınır. Plan kümesi 12 veya daha azsa (küçük örnekte 10) B de kümenin tamamını sayar ve kayıt bunu `tam_sayim` ile yazar. Kayıt şeması `filo-yatirim-sonuc-3` oldu. 0.6.5-dev kayıtları bu sürümle doğrulanmaz ve belgeye çevrilmez. 0.6.6-dev ve 0.6.6 kayıtları da bu sürümle doğrulanmaz, her kayıt kendi sürümüyle doğrulanır. Girdi şeması ve klasör adı verilmeyen `yatirim` değişmedi.

### B hangi 12 planı seçer?

1. Hiçbir şey yapmamak ve yalnız yeniden dağıtım, yani kaynak aktarımı.
2. Her yatırım bileşiminin bütçeye sığan **en geç** sipariş takvimi. En geç takvim bugünkü değeri en düşük, hizmeti en zor olandır. İlk ikiyle birlikte en çok sekiz yer, sonuç görmeden belirlenir.
3. Kalan en çok dört yer, ilk sonuçtaki en umutlu adayın en yakın takvimleri.

Listede her adayın seçilme nedeni yazar. Kümenin geri kalanı `denenmedi` durumundadır, tutarı ve hizmeti yazılmaz. B bu yüzden "en iyi plan" demez.

### Süre ve bellek koruması

Değerlendirme bütçesi koşudan önce en kötü duruma göre ayrılır, sığmayan iş baştan plana girmez. Süre ve bellek koşarken ölçülür. Sınır yaklaşınca yeni iş verilmez, başlamış işler biter, yalnız baştan kesintisiz tamamlanan gelecekler kullanılır. Hiçbir gelecek bitmediyse kayıt yazılmaz. Sınırlar işletim sistemi kotası değildir: başlamış iş yarıda kesilmediği için süre en uzun işin süresi kadar, bellek bir işin payı kadar taşabilir. Bir iş genellikle birkaç saniyedir, tamamen dolu bilgisayarda daha uzun sürer. Ölçülen süre ve bellek yalnız komut çıktısındaki `olcum` bölümündedir, kayda girmez, çünkü aynı iş planı her makinede aynı kaydı vermelidir.

**Yarım hesaptan kesin seçim çıkmaz.** Planlanan işlerden biri bile bitmediyse, hangi aşamada olursa olsun:

- `hesap.kismi` doğru, `karar.durum` `kismi` olur. `karar.en_iyi` ve `karar.ikinci` boştur. Ek tekrar ve teyit bölümlerinin sonucu da `kismi` yazar, değişim hesabı ve ayrı tohum kıyası yazılmaz.
- O ana kadar görülen plan yalnız `karar.on_iz` altındadır ve hangi geleceklerden okunduğu yanında yazar. Komut çıktısında `secim` boştur, plan `on_iz` içinde "seçim veya öneri değildir" notuyla durur. Belgeler "Model içinde: GİTME" yazar ve sipariş takvimi vermez.
- `kalan` neyin eksik kaldığını tek tek yazar. Aynı `--onbellek` klasörüyle yinelemek biten işleri kullanır. Önbellek yalnız ham sayım tutar, seçim saklamaz.
- `yatirim-dogrula` yarım kaydı aynı yarım iş planıyla yeniden üretir, tamamlamaz.
- Son iş, sınır aşılırken bitmişse iş planı tamdır ve kayıt kesintisiz koşunun aynısıdır. Aşım komut çıktısında `olcum.sinir_icinde` altında görünür.

## Belirsizlik üç aşamada daraltılır

| Aşama | Kim? | Hangi gelecekler? | Ne karar verir? |
|---|---|---|---|
| Taban | Bütün adaylar | İlk 16 ortak gelecek | Yalnız eleme |
| Ek tekrar | Kararı değiştirebilecek en çok 4 aday | Tabanda kullanılmamış, sayısı baştan belli gelecekler: B'de 32, C'de 64 | Seçim, **yalnız bu geleceklerden** |
| Teyit, yalnız C | Dondurulmuş en çok 8 aday | Girdinin özetinden türeyen, hiç kullanılmamış tek tohum | Seçimi değiştirmez, doğrular veya açık bırakır |

- **Rakip**, seçimin yerini alabilecek plandır: bütçeye sığar, hizmeti kesin yetmez değildir ve seçimle eşlenmiş maliyet farkının %95 aralığı bütünüyle pahalı tarafta değildir. Tam eşit maliyet elemez. Rakipler her aşamadan sonra **o anki seçime göre baştan** bulunur. Ek tekrar daha pahalı bir plana geçerse, tabanda pahalı durduğu için sınanmamış bir plan yeniden rakip olabilir. Liste `karar.rakipler` içindedir.
- **Sınanmayan rakip.** B'de ek tekrarda sınanmayan, C'de teyide sığmayan rakip `karar.sinanmayan` içinde adıyla durur. Karar açık kalır ve teyit `dogrulandi` yazamaz.
- **Ne zaman ek tekrar?** Daha ucuz ama hizmeti kesin olmayan bir plan varsa, uygun bir rakibin maliyet farkı sıfırı kesiyorsa veya kesin uygun plan yoksa. Seçilen plan ve yedeği de aynı geleceklerde yeniden sınanır. Hepsi eşlenmiştir: her aday aynı geleceği yaşar.
- **Çifte sayma yok.** Taban, ek ve teyit gelecekleri birbirine eklenmez. Adaylar tabana bakılarak seçildiği için taban sonucu iyimserdir, bu yüzden karar taze geleceklerden okunur.
- **Sonuca bakıp durma yok.** Tekrar sayıları koşudan önce bellidir. Hiçbir aşama "yeterince iyi çıktı" diye erken bitmez veya uzamaz. Yalnız süre ve bellek koruması kısaltabilir, o zaman kayıt kısmi olur.
- **Teyit.** Önce adaylar, kural, tohum ve tekrar sayısı dondurulur, özeti kayda yazılır. Sonra tek grup koşar. Her adayın altı koşulu ve seçimle maliyet farkı için bütün aralıklar **birlikte** en az %95 güvenlidir (Bonferroni düzeltmeli Student t). `dogrulandi`: seçim her koşulu sağlar, dondurulan her rakip ya kesin pahalıdır ya da bir koşulu sağlamaz ve dışarıda rakip kalmamıştır. `dogrulanmadi`: seçim bir koşulu sağlamaz veya her koşulu sağlayan daha ucuz rakip vardır. Geri kalan her şey `belirsiz`, karar açık kalır. Doğrulanmayan seçimi belgeler öneri olarak sunmaz.
- **Seçimin belirsizliği ile teyidin güvencesi ayrıdır.** Seçim ek tekrarın aralıklarından okunur, her aralık tek başına %95'tir. Teyidin birlikte %95 güvencesi yalnız dondurulan adaylar içindir. Öteki planlar bütçeyle veya önceki aşamaların tek tek %95 aralıklarıyla elenmiştir, bu eleme güvenceye girmez. Bu yüzden `dogrulandi`, kümenin en iyisinin kanıtlandığı anlamına gelmez.
- `karar.acik` listesi kararın neden kesinleşmediğini yazar. Boş liste yalnız tam sayılan, kısmi olmayan, bütün rakipleri teyide giren ve teyidi geçen seçimdedir. B'de hiçbir zaman boş olmaz.

Kayıttaki `ek_tekrar` ve `teyit_grubu`, her aday için hangi koşulun hangi sınıra ne kadar yakın olduğunu (`marj`), tabandaki ve şimdiki durumu, maliyet farkını ve seçimin değişip değişmediğini gösterir. Sayfada "Belirsizlik nasıl daraltıldı?" bölümü aynı sayılardır.

### Tutar hangi geleceklerden gelir?

Ana tutar, plan tablosu ve yatırımsız yolla fark 16 taban geleceğinin ortalamasıdır, çünkü denenen bütün planlar yalnız orada birlikte koşar. Ek tekrar ve teyitte sınanan planın tutarı kendi gelecek sayısıyla ayrıca yazılır. Büyük örnekte seçilen takvim, milyon TL: tabanda 16 gelecekte 524,5, B'nin ek tekrarında 32 gelecekte 524,5, C'nin ek tekrarında 64 gelecekte 526,3, teyitte 200 gelecekte 525,1. Bunlar aynı takvimin farklı sentetik geleceklerdeki ortalamalarıdır, aralarındaki fark kazanç veya kayıp değildir. İki planın farkı yalnız aynı aşamanın içinde okunur.

### Değişim hesabı hangi planı ölçer?

Tutar, iskonto, eşik, bütçe ve koşul değişimleri taban geleceklerinde hesaplanır. Ek tekrar seçimi değiştirebildiği için kayıt hangi planın ölçüldüğünü `duyarlilik.kiyas` ile yazar, belgeler de aynı cümleyi taşır.

| `kiyas` | Durum | Belgelerde |
|---|---|---|
| `secim` | Taban seçimi son seçimle aynı | Dönüm noktaları seçilen takvimindir |
| `baska_plan` | Ek tekrar başka plana geçti | Satırlar "son seçimin değil, taban seçiminin değerlendirmesi" diye etiketlenir, tutar notları ve sütunları da "taban seçimi" der. Yalnız ayrı tohum satırı seçilen planla kıyaslanır ve bunu yazar |
| `yok` | Tabanda kesin seçim yoktu | "Değişim hesabı bu seçim için kullanılamaz" yazar, dönüm noktası verilmez |

Son seçimin denenen koşullardaki kendi durumu her zaman `duyarlilik.hedef_kosul` içindedir, risk satırları oradan okunur.

## Önbellek

```powershell
python -B -X utf8 scripts/lab.py yatirim yatirim2 --onbellek onbellek1
```

Önbellek yalnız bu seçenekle açılır ve yalnız verilen klasöre yazılır. Klasör yeni, boş veya daha önce bu komutun açtığı bir önbellek olmalıdır. Verilmezse hiçbir şey saklanmaz.

- **Anahtar** motorun ve yüklediği bütün yerel dosyaların kodu, Python sürümü, girdinin benzetimi etkileyen bölümü, koşul, tohum ve tekrardır. Bunlardan biri değişince eski sonuç okunmaz.
- Tutar, bütçe, eşik, iskonto ve adlar benzetimi değiştirmez. Bunlar değişince günler yeniden yürütülmez, yalnız para ve karar yeniden hesaplanır. Teyit grubunun tohumu girdinin tamamından türediği için C'de teyit her girdi değişikliğinde yeniden koşar.
- **Dosyaya güvenilmez.** Her dosyanın özeti ve biçimi denetlenir (darboğaz, kapatma ve iz sonuçları dahil), uymayan yok sayılır. Özet imza değildir, bilerek değiştirilen dosyayı yakalamaz. Bu yüzden her koşuda rastgele seçilen kayıtlar baştan hesaplanıp karşılaştırılır. Bir uyuşmazlık çıkarsa önbellek kapatılır ve her şey baştan hesaplanır. Kesin denetim `yatirim-dogrula` komutudur, önbelleği hiç okumaz.
- Klasör 512 MiB'a ulaşınca yeni kayıt yazılmaz, eskisi sessizce silinmez.

## Yönetici özeti, fizibilite ve sunum

`yatirim-belge KAYIT_KLASÖRÜ YENİ_KLASÖR` üç dosya yazar: `ozet.html` (tek A4 sayfa), `fizibilite.html` (13 bölüm, basılabilir rapor) ve `sunum.pptx` (13 slayt, standart OOXML, her nesnesi düzenlenebilir). Ek paket gerekmez, benzetim yapılmaz. Sayılar yalnız kayıttan okunur, üç belge aynı cümle kaynağını kullanır. Karar, takvim, işletme dahil bugünkü değer, yatırım yapmama yolu, alternatifler, belirsizlik, kararı değiştiren koşullar, riskler, varsayımlar, deney kimliği ve kısa İngilizce özet yer alır. Gerçek yatırım kutusu her zaman **GİTME** yazar, çünkü girdi sentetiktir. Kayıt imzası tutmuyorsa belge üretilmez. HTML belgeleri Ctrl+P ile PDF olarak kaydedilir.

## Bir komut durursa

Çıkış kodları değişmedi: 0 tamam, 1 eksik paket veya sınıflanmamış hata, 2 durdurulan işlem. Artık hata çıktısında neden, `SSP-AŞAMA-SINIF` kodu, işlem kimliği ve paket içindeki dosya ile satır da yazar. Girdi değeri, dosya yolu, seçenek değeri ve kullanıcı adı yazılmaz.

```powershell
python -B -X utf8 scripts/lab.py yatirim yatirim1 --tani-kaydi tani1.json
```

`--tani-kaydi` aynı bilgiyi yalnız hata olursa ve yalnız sizin verdiğiniz yeni `.json` dosyasına yazar. Kendiliğinden kayıt tutulmaz.

## Ne sorar?

Lokomotif sayısı beş yılda toplam %30 artıyor. Hangi yatırım hangi yıl sipariş edilmeli, ne zaman devreye girmeli? Aranan plan, tanımlı küme içinde her yıl bütçeyi ve zamanında çıkış eşiğini, ortak kesinti yılında da ayrı eşiği sağlayan en düşük bugünkü maliyetli plandır. Aynı geleceklerde dört yol kıyaslanır: hiçbir şey yapmamak, eldeki kaynağı yeniden dağıtmak, kademeli yatırım ve ikinci seçenek.

## Tek zincir

Hizmet ve maliyet ayrı tablolardan toplanmaz. Aşağıdaki zincir her plan için gün gün yürür.

1. **Filo.** `artis_yuzde` yalnız lokomotif sayısıdır ve doğrusal artar: 10, 11, 11, 12, 12, 13. Yalnız toplam yuvarlanır. Görev planı, arıza hızı, rutinler ve periyodik bakım ayrı girdilerdir.
2. **Gün.** `rota.py` o günün hatlarını, ekiplerini, vardiyalarını ve lokomotiflerini çizelgeler, görevleri ve yedekleri dağıtır. Ekip yetkisi yoksa boş hat iş görmez. Zamanında hazır uygun yedek varsa görev aksamaz.
3. **Sefer.** `rams.py` hizmet süresinde arıza eşiğini doldurur. Yolda arızalanan lokomotif çekilir, o günün kalan görevleri yeniden dağıtılır. Bu olay ayrı sayılır, aksama sayılmaz.
4. **Atölye.** `filo.py` arıza onarımını ve periyodik bakımı aynı sıraya koyar. Her yerde bir iş yapılır, iş gece durur ve ertesi iş günü kaldığı yerden sürer. Sıra, atölyeye **geliş anına** göredir. Arızalı lokomotifin gelişi çekilip vardığı andır, bakımınki gün başıdır. Dün akşam arızalanıp sabah 07:00'de varacak lokomotif, 06:00'da hazır bekleyen bakımı durdurmaz.
5. **Yıl geçişi.** Arıza birikimi, atölye sırası, yarım iş ve bitmeyen rutin yeni yıla aynen geçer. Ömrü dolan yatırımın kaynakları yıl başında çıkar (aşağıda).
6. **Para.** Aksayan görev, yolda kalma, onarım saati ve periyodik bakım sayıları aynı benzetimden gelir ve birim tutarla çarpılır.

Bir geleceğin süreleri, kesintileri, arıza eşikleri ve onarım süreleri plandan önce üretilir. Bütün planlar aynı geleceği okur. **Eşlenen şey arızanın günü değil, eşiğidir.** Eşik takvimle değil hizmet saatiyle dolar, bu yüzden aynı lokomotif iki planda farklı günde arızalanabilir.

## Plan kümesi ve en iyilik sınırı

Örnekte iki yatırım var: ikinci torna ile ekibi, ikinci atölye yeri. Her biri 1–4. yıllarda sipariş edilir ya da hiç edilmez. Yeniden dağıtım ya bugün yapılır ya da yapılmaz. Küme 5 × 5 × 2 = 50 plandır. **C tamamını benzetir**, bütçeyi aşanlar da görünür kalır. B en çok 12 tanesini dener. Aynı geçmişi paylaşan planlar yılı da paylaşır, bu yüzden 50 planda 300 ayrı plan yılı yerine 208 yıl düğümü koşar. Paylaşım sonucu değiştirmez (test edildi).

C'nin seçimi bu 50 planın, B'ninki yalnız denenen planların, bu tekrarların ve bu varsayımların en iyisidir. Kısmi yatırım, kiralama, yıl içinde sipariş, bir yatırımın ikinci kez alınması ve gördüğüne göre karar değiştiren plan kümede yoktur. Beşinci yılda verilen sipariş ufuk içinde devreye giremeyeceği için sayılmaz.

**Yeniden dağıtım ek işgücü yaratmaz.** Vardiyayı kaydırabilir, kısaltabilir, yetkiyi ve önceliği değiştirebilir. Bir ekibin vardiyasını tek dakika bile uzatan girdi reddedilir. Daha uzun çalışma, ek ekip olarak `yatirimlar` içine yazılmalıdır.

**Geniş ortak kesinti** (`stres_genis`), tabandaki `stres` alanının vurduğu kaynak türünü yatırımla gelen kaynaklara da yayar:

| `stres` içinde | Taban koşul | Geniş koşulda ek olarak kapanan |
|---|---|---|
| `hatlar` dolu | Yazılan hatlar | Devredeki yatırımın bütün hatları |
| `ekipler` dolu | Yazılan ekipler | Devredeki yatırımın bütün ekipleri |
| `atolye_yer` ≥ 1 | O sayıda taban yeri | Devredeki yatırımın bütün atölye yerleri |
| Boş veya 0 | Tür çalışır | Hiçbir şey, o türün yeni kaynağı da çalışır |

Tabanda açık kalan hat, ekip ve atölye yeri geniş koşulda da açıktır. İki yerden biri kapanıyorsa öteki çalışır. Büyük örnekte torna ve bir atölye yeri vurulur, bu yüzden yeni torna ve yeni atölye yeri de kapanır, yeni torna ekibi görevdedir ama tornası yoktur.

## Karar kuralı

| Sıra | Kural |
|---|---|
| Bütçe | O yıl verilen siparişlerin toplamı o yılın bütçesini aşamaz. Artan bütçe devretmez. |
| Hizmet | Yıllık aksayan görevin %95 aralığı **bütünüyle** sınırın içindeyse `saglar`, dışındaysa `asar`, sınır aralığın içindeyse `belirsiz`. |
| Ortak kesinti | Kesinti yılında aynı kural ayrı eşikle uygulanır. |
| Maliyet | Kalan planların en düşük bugünkü maliyetlisi. Tam kesirle hesaplanır. |

`karar.durum` alanı `secildi`, `esit`, `belirsiz`, `uygulanamaz` veya `eksik` olur. Son üçünde kazanan yoktur ve `en_iyi` boştur. `aday` yalnız sınıra en yakın planı gösterir, öneri değildir. Eşit maliyette az yatırım, sonra geç sipariş seçilir ve bütün eşitler yazılır. Girdide `null`, sıfır değil **bilinmiyor** demektir. Tek bir tutar veya kaynak bile bilinmiyorsa durum `eksik` olur.

## Maliyet

| Kalem | Zaman | Kural |
|---|---|---|
| `yatirim` | Sipariş yılının başı | Tutarın tamamı. |
| `isletme` | Yıl sonu | Taban gider, yeniden dağıtım gideri, ömrü dolmamış devredeki yatırımın yıllık gideri. |
| `bakim` | Yıl sonu | Periyodik bakım adedi ve onarım saati. Onarım, arızanın olduğu yıla yazılır. |
| `kesinti` | Yıl sonu | Aksayan görev ve yolda kalma. İki ayrı olaydır, aynı sefer iki kez sayılmaz. |
| `kalinti` | 5. yıl sonu | Ömrün kullanılmayan yıllarının tutardaki doğrusal payı, eksi. Ömrü dolanda sıfır. |

Bütün tutarlar aynı fiyat yılındadır ve tek reel oranla iskonto edilir. Kurulum günlerinin zararı ayrı tutar olarak **eklenmez**: kapanan hat ve atölye benzetimde görev aksatır, bedel oradan gelir. Amortisman ve vergi yoktur.

**Fiziksel ömür ile muhasebe ömrü ayrıdır.** `omur_yil`, kaynağın devreye girişten sayılan **hizmet yılıdır**. Hattı, ekibi ve atölye yeri `giriş + omur_yil − 1` yılının sonuna kadar çalışır, `planlar[].son_yil` bu yılı yazar. Sonraki yıl başında kapasite ve yıllık gider birlikte biter. O gün çıkan atölye yerinde yarım iş varsa kalan süresiyle boş bir yere, yoksa sıranın başına geçer. Muhasebedeki amortisman süresi, defter değeri ve vergi kalkanı bu alandan okunmaz ve hesaplanmaz. `kalinti` da defter değeri değildir, kullanılmayan hizmet yıllarının tutardaki payıdır. Yenileme siparişi ve söküm gideri kümede yoktur: ömrü ufuk içinde dolan yatırım yerine yenisi gelmez, sayfa bunu "Ömrü doldu" diye gösterir. Küçük örnekte ömür 3 yıl olsaydı `d0-2` yine seçilir, kalıntı kalkar ve maliyet 14.838.944 TL olurdu. İki yıl olsaydı 3, 4 ve 5. yıldan en az biri tornasız kalır ve uygulanabilir plan çıkmazdı.

## Elde doğrulanan küçük örnek

`examples/yatirim-kucuk.json` rastlantı içermez. Tek torna 06:00–14:00 açıktır, her lokomotif her gün 2 saat torna görür. Üç lokomotif 08:00, 10:00 ve 12:00'de biter ve seferlerine yetişir. Üçüncü yıl gelen dördüncüsü 14:00'te biter, 13:00 seferi her gün kaçar. Her lokomotif yılda bir gün bakıma girer ve o gün görevi aksar. Kurulum, siparişten sonraki yılbaşından önce tornayı 5 gün kapatır.

| Plan | Aksayan görev, 1–5. yıl | Bugünkü maliyet, TL |
|---|---|---|
| Hiçbir şey, `d0-0` | 3, 3, 365, 365, 365 | 12.015.894, hizmet yetmez |
| 1. yıl sipariş, `d0-1` | 18, 3, 4, 4, 4 | 12.448.127 |
| **2. yıl sipariş, `d0-2`** | 3, 18, 4, 4, 4 | **10.492.495** |
| 3. yıl sipariş, `d0-3` | 3, 3, 380, 4, 4 | 11.370.447, hizmet yetmez |

`d0-2` için %10 iskontoyla, v = 1 / 1,1:

- yatırım 10.000.000 × v = 9.090.909
- işletme 1.000.000 × (v + v² + v³ + v⁴ + v⁵) + 500.000 × (v³ + v⁴ + v⁵) = 4.818.412
- bakım 50.000 × (3v + 3v² + 4v³ + 4v⁴ + 4v⁵) = 671.380
- kesinti 10.000 × (3v + 18v² + 4v³ + 4v⁴ + 4v⁵) = 258.243
- kalıntı 10.000.000 × 7 / 10 × v⁵ = −4.346.449

Toplam 10.492.495 TL. `test_filo.py` günleri, `test_yatirim.py` tutarları bu elle yazılmış sayılarla karşılaştırır, 10 planın hepsini ayrı formülle yeniden hesaplar.

## Büyük örneğin sonucu

Aşağıdaki tablo C kipindeki yetkili test kaydındandır: 50 plan, 16 ortak gelecek, 208 yıl düğümü, tabanda 1.216.448 benzetilen gün. Bütün sayılar sentetiktir. B aynı planı 12 aday içinden seçer ve ortak planların tutarları iki kayıtta aynıdır.

| Tabanda | Hiçbir şey | Yalnız yeniden dağıtım | Seçilen `d1-4-2`, karar açık |
|---|---|---|---|
| Bugünkü maliyet, milyon TL | 537,9 | 518,1 | **524,5** |
| Zamanında çıkış, 1–5. yıl, % | 98,5 · 97,6 · 95,6 · 95,0 · 88,2 | 98,6 · 97,9 · 96,7 · 96,3 · 94,0 | 98,6 · 97,9 · 98,1 · 97,6 · 98,4 |
| Durum | Hizmet yetmez | Hizmet yetmez | Uygun |

- **Takvim.** Yeniden dağıtım bugün. İkinci atölye yeri 2. yılın başında sipariş, 3. yılda devrede. İkinci torna 4. yılın başında sipariş, 5. yılda devrede.
- **Yatırımsız sınır.** Hizmet eşiği 2. yıla, 11 lokomotife kadar kesin korunur.
- **Neden bu sıra?** Yeniden dağıtımdan sonra 2–4. yıllarda en çok atölye sıkışır. Yatırımsız filoda 13. lokomotifle torna öne geçer: 5. yılda ek torna 277, ek atölye yeri 32 aksamayı kaldırır. Yalnız atölye yeri 5. yılı (%96,2), yalnız torna 4. ve 5. yılı (%96,0) kurtarmaz. İkisi de gerekir.
- **İkinci seçenek.** `d1-4-1`, atölyeyi bir yıl önce sipariş eder, 3,4 milyon TL pahalıdır (2,4–4,3).
- **Daha ucuz ama belirsiz.** `d1-4-3` tabanda 1,0 milyon TL ucuzdur, fakat 3. yılda %97 eşiğini kesin sağlamaz. B'nin 32 taze geleceğinde ortalama 100,06 aksama çıktı, izin verilen 100,14. Eşik %96'ya inerse seçilir.
- **Bağımsız teyit kesin sonuç vermedi, karar açık.** 3 aday dondurulup 200 görülmemiş gelecekte bir kez sınandı, 20 aralık birlikte %95. `d1-4-2` bütün koşulları sağlıyor, en dar yerde 19,0 aksamalık pay var. `d1-4-1` 4,0 milyon TL pahalı (3,7–4,3). `d1-4-3` ise 1,6 milyon TL ucuz ve 3. yılda ortalama 101,15 aksama (97,4–104,9), izin verilen 100,14: eşiği sağladığı da sağlamadığı da kesin değil. Daha çok tekrar bu soruyu daraltır, ama asıl karar %97 eşiğinin gerçekten bu düzeyde gerekip gerekmediğidir.
- **Ayrı tohumlar.** Üç yeni tohumun üçünde de aynı plan seçilir. Bu, 0.6.5'ten kalan daha gevşek bir sınamadır, bağımsız teyidin yerine geçmez.
- **Ne değiştirir?** Taban geleceklerinde ve seçilen takvime göre hesaplandı. Arıza hızı %50 artarsa veya bütün rutinler %10 uzarsa torna 2. yıla, atölye 1. yıla çekilir (`d1-2-1`). Eşik %98 olursa yine `d1-2-1`. Ortak kesinti yeni tornayı ve yeni atölye yerini de vurursa hiçbir plan eşiği kesin sağlamaz. İskonto %0–20 arasında seçim değişmez.
- **Tutar payı.** Torna 50.000.000 TL'yi aşarsa (bugün 48.000.000, yaklaşık +%4,2) ne 2. ne 4. yılın bütçesine sığar ve uygun plan kalmaz. Bu, önerinin en dar yeridir. Atölye yeri de 50.000.000 TL'yi aşarsa (bugün 30.000.000) uygun plan kalmaz. Torna 4.025.881 TL'nin altına inerse bugün bütçeye sığmayan `d0-1-3` seçilir. Aksayan görev bedeli 292.587 TL'yi aşarsa `d1-4-1`, 499.756 TL'yi aşarsa `d1-2-1` seçilir.

## Tablolar nasıl okunur?

- **Darboğaz.** Her kaynak ailesine sırayla bir birim eklenir (hat ile ekip birlikte, atölyede bir yer), aynı gelecekler yeniden yürür, kalkan aksama sayılır. En çok kaldıran o yılın darboğazıdır. Dört tekrar kullanır. Küçük eksi değer görülebilir, çünkü günün öncelik kuralı açgözlüdür ve ek kaynak sıralamayı değiştirir.
- **Kapatma.** Son yılın ilk 30 gününde tek bir hat, ekip veya atölye yeri kapanır, yıla eklenen aksama yazılır. Yıl başındaki durum aynıdır.
- **Tutar eşikleri.** Tek bir tutar 0 ile 5 katı arasında değişirken kararın döndüğü **bütün** noktalar, sırasıyla. Maliyet her tutarda doğrusaldır, bu yüzden karar yalnız iki planın maliyeti kesişince veya bir sipariş bütçeye girip çıkınca değişir. İki tür nokta da kesin kesirle bulunur, bugün bütçeye sığmayan plan da izlenir. `tl`, önceki kararın geçerli olduğu son tam liradır, bir lira ötesinde yeni karar geçerlidir. `kat` altı basamaktır ve 1'e doğru yuvarlanır. `neden` alanı `butce` veya `maliyet` olur. Hizmeti yetmeyen planı uygun yapmaz.
- **Yüzdeler.** Zamanında çıkış bir ondalıkla yazılır. Bu yazım değeri eşiğin öte yanında gösterecekse basamak artar: eşik %97 iken %96,96 değeri %97,0 diye yazılmaz. Karar her zaman yuvarlanmamış değerle verilir.
- **İz.** Toplam aksaması ortalamaya en yakın tekrar. İki 3B sahne ve haftalık çizelge bu izi oynatır. Büyük örnekte iz 262 haftadır. Haftalar pazartesi başlar, baştaki ve sondaki eksik hafta da listededir, bu yüzden haftaların toplamı `iz.toplam` ile aynıdır. Sahnedeki yerler temsilidir, ölçülü yerleşim değildir.
- **Pencereler.** 30, 90 ve 365 günlük aksama ayrı deney değil, aynı yürütmenin ilk günleridir.

## Modelin sadeleştirmeleri

- Aynı gün aynı işlemin bütün adımları tek süre düzeyini paylaşır. RAMS deneyi her adımı ayrı çekiyordu. Böylece benzer günler tekrar kullanılır, uçlar ise bir gün içinde birlikte oynar.
- Atölyeden dönen lokomotifin hazır saati tam saate yukarı yuvarlanır (`teslim_adimi`).
- **Bu iki sadeleştirmenin etkisi ölçüldü.** Her adım ayrı süre çekince ve lokomotif tam dakikasında dönünce, denenen dört planın (hiçbir şey, yeniden dağıtım, seçilen, ikinci) yıllık durumları aynı kaldı. Zamanında çıkış oranı en çok 1,0 puan oynadı.
- Atölyeye giren lokomotifin bekleyen rutini orada yapılmış sayılır. Bitmeyen rutin ertesi güne eklenir, aynı işlem bir günde iki kez yapılmaz.
- Ekip vardiyası her gün aynıdır. Rutin ve görevler hafta gününe göre değişir. Resmî tatil yoktur.
- Arıza hızı yıla göre girdiden okunur, yıl içinde sabittir. Yatırım arıza hızını değiştirmez.
- Parça stoku, manevra, mevsim, yakıt, personel işe alım süresi ve sefer gecikmesinin süresi yoktur.
- Süreler, olaylar ve arızalar birbirinden bağımsız çekilir. Birlikte kötüleşme yalnız ortak kesinti yılında ve adı yazılı koşullarda sınanır.
- `study`, `site_plan`, `outage` ve `optimize` kapasite toplamlarıyla çalışır, gün ve görev düzeyinde karar vermez. Bu yüzden burada çağrılmaz. Ortak kalanlar: takvim, iskonto, artış kuralı, güven aralığı, çizelge, tahsis ve arıza yürütmesi.
- `rota.py` bu pakette hız için iki işleve ayrıldı. Rota ve RAMS örneklerinin çıktısı değişmedi.

## Belirsizlik neyi söylemez?

Aralıklar yalnız tekrar sayısından gelir. Tekrar artınca daralır, varsayım doğrulanmış olmaz. Taban ve ek aşamada her yılın aralığı tek başına %95'tir, beş yıl ve kesinti yılı için birlikte güvence vermez. Birlikte güvence yalnız C'nin teyit grubunda vardır. Ek tekrardan sonra bile seçim ile kıyas aynı taze geleceklerden okunur, bu yüzden bağımsız teyit yerine geçmez. t aralığı yıllık aksamanın tekrarlar arasında yaklaşık normal dağıldığını varsayar, az tekrarda ve sıfıra yakın aksamada bu kaba bir yaklaşımdır. Duyarlılık koşulları 10 tekrar kullanır ve tabanın seçimiyle kıyaslanır, bu yüzden orada `belirsiz` daha sık çıkar.

## Hesap sınırları ve ölçülen süre

Girdi en çok 16 lokomotif, 14 görev, 8 hat, 10 ekip, 3 yatırım, 4 işlem, 72 plan ve 200 tekrar içerir. Aşan girdi koşudan önce reddedilir. Kipin bütçesine sığmayan plan kümesi de koşudan önce reddedilir.

Büyük örnek, 28 işlemcili bilgisayarda. **Ölçüm sırasında bilgisayar boş değildi**, başka işlerin aynı anda kullandığı çekirdek sayısı ikinci sütundadır. Boş bilgisayarda süreler daha kısa olur.

| | Başka işlerin yükü | Süre | İşlemci süresi | Bellek tepesi | Kapsam |
|---|---|---|---|---|---|
| B, soğuk | 14 çekirdek | 30 sn | 58 sn | 407 MiB | 12 / 50 plan, 780 değerlendirme |
| B, sıcak önbellek | 17 çekirdek | 3 sn | | | aynı kayıt, bayt bayt |
| B, yalnız tutar ve iskonto değişti, sıcak | 7 çekirdek | 4 sn | | | önbelleksiz 26 sn (8 çekirdek yükte), aynı kayıt |
| B, arıza hızı değişti, sıcak | 5 çekirdek | 21 sn | | | eski sonuçlardan okunan 0 |
| C, soğuk | 18 çekirdek | 250 sn | 485 sn | 1.043 MiB | 50 / 50 plan, 6.660 değerlendirme, teyit dahil |
| C, sıcak önbellek | 8 çekirdek | 5 sn | | | aynı kayıt, bayt bayt |

**Yoğun bilgisayarda B 60 saniyeye sığmayabilir.** Geliştirme sırasında işlemci tamamen doluyken bir B koşusu 48,2 saniyede kendini durdurdu, darboğaz ve kaynak kapatma sınamaları yapılmadı. Bu sürüm böyle yarım kalan iş planında seçim vermez, `d1-4-2` yalnız ön izdir. Kayıt kısmi çıkarsa aynı `--onbellek` klasörüyle yeni bir kayıt klasörüne yineleyin, biten işler yeniden koşmaz. Ölçümde böyle yinelenen koşu tam bitti.

**B'nin kısa süresi hızlanma değildir, daha az iş yapmasındandır.** Motorun hızı aynı kapsamda ölçüldü: 50 plan, 16 gelecek, bütün koşullar ve üç tohum, 8 işçi, iki sürüm dönüşümlü ikişer koşu. Ortalama olarak 0.6.5-dev 100 sn ve 602 işlemci sn, 0.6.6-dev 72 sn ve 428 işlemci sn, bellek 2.691 ve 2.160 MiB. Süre %28, işlemci süresi %29, bellek %20 azaldı. İki sonuç sözlüğündeki 16.179 değerin hiçbiri farklı değil. İşlemci sayısı ve önbellek sonucu değiştirmez (test edildi).

Süre ve bellek ölçümleri 0.6.6-dev adayında alındı. 0.6.6'nın hesap kodu aynıdır, ölçüm yinelenmedi.

## 0.6.5-dev'den farklar

- Varsayılan `yatirim KLASÖR` artık B'dir, tam tarama C'ye taşındı.
- Tutar eşiğinin nedeni düzeltildi: bir katta hem maliyetler eşitlenip hem bütçe tavanı dolunca neden `maliyet` yazılır, çünkü bütçe olmasa da karar orada değişirdi. Eski sürüm bu durumda `butce` yazıyordu.
- `yatirim-butce`, `yatirim-belge`, `--onbellek`, `--tani-kaydi`, ek tekrar ve bağımsız teyit eklendi.
- Yarım kayıttan kesin seçim kaldırıldı, sınanmayan rakip kayda ve teyit kuralına girdi, tutarın dayanağı ve değişim hesabının ölçtüğü plan bütün çıktılara yazıldı.
- 0.6.6-dev'e göre yalnız dört ifade düzeltildi: ayrı tohum satırının kıyası, ek tekrarın yapılmama nedeni, taban seçimine ait tutar notları ve teyidin doğrulamadığı seçimin başlığı. Kararlar ve sayılar aynıdır.
- Günlük çizelge hesabı hızlandı, sonuçları değişmedi. Rota, RAMS ve kesinti deneylerinin sonuçları aynıdır.

## Girdi

Başlıca alanlar: `filo` (artış, katılım yılı, haftalık rutin, bakım fazı), `turler` (özellik, beş yıllık arıza hızı, periyodik bakım, onarım süresi dağılımı), `gorevler` (başladığı yıl, hafta günleri, saat, özellik, planlı lokomotif), `hatlar`, `ekipler`, `atolye`, `sure_duzeyi`, `gunluk_olay`, `yeniden_dagitim` (yalnız vardiya, yetki, öncelik, vardiya uzamaz), `yatirimlar` (tutar, 1–60 yıl fiziksel ömür, devre yılı, yıllık gider, eklenen kaynak, kurulum), `butce`, `hizmet`, `stres`, `maliyet`, `teyit`, `duyarlilik`. Bütün sayılar tam sayı, tutarlar TL'dir. Fazla veya eksik alan reddedilir.

Bütün adlar, tutarlar ve kayıtlar kurgudur. Bağlayıcı saha, yatırım, mevzuat veya emniyet kararı yoktur. `saha_karari` boştur, emniyet kapısı `bekliyor`. T09b, T11b ve T13b ile saklı bağımsız T03 ve T05 kabulü açık kalır.

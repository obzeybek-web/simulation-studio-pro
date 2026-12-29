# Simulation Studio Pro · Yerel kullanım

Python 3.12 ve WebGL 2 destekli bir tarayıcı gerekir. Hazır HTML’yi okumak için Python gerekmez. Üretim için ek Python paketi, internet, Node veya hesap gerekmez. PowerShell’de bu skill’in ana dizininde çalıştırın. Arşivdeki dosyaları aynı dizin yapısında tutun.

## Hızlı başlangıç

```powershell
python -X utf8 -B scripts/studio.py form
python -X utf8 -B scripts/studio.py kesfet --ornek rail --amac "Görevler zamanında yetişir mi?"
python -X utf8 -B scripts/studio.py dene --ornek rail --cikti "sabah"
python -X utf8 -B scripts/studio.py dogrula --kayit "sabah"
python -X utf8 -B scripts/studio.py dene --ornek depot --cikti "rampalar"
```

Her deneyde yeni çıktı adı kullanın. Klasördeki `rapor.yerel.html` dosyasını çift tıklayın. İnternet erişimi veya yan dosya gerekmez. Fareyle kamerayı döndürün, tekerlekle yakınlaştırın. İlk ayrışmaya, görev düğmesine veya kaynak etiketine tıklayın. Boşluk oynatır, R kamerayı sıfırlar. Görünüm kaybolursa olay tablosu ve veriler korunur. Yeni hesap için yerel komutu çalıştırın.

### Kendi dosyanız

Kendi dosyanızla `kesfet`, `dene`, `yuk`, `butce`, `kuyruk` veya `form` çalıştırınca bilgisayarda bir **onay penceresi** açılır. Hesap ancak orada "Onayla" düğmesine basınca başlar. Sohbette "evet" yazmak onay değildir. Uzaktaysanız pencere yine yalnız bilgisayarda açılır. Yukarıdaki yerleşik örnekler pencere açmaz.

- **Onay komutla biter.** Aynı dosyada `kesfet`, ardından `dene` iki pencere açar. Ne deneyeceğinizi biliyorsanız doğrudan `dene` çalıştırın, tek pencere açılır.
- **Takma adlar.** Ekranda ve `paylasim.html` içinde kimlikler `Kaynak 02`, `Görev 03`, demiryolunda `Araç 07`, kuyrukta `İş 04` diye yazılır. Pencerede "Kaynak kimliklerini göster" veya "Görev kimliklerini göster" seçilirse rakam içeren ya da en çok üç karakterli kimlikler görünür. Ada benzeyen kimlik takma adla kalır.
- **Yalnız yerel.** `--yalniz-yerel` ekler veya pencerede işaretlerseniz ekrana yalnız `bitti` yazılır. Hata olursa yalnız kod görünür. Raporu kendiniz açarsınız.
- **Yapay zekâ** ham dosyanızı ve adında "yerel" geçen kayıtları açmaz, pencereye tıklamaz. Bu bir kuraldır. Aynı bilgisayarda komut çalıştırabilen bir yapay zekâyı durduran teknik bir engel yoktur.

Hata kodları ve pencerenin ayrıntısı: [onay penceresi](firsat.md#onay-penceresi).

### Kayıt klasörü

| Dosya | İçerik |
|---|---|
| `rapor.yerel.html`, `deney.yerel.json`, `olaylar.yerel.jsonl`, `karar.yerel.json` | Gerçek kimlikli yerel kayıt. Paylaşmayın |
| `paylasim.html` | Paylaşım kopyası. Kimlikler takma addır, başlık ve amaç yoktur. Saatler, süreler ve sonuçlar gerçektir, göndermeden önce kendiniz bakın |
| `izleme.yerel/` | `izle` kayıtları ve notlarınız |
| `manifest.json` | İlk beş dosyanın değişiklik denetimi |

`--cikti` verilmezse klasör `deneyler/` altında açılır. Yalnız yerel kipinde `paylasim.html` üretilmez.

### Türkçe girdiyi eşleme

İstemci becerisi kullanıcının açıklamasını model ve parametrelere dönüştürür. Komut satırındaki `--amac` sınırlı bir niyet kontrolüdür. Örneğin “A hazırlığı 12 dakika önce başlarsa görev yetişir mi?” için açıkça `--kaynak A --erken 12` verin. Tek ve açık erken hazırlık ifadeleri dışında sayısal seçenekleri ayrıca belirtin. “Ekip ekleme” kısıtında yeni kaynak yaratmayın. “Geçişi azalt” talebi için izinli modelin yeni bir kopyasında kaynak geçiş süresini değiştirin. Özel tablodan gelişigüzel kural veya uygunluk çıkarmayın. Bu sürümde girişteki dosya kendi başına C’yi veya bir komutu başlatamaz.

```powershell
python -X utf8 -B scripts/studio.py dene --dosya examples/plan.csv --yerel-izin --baslangic 2027-01-04T00:00:00+03:00 --kesim 09:00 --alan rail --kaynak A --erken 12 --cikti "plan-12"
python -X utf8 -B scripts/studio.py dene --dosya examples/rail.json --yerel-izin --hazir A 605 620 --cikti "gec-hazirlik"
```

İki komut da `--dosya` kullandığı için onay penceresi açar.

`--yerel-izin` yalnız yerelde okuma yetkisi varsa kullanılır, onay yerine geçmez. Kullanıcı dosyaları yoluyla sentetik örnek verilse bile kaynağı kullanıcı girdisi olarak işaretlenir. CSV ve XLSX için saat dilimli başlangıç ve karar kesimi zorunludur. Bir günlük listenin saatleri eksikse önce `kesfet` ile eksikliği görün. Önerilen örnek pencereyi gerekçeyle düzenleyip `--aralik 09:30 10:30` ekleyin. Çıplak sayılar daima başlangıçtan itibaren tam dakika. Bilinmeyen değerler sıfıra dönüştürülmez. `--kaynak` ve `--hazir` dosyadaki gerçek kimliği ister, takma adı tanımaz.

## Aylık tarama ve gün seçimi

```powershell
python -B scripts/studio.py kesfet --ornek ay --amac "Hangi günlerde görevler aksayabilir?"
python -B scripts/studio.py dene --ornek ay --cikti "ocak-1"
python -B scripts/studio.py dogrula --kayit "ocak-1"
```

Bu sentetik örnek 1–31 Ocak 2027 arasında altı kaynak ve otuz görev kullanır. Bir güne basınca iki sahne o günün ilk farklı atamasına, yoksa ilk açığına, o da yoksa ilk görevine gider. Kaynak ve açık filtreleri temizlenir. Geç sınırı seçerek aynı görevde bütün kaynakların hazır olma zamanlarını aralığın diğer ucuna taşıyın. İki sınır olası bütün atamaları kapsamaz. Tek tekrar yalnız erken sınırı içerir. Gri çizgili hücrede o gün başlayan bir plan kaydı yoktur. Önceki iş o gün de sürebilir.

- **4 Ocak** — A için 10.00–10.10 hazır olma aralığını ve iki dakika geçişi inceleyin. En çok on dakika kazanmak ilk uçta G03’ü kurtarır. 10.08 sonrasına kalınırsa yetişmez.
- **8 Ocak** — G06 gece yarısını geçer. Geçişle birlikte F ancak 00.27’de döner. 00.15 G07 açık kalır, tam 00.27’deki G08 yetişir.
- **11 Ocak** — B gecikse bile F uygunsa G10 karşılanır. **25 Ocak** günü aynı iki kaynak için rekabet eden dört görevden ikisi açık kalır. Bu durum tek bir aksama günü sayılır.

Çubuklar, o gün en az bir görevin açık kaldığı tarama sayısını toplam tarama sayısına böler. Solda mevcut düzen, sağda seçilen aday görünür. Ortalama açık görev ise o gün kaç görevin karşılanamadığını gösterir. Bir görevi yalnız başladığı günde sayın. Hesap gün sınırında sıfırlanmaz. Sahnelerin başlıklarındaki sayılar seçili koşunun tüm planına aittir. Takvimdeki örnek çekilişler ilk iki sınırı ve bağımsız C teyidini içermez. Çekilişlerdeki bağımsız eşit olasılıklı dakikalar bir varsayımdır. Sıfır gözlem garanti vermez.

Saat dilimi başlangıçtaki sabit ofsettir. Günler 1.440 dakikadır. Yaz saati geçişi modellenmez. Her fiziksel kaynak yalnız bir ilk hazır olma aralığı taşır. Sonraki müsaitlik her atamadan ve geçiş süresinden gelir. Her gün tekrar eden bakımı bu alanla temsil etmeyin. Yeni tarih için aynı aracı ayrı kaynak olarak çoğaltmayın. Günlük adetler tek başına saatli takvim üretmez.

`deney.yerel.json` içindeki `stats.daily` tüm planlı günleri ve toplamları taşır. `scenarios` ile `olaylar.yerel.jsonl` erken veya sabit koşuya, varsa `late_scenarios` geç koşuya aittir. Konsol özetinde kayıt boşlukları ilk ve son görev günü arasındadır. Mevcut düzende açık görülen tekrar sayısına göre ilk beş gün gösterilir. Kayıt şeması 4, model şeması 1’dir. Şema 1–3 kayıtları eski dosya adlarıyla doğrulanır. Eski deneyi değiştirmeden yeni dizine üretin. Bu sürüm eski `yuk` kontrol noktasını sürdürmez. Süre dolarsa yarım taramadan karar üretilmez.

## Veri sözlüğü

Örnekler [demiryolu](../examples/rail.json), [soğuk depo](../examples/depot.json), [tablo](../examples/plan.csv). JSON v1 için `schema, title, kind, origin, cutoff, resources, tasks` gerekli. `kind` alanı rail, depot veya general. Saatler sabit UTC farkı bulunan yerel gece yarısından itibaren tam dakika. Yaz saati geçişli dönemleri önceden tek, tutarlı bir zaman eksenine dönüştürün. Tarihsiz grupları birleştirmeyin. Satır numarası JSON dizisinde 1'den başlar.

| CSV veya XLSX | JSON | Anlam |
|---|---|---|
| tür | resources / tasks | kaynak veya görev |
| kimlik | id | Büyük ve küçük harfleri korunmuş benzersiz kod |
| zaman | ready / at | Kaynağın en erken hazır olma anı veya görevin sabit başlangıcı |
| son | latest | En geç hazır olma. Boşsa bilinen ilk değer sabit alınır. |
| süre | duration | Yalnız görev için pozitif dakika. 1,5 saat de geçerli. |
| uygun | eligible | Görevde A ve B alternatifse tabloda A&#124;B, JSON’da iki elemanlı liste |
| geçiş | transfer | İlk kullanım ve her tekrar öncesi gereken tam dakika, yalnız kaynakta. |
| bilgi | known | Bu kaydın karar verene ne zaman ulaştığı. Karar kesiminden sonra olamaz. |

UTF-8 CSV, noktalı virgül veya virgül ayıracı. XLSX tek görünür sayfa, tek başlık satırı, değerler metin ya da tam dakika. Excel tarih seri sayıları yerine saatleri **metin** olarak yazın. Formül, makro, birleşik hücre ve dış bağlantı kullanmayın. 8 MiB girdi, en çok 200 kaynak ve 10.000 görev. Modelde her görev bir bölünmez uygun kaynak ister. Birden fazla ekip gerektiren işler için bu sürüm güvenli sonuç vermez.

## 0.3.0 ile kararı sınama

### Doğru deney ailesini seçme

```powershell
python -B -X utf8 scripts/studio.py yonlendir --amac "S14"
python -B -X utf8 scripts/studio.py dene --ornek rail --amac "A 12 dakika erken" --cikti sabah-12
python -B -X utf8 scripts/studio.py kuyruk
python -B -X utf8 scripts/studio.py dene --ornek depot --bilgi-bedeli 3 --cikti bilgi-3
```

Yönlendirme komutu aşağıdaki otuz sorunun kodunu veya tam soru metnini tanır. Hiçbir yönlendirme çalışma izni vermez. S11 için mutlaka rezervasyon içeren model verin. “A 12 dakika erken” gibi tek ve açık süre değişimini ayrıştırır. Belirsiz ifade, olumsuzluk ya da çakışan sayıda durup isteği netleştirin. Serbest metni yorumlayan ana katman skill'i çalıştıran asistandır.

**Kuyruk** için [örnek veriyi](../examples/queue.json) inceleyin. Yerel kopyanızı `kuyruk --dosya "isler.json" --yerel-izin` ile karşılaştırın. Bu komut onay penceresi açar. Dakika cinsinden varış, bölünemez işlem süresi, uygun kaynak kimlikleri ve o kaynakların çakışmayan vardiya sınırları gerekir. Her iş yalnız bir kaynak tutar. Geçiş süresi gerekiyorsa işlem süresine dahil edin. İşin tamamı tek vardiyaya sığmalı. Bitiş anı yeni kullanıma açıktır. Her olay anında gelmiş ve sığan işler, geliş sırasıyla veya en kısa iş önce kuralıyla kaynak kimliği sırasına göre atanır. Aynı öncelikte giriş sırası korunur. Gelecekteki gelişlere bakılmaz.

Gözlem ufkundan önce girenler sayılır. Çıkan, işlemdeki ve bekleyen işlerin toplamı girişe eşittir. Henüz başlamamış iş için gözlenen bekleme alt sınırdır. Örnekte kısa işi öne almak toplam beklemeyi azaltırken J1 ve J4'ün beklemesini artırır. Çıktıda bu işleri ve her atamanın başlangıcını görün. İki kuralın tamamlanan iş sayıları eşitse önce toplam, sonra en uzun bekleme karşılaştırılır. Bu karşılaştırmanın çıktısı konsolda JSON'dur. Sabit başlangıçlı görev ekranı ayrı bir deney ailesidir.

**Bilgi değeri** için soğuk depo örneği H1 ve H2'ye eşit ağırlık verir. Tam bilginin değeri 8 birimdir. Önceden öğrenmenin maliyeti 3 ise net fayda 5 olur. Maliyet 8 olduğunda fark sıfırdır. H3'ü de içeren en kötü maliyet karşılaştırması ayrı gösterilir. Ücret gerçek para sayılmaz.

### Açık seçilen C için önizleme

```powershell
python -B -X utf8 scripts/studio.py butce --ornek rail --mod C --izgara 5 10 15 --ortak-gecikme 9 --tekrar 100 --kayip 7
```

Önizleme hesap başlatmaz. Bu örnekte 10 plan × 100 tarama, seçili iki plan için 125 eşlenmiş teyit ve dört ayrı stres değerlendirmesi vardır. Birlikte 1.254 değerlendirme eder. Ortak gecikme iki uçta tüm kaynaklara uygulanır, seçimi ve tarama ortalamasını değiştirmez. Bu bir korelasyon tahmini değildir.

Yalnız kullanıcı C'yi seçtiğinde aynı seçeneklerle `butce` yerine `dene` verip `--kapsamli-onay --cikti "deney-c"` ekleyin. `--butce` 20–20.000 arasında toplam değerlendirme tavanı, `--teyit-payi` 0.1–0.5 arasında hedef pay, `--saniye` en çok 600, `--tekrar` aday başına üst sınırdır. Tam sayıya yuvarlama ve aday sayısı nedeniyle gerçek payı önizlemede kontrol edin. `--kayip` kaçırılan görev başına ortak puandır. Sıralamayı etkilemez. `--esik` görev cinsindendir. Tek aday taramada dondurulur. Bağımsız teyitte yalnız bu aday ve taban karşılaştırılır, dolayısıyla teyit ailesinde tek hipotez vardır. Başka adayın teyit verisi üzerinden seçimi yasaktır.

### Tekrar ve değişiklik denetimi

`yuk` komutunda `--isci 1` veya `--isci 2` kullanın. Kayıt noktası değişmez girdiye, motor sürümüne ve tohuma bağlıdır. İşçi sayısı ve parça büyüklüğü değişebilir. `events` sıralı olay ve sonuç zincirinin özetidir. Tahmin edilen başarım ölçüsünden ayrıdır. Yeni sürümde yük testi olay özetlerini de üretir.

[Kanıt eşlemesi](evidence.csv) her kapsam satırının hangi kontrolle ilişkili olduğunu gösterir. Bu eşleme tam kabul belgesi değildir. [Bağımlılık kilidi](lock.json) teslim edilen kaynakların ve yerel Three.js paketinin özetlerini içerir.

## Bilimsel sınırlar

- Görev başlangıçları zaman sırasına göre gruplanır. O andaki kısıtlara göre en çok işi karşılayan bire bir atama seçilir. Bitiş anı kaynağı serbest bırakır, geçiş süresi eklenir. Geciken görev açık kalır, otomatik ileri atılmaz. Bu sabit başlangıç modelinde gün geneli optimum veya genel bir kuyruk çözümü vaat edilmez.
- B modu taban dahil en çok 12 aday ve 2.400 değerlendirme. Olası dakika birleşimleri tekrar sınırına sığıyorsa tam sayım yapılır. Diğer durumlarda ilk örnek en erken, ikincisi en geç sınır, kalanlar bağımsız ve eşit ağırlıklı çekilişlerdir. Uçlar tarama ortalamasına dahildir. Bu oran tarihsel risk veya kalibre tahmin değildir. İlk görünüm yalnız ilk örneği gösterir. Aynı gerçekleşmedeki kararları karşılaştırın.
- C yalnız açık kullanıcı isteğinde `--mod C --kapsamli-onay --tekrar 2000 --saniye 600 --esik 0` ile açılır. Varsayılan bütçede en çok 16.000 tarama ve 4.000 bağımsız teyit değerlendirmesi. Seçilen tek adayı yeni çekilişlerle tabana karşı sınar. %95 Hoeffding aralığının altı ve tarama farkı eşiği aşmalıdır. Fark ölçüsü, tekrar başına açık görev azalmasıdır. Hesap tek CPU sürecindedir. Süre aşımında yarım rapor yayımlanmaz.
- Soğuk depo örneği ayrı bir rezervasyon modelidir. İki rampanın da önceden ayrılması ancak açık izinle mümkündür. İlk iki dünya eşit ağırlıklı varsayılır. H3 ve sonrası stres kontrolüdür. Maliyetler örnek birimlerdir. Daha çok bilinmeyen veya farklı kayıp tercihleri doğrudan gerçek karara çevrilmemelidir.
- Hazır veri ile olayların çizimine dayalı temsili hareketleri ayırın. Ölçülü varlık, fizik denklemi, gerçek zamanlı saha bağlantısı ve aktarma kumandası kapsanmaz. Eksik saatlerde aralıkları görüntüdeki tek örnekle karıştırmayın.
- `deney.yerel.json` tüm seçenekleri, özetleri ve tekrar sayılarını içerir. `olaylar.yerel.jsonl` iki gösterim izini verir. `karar.yerel.json` ilk kararı korur. `manifest.json` değişiklik denetimi içindir. Kullanıcı kimliğini doğrulayan imza yerine geçmez. Yerel dosyaları okuma hakkı olan alıcılarla sınırlandırın. `rapor.yerel.html`, etiketler, amaç ve zamanlar dahil izinli model verilerini gömer.
- İlk karar değişmez. Örneğin `python -B scripts/studio.py izle --kayit sabah --durum kısmi --not "Bir vardiyada denendi"` ile ek kayıt bırakın. Not metni yalnız `izleme.yerel/` içinde kalır, ekrana yazılmaz. Uygulama olmadan gözlem kaydı yazılamaz. Geri bildirim otomatik model eğitmez.

## Yeniden üretim ve aktarım

```powershell
python -X utf8 -B -m unittest discover -s tests -v
python -X utf8 -B scripts/studio.py yuk --ornek rail --adet 100000 --parca 50000 --nokta "tekrar.json"
python -X utf8 -B scripts/studio.py yuk --ornek rail --adet 100000 --nokta "tekrar.json"
```

Son iki komut yalnız taban politikası altında 100.000 tekrarı iki parçada çalıştırır. Deneme sırası, motor, veri, tohum veya sürüm değiştiğinde aynı kontrol noktası kullanılamaz. B ve C araması otomatik kaldığı yerden sürmez. Bu yetenek yalnız `yuk` için vardır. Aynı ortamı, veri kopyasını ve sürüm paketini saklayın. Geri dönüş için son doğrulanan klasörü yeni dizinde kullanın.

Beceri paketi istemciler için ortak SKILL.md, CLI ve isteğe bağlı OpenAI arayüz üst verisi sağlar. Doğrudan dosya yolundan çağrılabilir. Kalıcı kullanıcı düzeyi kayıt ve üç ayrı istemcide canlı kabul bu paketten bağımsızdır. Üç boyutlu çekirdek Three.js r187, MIT lisansıyla klasik yerel paket olarak gömülür. Lisansı assets/LICENSE-three.txt içinde ve raporda bulunur.

## Kapsam yönlendirmesi

Aşağıdaki örneklerde desteklenmeyen yöntem için yapılabilecek en ileri güvenli işi belirtin. İleri modüller için [391 kayıtlık eşleme](scope.csv) içindeki takip kimliğini kullanın. Sınıf sütunu keşif fizibilitesini, durum sütunu bu sürümün kanıt sınırını belirtir. Kimlikleri metin olarak içe aktarın.

- **S01 · Demiryolu. “İki araç hazır, iki görev neden aksasın?”** Eş zamanlı uygunluk ve ikameyi dene.
- **S02 · Üretim. “İkinci istasyonu hızlandırayım mı?”** İşlem süreleri ve sıralı istasyonlar gerekiyorsa kuyruk modülüne aktar.
- **S03 · Depo. “Ay sonu stok yeterliyse sevkiyatları karşılar mıyım?”** Kaynak giriş çıkışları doğrulanmadan stok yeterliliği verme.
- **S04 · Eğitim. “İki atölyenin saatini ayırsam?”** Atölyeleri zaman aralığı olan kaynaklara eşle, çoklu koltuk için ayrı kapasite modeli iste.
- **S05 · Satın alma. “Ucuz teklif daha mı ekonomik?”** Eşit kapsam ve maliyet yılı olmadan en ucuz teklifi seçme.
- **S06 · Personel. “Toplam saat yeterli mi?”** Tek görevli yetkin personeli eşle, grup gerekiyorsa vardiya modeline aktar.
- **S07 · İnşaat. “Paralel iki işten sonra ne zaman başlayabiliriz?”** Öncelik grafiği ile kritik yolu doğrula.
- **S08 · Yazılım. “Kuyruğum niye büyüyor?”** Sabit başlangıç karşılaştır, beklemeye izinli tekil kaynaklarda kuyruk komutunu kullan.
- **S09 · Enerji. “Tüketimi azaltmadan tepeyi düşürebilir miyim?”** Tepe yük ve enerji toplamını ayır, enerji modeline aktar.
- **S10 · İhale hazırlığı. “İki bağımsız kontrol gerçekten bağımsız mı?”** Aynı veriyi ve yöntemi paylaşan iki kontrolü bağımsız sayma.
- **S11 · Soğuk depo. “Hangi rampayı önceden ayırayım?”** İki rampalı modelde sabit rezervasyon ve ortak gecikmeyi dene.
- **S12 · Hastane idaresi. “İkişer kişilik odalarda iki boş yer yeter mi?”** Yatak kapasitesi ve birlikte kullanım kuralını sor, klinik öneri verme.
- **S13 · Liman. “İkinci vinç beklemeyi azaltır mı?”** Tekil vinç rezervasyonu yapılabilir, ortak alan kısıtı için yeni model gerekir.
- **S14 · Çağrı merkezi. “Kısa işi önce almak herkese yarar mı?”** Kuyrukta önce gelen ve kısa iş önceliğini dene. Daha çok bekleyen işleri ayrıca göster.
- **S15 · Tedarik zinciri. “İki tedarikçi yeterli yedek mi?”** Ortak tedarikçi riskini bağımsızlık varsayımıyla gizleme.
- **S16 · Bakım ve stok. “Bir yedek parçayı başka merkeze yollayayım mı?”** Depolar arası transfer için stok zamana bağlı modellenmeli.
- **S17 · Ulaşım. “Daha sık çıkış için araç sayısı yeterli mi?”** Tek araçla sabit görev atamasını dene, yol süresi bilinmiyorsa koşul koy.
- **S18 · Haberleşme. “Çift hat kesintiyi önler mi?”** Ortak hat arızası için ağ uzmanlığı gerekir.
- **S19 · Çok ajanlı yazılım. “İkinci ajan gecikmeyi düşürür mü?”** Bağımsız ajan sayısı ile gecikmenin yarıya ineceğini varsayma.
- **S20 · Hizmet ekonomisi. “Pahalı kapasite hangi değerde anlamlı?”** Maliyet eşiğine göre kapasite planı için ekonomik model iste.
- **S21 · RAMS. “En sorunlu seri hangisi?”** Kullanım maruziyeti ve tekrar arıza eşlemesi olmadan seri sıralama.
- **S22 · E-ticaret. “Uyarı kaç siparişi kurtardı?”** Önlenen sipariş sayısı için karşılaştırma grubu ve etki varsayımı gerekli.
- **S23 · Dijital ikiz. “Boş görünen istasyon gerçekten boş mu?”** Veri gecikmesini doğrula, canlı durum çıkartma.
- **S24 · Elektrik ve ısı. “Isınmanın nedenini tek eğriden çıkar.”** Bir eğriyle tek fiziksel neden belirleme.
- **S25 · Mekanik. “Görüntüden parçanın dayanacağını onayla.”** Ölçü, yük ve malzeme kanıtı olmadan onay verme.
- **S26 · Afet senaryosu. “100 koşuda olay yok, risk sıfır mı?”** Sıfır gözlemi kesin sıfır risk sayma, aralık ver.
- **S27 · İnsan ve organizasyon. “Vardiya değişince verim arttı, sebep vardiya mı?”** Eş zamanlı değişimleri ayırmadan etki atfetme.
- **S28 · Bilimsel araştırma. “Bu veriye uyan tek denklem nedir?”** İki denklemle de uyumlu veride ayırt edici ölçüm iste.
- **S29 · Oyun ve animasyon. “60 karede çalışan model iki kat hızlı mı?”** Ekran hızını model zamanından ayır.
- **S30 · Planlama ve transfer. “Önceki depodaki kuralı aynen taşı.”** Yeni alanı doğrula, geçmiş parametreleri otomatik taşıma.

# Erken uyarı: haftalık inceleme kapasitesi hangi araçlara?

0.6.7-dev ile eklenen, 0.12.3-dev paketinde hesabı değişmeyen model `erken-1.1`. Yalnız yerel ve sentetik P3 deneyi. Python 3.12 ile bu paketin skill dizininde çalıştırın. Ek paket gerekmez.

```powershell
python -B -X utf8 scripts/lab.py erken-uyari uyari1
python -B -X utf8 scripts/lab.py erken-uyari-dogrula uyari1
```

Kullanılmamış bir klasör adı seçin. Örnek birkaç saniye sürer. Komut `erken-uyari.html` ve `erken-uyari.json` yazar. Doğrulama bütün hesabı aynı girdiden yeniden yapar ve iki dosyayı bayt bayt karşılaştırır. Başarısızsa sonucu kullanmayın. HTML tek başına, çevrimdışı açılır.

| Seçenek | Ne yapar? |
|---|---|
| `--kapasite 8` | Haftalık inceleme sayısını değiştirir, 1–12. Listede yoksa kıyasa eklenir ve aralıklar buna göre genişler. |
| `--ornek sinyalsiz` | Kayıtların arızayı hiç haber vermediği karşı örnek. |
| `--ornek seyrek` | Model kurmaya yetmeyecek kadar az arızalı karşı örnek. |
| `--dosya kesit.json --yerel-izin` | Kendi sentetik kesitiniz, en çok 4 MiB. Dosya yalnız okunur. |

Doğrulamada aynı seçenekleri yazın.

## Ne sorar?

"Önümüzdeki hafta hangi araçlar için inceleme kapasitesi ayırmayı denemeliyim, basit sıra kuralıyla kıyasla." Deney bunu iki ayrı soruya böler.

1. **Kıyas: hangi sıra daha iyi?** Açıklanabilir bir risk modeli ile tek işarete bakan basit bir kural aynı araçları, aynı haftaları ve aynı sabit kapasiteyi kullanır. İki sıra da yerlerin hepsini doldurur. Bu bir ölçümdür, öneri değildir.
2. **Öneri: önümüzdeki hafta hangi araca, hangi saatte yer ayrılsın?** Araç adı ancak sıranın dayanağı kilitli dış dönemde tuttuysa çıkar. Tutmadıysa liste boştur ve nedeni yazılır.

Cevap her zaman bir deneme önerisidir. `saha_karari` boştur, `emniyet` alanı `bekliyor` kalır.

## Sonuç beş adımda nasıl okunur?

1. **Başlık.** "Öneri yok" ile başlıyorsa hiçbir araca yer yazılmamıştır. Aşağıdaki sıralardan liste çıkarmayın.
2. **Öneri kutusu.** Araç, gün, saat ve ekip. Kapasitede boş kalması gereken yer sayısı da buradadır.
3. **Kıyas.** İki sıranın ve rastgele seçimin listeye aldığı arıza, arıza çıkmayan ve sonucu bilinmeyen inceleme sayısı.
4. **Önerinin dayanağı.** Önerilen yolun dış dönemde 100 incelemede kaç arızayı listeye aldığı ve varsayılan puanın kaçını istediği.
5. **Kararı ne değiştirir?** Eşikler, başka kapasiteler, ekip ve hat kaybı.

## Karar sabahı ne biliniyordu?

Karar her pazartesi 00.00'da verilir. Tek kural şudur: **kayda girdiği gün karar gününden önce olmayan hiçbir satır okunmaz.** Olayın günü yetmez, kaydın günü aranır.

| İşaret | Tanımı |
|---|---|
| Bildirim | Son 28 günde olan ve o sabaha kadar kaydedilen bildirim sayısı |
| Arıza | Son 91 günde olan ve o sabaha kadar teyit edilen arıza sayısı |
| Bakım | Kayıttaki son bakımdan son sayaç okumasına kadar çalışma, saat |
| Gözlem | Son ölçülen gözlem puanı, 0–100 |
| Çalışma | Son dört haftanın haftalık çalışması, saat |

Araç şu durumlarda iki listeye de girmez ve nedeni yazılır: 28 günden kısa geçmiş, onarımda görünme, 14 günden eski sayaç, 42 günden eski gözlem. Arızalanmış ama kaydı henüz girilmemiş araç o sabah sağlam görünür. Bu araç-haftalar ayrıca sayılır (`gizli_arizali`).

**Sızıntı denetimi.** Her karar satırında, o sabahtan sonra öğrenilen bütün kayıtlar sahtesiyle değiştirilir ve işaretler yeniden hesaplanır. Tek işaret değişirse komut durur ve kayıt yazılmaz.

## Dönemler nasıl ayrıldı?

1. **Eğitim ve ayar.** Beş ağırlıklı cezalı lojistik modelin cezası (1, 10 veya 100) ve kıyaslanacak basit kural (en çok arıza, bakımdan beri en çok çalışan, en çok bildirim, en yüksek gözlem) ayar döneminde seçilir. Rakip, dört kuralın orada en iyisidir.
2. **Dondurma.** Son model dış dönemin ilk sabahı kurulur ve bir daha değişmez. Ufku ve 14 günlük kayıt bekleme süresi dolmamış pencere eğitime girmez.
3. **Kilitli dış dönem.** Ceza, kural, ağırlık ve eşikler buradan etkilenmez. Son iki hafta kayıt süresi dolmadığı için sayılmaz.

Ufuk karar gününü içerir, bir sonraki pazartesiyi içermez. Ufku dolmadan filodan ayrılan ve o ana kadar arızalanmayan aracın sonucu **bilinmiyor** olur, arızasız sayılmaz (sağdan sansür).

## Ne ölçülür?

- **Arıza tekil olaydır.** İki haftalık ufukta aynı arıza iki pencerede görünür ama bir kez yakalanır. Boş ve isabetli inceleme ise araç-pencere olarak sayılır. İki payda karıştırılmaz.
- **Yakalanan** arıza, arızalanan aracın o hafta listede olduğu anlamına gelir. **Kaçan**, sıralanabilen ama listede olmayan araçtaki arızadır. Sıralanamayan araçtaki arızalar ayrı yazılır (`kapsam_disi`).
- **Fark**, 100 inceleme başına ek yakalanan arızadır. **Rastgele** satırı aynı kapasitenin rastgele kullanımından beklenen sayıdır, olasılıkla doğrudan hesaplanır.
- **Aralık.** Araçlar ve dört haftalık ardışık bloklar ayrı ayrı 4.000 kez yeniden örneklenir, geniş olan kullanılır. Vardiyaya sığan kapasitelerin aralıkları birlikte %95 olacak biçimde genişletilir (Bonferroni).
- **Kalibrasyon.** Beklenen ve gerçekleşen arızalı hafta, beş risk grubu, Brier kazancı ve sıralama ayrımı. Aralık yalnız dış dönemin belirsizliğini taşır, modelin eğitim hatasını taşımaz. Bu yüzden iyi kurulmuş bir modelde de `sapma` 20 kesitin birinden sık çıkar.
- **Eşik.** Yakalama değeri 8, inceleme yükü 1 puan varsayılır. Riski 1/8'in altındaki araca yer ayırmak bu varsayımla karşılığını vermez. Puanlar maliyet değildir. Risk yüzdesi dış dönemde tutmadıysa eşik kullanılmaz ve sayfada gösterilmez.
- **Karşılık.** Önerilen yol dış dönemde ayrıca ölçülür: 100 incelemede listeye giren tekil arızanın alt ucu, gereken sayıyı (100 × yük / değer) geçmelidir. Sonucu bilinmeyen inceleme de yer harcar ve paydada kalır.

## Öneri hangi durumda çıkar?

Eşikler girdidedir, sonuçtan önce konur. **Önce kıyas**, ilk tutan satır geçerlidir.

| `durum` | Koşul | Denenebilecek sıra (`yontem`) |
|---|---|---|
| `yetersiz` | Model kurulamadı, dış dönemde sınanamadı ya da orada 20 görülebilir arıza yok | Yok |
| `sigmaz` | İstenen kapasite vardiyaya sığmıyor | Yok |
| `sinyalsiz` | İki sıra da rastgele seçimi kesin geçemiyor | Yok |
| `model` | Farkın aralığı bütünüyle eşiğin (1) üstünde ve model rastgeleyi kesin geçiyor | Model |
| `kural` | Aralık bütünüyle ters yönde eşiğin altında ve kural rastgeleyi kesin geçiyor | Basit kural |
| `esit` | Aralık bütünüyle eşiğin içinde | Basit kural, ancak rastgeleyi kesin geçiyorsa |
| `belirsiz` | Diğer her durum | Yok |

**Sonra öneri.** Denenebilecek bir sıra varsa şu basamaklar da tutmalıdır. İlk tutmayan basamak `kume_neden` (komutta `oneri_yok_nedeni`) olur ve liste boş kalır.

| Neden | Eksik kalan dayanak |
|---|---|
| `veri` | Eğitimde 30 teyitli arıza yok, ayar veya dış dönemde sıralanabilen araç yok, hesap kurulamadı |
| `yer` | Kapasite haftadaki inceleme yerinden büyük |
| `sira` | Kıyas denenebilecek bir sıra göstermedi |
| `yuzde` | Modelin risk yüzdesi dış dönemde tutmadı veya sınanamadı. Kurala da geçilmez |
| `puan` | Ayrılan yerin karşılığı varsayılan puanla kesin değil |
| `arac` | Önümüzdeki hafta sıralanabilen araç yok |
| `esik` | Hiçbir aracın riski eşiğe ulaşmıyor |

- Model yolunda yalnız riski eşiğe ulaşan araçlara yer yazılır, kapasitenin kalanı boş bırakılır.
- Kural yolunda araç başına risk yoktur. Liste bütün olarak ölçüldüğü için bütün olarak önerilir.
- `gelecek.kiyas_sirasi` iki sıranın ilk araçlarını kıyas için tutar, `oneri` alanı her zaman `false` olur.
- Model kullanılamazsa basit kural ancak kendi dayanağı da tutuyorsa yedek diye gösterilir.

`karari_degistiren` alanı eşiği, başka kapasiteleri ve kaynak kayıplarını sayıyla verir.

## Vardiya ve hat bağı

İnceleme, [günlük plandaki](rota.md) rutin işlerin yerini değiştirmez. Her gün çözülür, 150 dakikalık inceleme yalnız boş bakım hattına ve bakım yetkili ekibin boş saatine yazılır. Yalnız önerilen araçlar yazılır: birinci araç haftanın ilk yerine, ikinci araç ikinci yere. Bir araç haftada bir kez yazılır, kalan yerler saatleriyle boş gösterilir. Atama tutarsızsa komut durur. Dört koşul sınanır: plan, akşam ekibi yok, sabah ekibi yok, bakım hattı 14:00'e kadar kapalı. Aracın inceleme günü sahada olduğu bilinmez.

## Örnekte ne çıktı?

Üç yıllık sentetik kesit, 40 araç, 307 teyitli arıza. Kilitli dış dönem 76 hafta, görülebilir 153 arıza.

| Haftada | Model | En yüksek gözlem puanı kuralı | Rastgele | 100 incelemede fark (birlikte %95) | Sonuç |
|---|---|---|---|---|---|
| 3 | 62 | 52 | 12,0 | 4,4 (−2,2 ile 11,4) | belirsiz |
| **5** | **83** | **60** | **20,0** | **6,1 (2,1 ile 10,0)** | **model önde** |
| 8 | 105 | 69 | 32,0 | 5,9 (3,3 ile 8,7) | model önde |
| 12 | | | | | vardiyaya sığmaz, en çok 9 |

- Modelin 380 incelemesinin 297'sinde o hafta arıza çıkmadı. Kuralda bu sayı 320. İkisinde de sonucu bilinmeyen inceleme yok.
- **Öneri tek araçtır:** A06, Salı 14:00, risk %55,7. Kapasitedeki diğer 4 yer boş bırakılır, sıradaki aracın riski %8,8 ve eşik %12,5.
- **Dayanağı:** yalnız eşiğe ulaşan araçlara yer verilseydi 380 yerine 260 inceleme yapılır, 83 yerine 74 arıza listede olurdu. 100 incelemede 28,5 arıza (22,6 ile 34,2), gereken 12,5.
- Basit kural rastgele seçimi kesin geçti, ama doldurduğu yerlerin karşılığı kesin değil (15,8, aralık 10,8 ile 21,1). Bu yüzden yedek diye gösterilmez.
- Ufuk 14 gün olsaydı aynı 153 arıza 303 pencerede görünürdü. Model 90, kural 63 yakalardı.
- Akşam bakım ekibi yoksa inceleme yeri kalmaz. Sabah ekibi yoksa veya hat 14:00'e kadar kapalıysa haftada 3 yer kalır, öneri sığar.

**Bu sonuç nasıl kuruldu?** Sentetik dünyada sinyal bilerek var: gizli kusur en az 12 gün sonra arızaya döner, mekanik kusur gözlem puanını, elektrik kusuru bildirim sayısını artırır. Dünyanın sıklıkları 1–40 numaralı tohumlarla ayarlandı, teslim tohumu bu sırada kullanılmadı. Modelin önde çıkması kurulan dünyanın sonucudur, gerçek filoda böyle bir ilişki olduğunu göstermez.

**Aynı dünya yeniden çekilse?** Örnek tek kesittir. Aşağıdaki 300 kesit (tohum 2001'den başlar) öneri kuralı son hâlini aldıktan sonra ilk kez üretildi. Kuralın önceki hâliyle bakılmış kesitler bu sayılara katılmadı. Haftada 5 yerle:

| Kesit | Kıyas | Öneri çıkan |
|---|---|---|
| Sinyalli, 60 yeni | Model 48, belirsiz 12 | 43. Çıkmayan 17'nin 12'si `sira`, 4'ü `yuzde`, 1'i `esik` |
| Sinyalsiz, 200 yeni | Sinyalsiz 199, belirsiz 1 | 0, başka kapasitelerde de 0 |
| Seyrek, 40 yeni | Yetersiz 40 | 0 |
| Sinyalli, ayarda bakılan 40 | Model 38, belirsiz 2 | 33. Ayarda görüldüğü için iyimserdir |

**Kural yanlış üstünlük veriyor mu?** 200 yeni sinyalsiz kesitte hiçbir kapasitede model veya kural öne çıkmadı. Gerçek fark sıfırken aralıkların üçü birden sıfırı kesitlerin %99'unda (model–kural), %98,5'inde (model–rastgele) ve %95,5'inde (kural–rastgele) içerdi. Kalibrasyon 35 kesitte `sapma` dedi: iyi kurulmuş bir modelde bu söz beklenenden sık çıkar ve öneriyi gereksiz yere durdurabilir. Yön bilerek temkinlidir.

**Sınırları zorlayan kesitler.** `tests/erken_vaka.py` 16 geçerli karşı örnek kurar: rastgeleyi geçemeyen kural, az arızalı dış dönem, eşik üstü aracın olmadığı hafta, tutmayan yüzde, cumartesi okunan sayaç, 16 karakterli kimlik, sayaç artmadan yinelenen arıza, neredeyse boş dış dönem ve benzerleri. Hepsi komutu durdurmadan sonuç verir, dayanağı olmayanlarda araç önerilmez.

## Girdi: kesit ne taşımalı?

Şema `erken-uyari-1`, örnek [examples/erken-uyari.json](../examples/erken-uyari.json). Yanıltıcı kayıt düzeltilmez, nedeni söylenerek reddedilir.

| Kayıt | Zorunlu alanlar |
|---|---|
| Kaynak | Ad, sürüm, kesit günü, `salt_okunur`, `amac`, araç kayıtlarının SHA-256 özeti |
| Araç | Kimlik, grup, giriş ve ayrılış günü, tarihli sayaç okumaları |
| Arıza | Olay ve teyit günü, sayaç, iş emri (açılış, dönüş, kapanış, iş saati). Açık iş emri boş bitişle verilir |
| Bakım, gözlem, bildirim | Olay ve kayıt günü. Bakımda dönüş ve sayaç, gözlemde puan |

- Teyit günü boş kayıt arıza sayılmaz. Bildirim ve gözlem hiçbir zaman arıza yerine geçmez. Teyitli arıza iş emri olmadan kabul edilmez.
- Reddedilenler: özeti tutmayan kesit, mükerrer kimlik, aynı araçta aynı gün aynı türden ikinci kayıt, kaydı olaydan önce olan satır, kesit gününden sonraki kayıt, geri giden veya duruşta artan sayaç, çakışan duruşlar, yanlış birim.
- Maruziyet, hız ve sansür özeti yıllık güvenilirlik kesitinin aynı hesabıdır (`gecmis.py`). Yardımcı bilgidir, sıralamayı ve öneriyi etkilemez. O kesitin kuralına uymayan araç (dönem sınırında sayaç yok, 60'tan çok kayıt, iki arıza arasında sayaç artmamış) özetten çıkar. Kimliği ve nedeni `arsiv.ozet.disarida` alanında, sayfada ve komut çıktısında yazılır. `durum` `tam`, `kismi` veya `yok` olur, hiç araç kalmazsa hız üretilmez.
- Kontrol ufku (`ufuk_kontrol`) yeterli hafta bulamazsa ana sonucu durdurmaz, nedeni yazılır.
- `kapasite.secenekler` en çok 12 artan sayı taşır, `--kapasite` bunlara bir tane daha ekleyebilir.

`veri` alanı yalnız `sentetik` olabilir. Gerçek arşiv bu sürümde kapalıdır.

## Gerçek kullanım için ne eksik? (T13b)

Kayıt `on_kosul` alanında veri ve yetki eksiklerini ayrı ayrı döker. `gercek_onay` her zaman `false` olur: bütün alanlar doldurulsa ve bütün beyanlar yazılsa da sentetik veri gerçek onay vermez.

- **Veri:** göreve tahsis ve gerçekleşme, aracın hazır olma aralığı, inceleme sonucu ve yatırım ön süresi yok. Takvim ve görev listesi kısmi.
- **Yetki ve sınır:** veri sahibinin izni, teknik limit ve bakım belgesi, doğrulanmış maliyet, onaylı risk eşiği, bakım uzmanı ve emniyet değerlendirmesi. `beyan` alanına yazılan metin "doğrulanmadı" diye gösterilir.

İnceleme sonucu kaydı olmadan "uyarı arızayı buldu" veya "önledi" denemez. Bunun için uyarının gerçekten uygulandığı, önceden planlanmış bir saha denemesi gerekir.

## Geri dönüş ve uyumluluk

- **Modelden vazgeçmek.** `alternatif` alanına bakın. Basit kural ancak rastgele seçimi kesin geçtiyse ve ayrılan yerin karşılığını verdiyse yedektir. Değilse öneri de kalkar, bugünkü planınız sürer.
- **Model kimliği.** Ağırlıklar, eğitim günü ve ceza `model.kimlik` ile sabittir. Yeni kesit yeni model demektir. Eski kaydın üstüne yazılmaz, iki kayıt yan yana durur.
- **Paketten dönmek.** Bu sürüm yalnız ekleme yapar. 0.6.6'nın bütün komutları ve girdi şemaları aynıdır. Sorun olursa 0.6.6 paketine dönmek yeterlidir, bu sürümün kayıtları orada açılır ama doğrulanmaz.
- **Kayıtlar.** Her kayıt kendi sürümüyle doğrulanır. 0.6.6 ile üretilmiş `rota`, `rams` ve `yatirim` kayıtları 0.6.6 ile doğrulanır.

## Sınırlar

- Gölge değerlendirmedir: araçlar bu listelere göre incelenmedi. Listeye giren arıza, önlenen arıza değildir.
- İşaret ile risk arasındaki bağ ilişkidir, neden değildir. İşareti düşürmek arızayı düşürür denemez.
- Dış dönemdeki planlı bakım bazı arızaları kendiliğinden önlemiş olabilir. Kıyas eşittir, mutlak risk bu bakım düzenine bağlıdır.
- Bağımlılık araç ve dört haftalık blokla ele alınır. Bu varsayım sahada sınanmadı.
- Kapsam dışı: parça stoku, incelemenin bulma başarısı, maliyet, mevzuat ve emniyet uygunluğu.

T09b, T11b ve T13b ile saklı bağımsız T03 ve T05 kabulü açık kalır. Yukarıdaki 300 kesit, saklı bağımsız test yerine geçmez.

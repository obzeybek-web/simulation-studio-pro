# Saha akışı · Öğle yük treni neden lokomotifsiz kalıyor, ne değişirse yetişir?

**Simulation Studio Pro 0.6.8.** Bütün veriler sentetiktir. Saha, emniyet ve yatırım onayı yoktur. Testler, kimlikler ve uyumluluk: [SURUM.md](SURUM.md).

## Açılacak sayfalar

| Sayfa | Ne gösterir? |
|---|---|
| **[3B saha karşılaştırması](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/)** | Asıl sonuç: mevcut düzen ile öneri yan yana iki 3B görünümde, aynı saatte. Zaman çizelgesi, neden zinciri, darboğaz, stok defteri ve koşul tablosu |
| [Tek değişiklik yeter mi?](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/Karsi-Tek-Degisiklik/saha-akis.html) | Yalnız tek tek değişiklikler denenseydi: hiçbiri yetmez, öneri çıkmaz |
| [Erken uyarı](../erken-uyari/BASLA.md) | Bu sürümün ikinci deneyi: önümüzdeki hafta hangi araçlara inceleme ayırmayı denemeli? |

Sayfalar tarayıcıda hemen açılır. İndirilen HTML çift tıklamayla, internetsiz de çalışır. Aynı kayıt yanlarındaki `saha-akis.json` dosyasındadır.

![Mevcut düzen ve öneri aynı saatte](Kanit/sahne-0838.png)

## Kısa cevap

**Mevcut düzende dört görevden biri, G3, aksıyor.** L3 saat 13:41'de hazır olur, ihtiyaç 11:15'tedir: 146 dakika geç. G1'in lokomotifi de gecikir, ama uygun yedek L5 görevi zamanında aldığı için bu aksama sayılmaz.

**Kritik parça stokunu bir artırmak tek başına yetmez.** Parça gelince sıra test hattına ve serbest bırakma yetkilisine kayar, G3 yine 21 dakika gecikir. Stok ile erken serbest bırakma birlikte yeter. Öneri bunlara erken ambarı ve test hattında yeniden işi ekler.

| Temel koşul | Mevcut düzen | Öneri |
|---|---|---|
| Aksayan görev | **1 (G3)** | **0** |
| Yedekle kurtulan görev | 1 (G1) | 0 |
| Plandaki araçların toplam gecikmesi | 167 dk | 0 dk |
| Araçların hazır olana kadar sahada geçirdiği süre | 1169 dk | 772 dk |
| Bunun beklemesi | 662 dk | 265 dk |
| Darboğaz | Fren kontrol valfi | Köprü, manevra ekibi ve aracı birlikte |

Bekleme yalnız hazır olana kadarki süredir. Görevden dönüp hazır hattında yer bekleyen araç bu örnekte yoktur, olsaydı ayrı satırda yazardı.

Neden zinciri iki koldan gelir. L3 onarım hattını bekler, çünkü L2 oradan çıkamaz. L2 test hattını bekler, çünkü L1 serbest bırakma yetkilisini bekler. L3 hatta girince bu kez parça yoktur: raftaki son valf L2'ye ayrılmıştır, yenisi 10:45'te rafa girer.

### Denenen düzenler

Aynı yedi koşulun hepsinde denendi. Son sütun, bir adet artırılınca en çok kazandıran kaynaktır.

| Düzen | Değişiklik | Temel koşulda aksayan | En kötü koşulda | Yedi koşulun toplamı | Darboğaz |
|---|---|---|---|---|---|
| Mevcut düzen | 0 | 1 (G3) | 2 | 9 | Fren kontrol valfi |
| Yalnız stok: P1 +1 | 1 | 1 (G3) | 2 | 9 | Test hattı, test ekibi ve serbest bırakma birlikte |
| Serbest bırakma 06:00'da başlar | 1 | 1 (G3) | 2 | 9 | Fren kontrol valfi |
| İkinci manevra ekibi ve aracı | 2 | 1 (G3) | 2 | 9 | Fren kontrol valfi |
| Önce parça, sonra hatta alma | 1 | 1 (G3) | 2 | 10 | Fren kontrol valfi |
| Ambar 05:00'te açılır | 1 | 1 (G3) | 2 | 9 | Fren kontrol valfi |
| Stok +1 ve erken serbest bırakma | 2 | **0** | 2 | 7 | Test hattı |
| Stok +1 ve ikinci manevra | 3 | 1 (G3) | 2 | 9 | Test hattı, test ekibi ve serbest bırakma birlikte |
| Stok +1, erken serbest, test hattında ayar | 3 | **0** | 2 | 6 | Test hattı |
| Stok +1, erken serbest, erken ambar | 3 | **0** | 2 | 6 | Köprü, manevra ekibi ve aracı birlikte |
| **Stok +1, erken serbest, erken ambar, test hattında ayar** | 4 | **0** | 2 | **5** | Köprü, manevra ekibi ve aracı birlikte |

- **Daha yalın seçenek.** Stok ile erken serbest bırakma temel koşulda aynı sonucu iki değişiklikle verir. L2 ilk testte kalırsa veya L2'nin onarımı 100 dakika sürerse öneriden daha çok görev aksatır.
- **İkinci manevra ekibi ve aracı hiçbir olayı değiştirmez.** Tek köprü varken ikisi de sıra bekler.
- **Öneri de her koşulda yetmez.** L2 ilk testte kalırsa, köprü 06:20–07:20 kapalıysa, ambar görevlisi 09:00'a kadar yoksa veya yavaş köprü ile geç ambar birleşirse en az bir görev aksar. L3 en az 190 dakika geç gelirse G3 aksar. 240 dakikaya kadar her dakika denendi.
- En dar pay 47 dakika.

**Bu bir karar onayı değildir.** Değişikliklerin maliyeti, yetki belgesi ve emniyeti değerlendirilmedi.

## Sayfada nasıl gezilir?

**Başlat** iki görünümü aynı saatte yürütür. Kaydırıcı ve ok tuşları ileri ve geri sarar, **İlk fark** iki düzenin ayrıldığı ana gider (05:31). Görev veya lokomotif adına basınca neden zinciri açılır, zincirdeki saate basınca sahne o ana döner. Koşul tablosundaki her hücre o koşulu ve düzeni sahneye getirir. 3B açılmazsa aynı bilgi tabloda kalır.

## Kendiniz çalıştırın

`simulation-studio-pro` klasöründe, Python 3.12 ile. Ek paket gerekmez, birkaç saniye sürer.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py saha-akis akis1
python -B -X utf8 scripts/lab.py saha-akis-dogrula akis1
```

Kendi sentetik gününüz için `examples/saha-akis.json` dosyasını kopyalayıp değiştirin ve iki komuta da `--dosya gun.json --yerel-izin` ekleyin. Türkçe soruyla da başlatılabilir: "Döner köprü, manevra, ambar ve son test aynı günde birbirini nasıl bekletiyor, öğle trenini ne yetiştirir?"

## Yöntem ve kısıtlar

- **Tek saat, ortak kaynaklar.** Manevra için köprü, manevra aracı, ekip ve boş hedef yer aynı anda gerekir. Hedef doluysa araç yerinden çıkamaz ve orayı da kapatır. Köprü, önceki hareketin bıraktığı açıdan döner.
- **Parça defteri.** Parça ayrılır, toplanır, hatta teslim edilir ve iş başlarken tüketilir. Gelen ikmal, görevli kabul edince rafa girer.
- **Son test ve serbest bırakma kaldırılamaz.** Test kalırsa yeniden iş ve yeni test gerekir, hak bitince araç bloke olur.
- **Görev başarısı ihtiyaç anında ölçülür.** Tam o dakikada hazır, uygun bir araç yeterlidir.
- **Aynı dakikada sıra bellidir.** Hazırlık süresi 0 olan görevde araç hemen kalkar, yerine sıradaki hazır araç girer ve kalan görevler ona da açılır. Görev ancak bundan sonra aksamış sayılır. [Kısa örnek](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/Kanit/Ayni-Dakika/saha-akis.html), saat 07:40.
- **Gelecek bilinmez.** Test sonucu, geliş ve ikmal gerçekleşince öğrenilir. Sonradan öğrenilen bilgi değiştirilince önceki kararlar değişirse kayıt üretilmez.
- Süreler sabittir, olasılık verilmez. Hareket birleştirme, makas, frenleme ve emniyet mesafesi yoktur. Sevk kuralı sabittir, en iyi sırayı aramaz.

Ayrıntı: [yöntem belgesi](../../simulation-studio-pro/references/saha-akis.md).

## P3'te ne kaldı?

53 anahtarın tamamı [p3.csv](../../simulation-studio-pro/references/p3.csv) dosyasında durur. P3 tamamlanmış değildir. 0.6.6'dan beri yalnız SSP-211'in durumu değişti: erken uyarı deneyiyle **Açık**'tan **Kısmi**'ye geçti. SSP-321, 322, 325, 326 ve 330 artık ortak bir sentetik günde kendi süresi, vardiyası ve tahsisiyle çalışıyor, ama saha doğrulaması olmadığı için **Kısmi** kaldı.

### Yerelde, sentetik veriyle ilerletilebilecekler

| Paket | Anahtar | Bekleyen iş |
|---|---|---|
| Y3 | SSP-318, 331 | Diğer araç hatları ve işyerleri arası transfer yalnız kesinti takviminde var. Kendi rotası, vardiyası ve süresi yok |
| Y3 | SSP-319, 320, 327, 328 | Torna, yıkama, bakım türü ve arıza geçmişi ayrı deneylerde var, ortak günde yok |
| Y3 | SSP-317, 323, 324, 329 | Bakım hattı, vardiya, yetki ve bakım süresi ortak günde var. Tek tip araçla ve sabit süreyle denendi |
| V3 | SSP-65, 67, 68, 83 | HDRI ışık, gece-gündüz, hava ve birinci/üçüncü şahıs görünümü hiç yapılmadı |
| V3 | SSP-61, 63, 66, 90 | Malzeme, yansıma ve renk temsili. Kalibre ışık ve referans kıyası yok |
| V3 | SSP-81, 82, 87, 88, 89, 263 | Yıl kesitlerinde hareketli kamera var. Drone, uyarlamalı kurgu ve otomatik senaryo yok |

### Gerçek koşul gerektirenler

| Paket | Anahtar | Beklenen |
|---|---|---|
| Y3 | **SSP-321, 322, 325, 326, 330** | Ölçülmüş köprü, manevra, toplama ve test süreleri, gerçek stok ve ikmal kaydı, yazılı serbest bırakma yetkisi, yetkili uzman incelemesi |
| R3 | SSP-211 | Önceden planlanmış saha denemesi, inceleme sonucu kaydı ve yetkilinin onayladığı hata eşiği |
| R3 | SSP-30, 31 | Tam olay ve maruziyet geçmişi, gerçek dış dönem, uzman incelemesi |
| R3 | SSP-279 | Emniyet, mevzuat ve ECM için doğrulanmış yerel kaynak ve yetki |
| Y3 | SSP-268, 335, 337 | Yetkili girdi, gerçekleşen hizmet, doğrulanmış maliyet |
| Y3 | SSP-299, 301, 303, 305, 307–313, 315, 333 | Tarih, yetki, yerel ölçüler ve bağımsız saha doğrulaması |
| V3 | SSP-91, 264 | Üst çözünürlük ve farklı donanım |
| V3 | SSP-262, 265 | Yerinde ölçüm, varlık doğrulaması ve onaylı teknik proje |

Ayrıca açık: **T10** (200 nesne ve 10.000 olayla performans kabulü), **T13b** (yetkili saha ve gerçek maliyet), **T09b** (ikinci tarayıcı motoru ve cihaz), **T11b** (beş gerçek kullanıcı), saklı bağımsız **T03** ve **T05**.

## English summary

This offline synthetic trial puts the turntable, shunting, parts store, critical spare part and final release on one event clock. In the current arrangement one of four missions (G3) is missed: its locomotive is ready at 13:41, 146 minutes after the need time. Another locomotive is also late, but a suitable spare takes that mission on time, so it does not count as missed. Adding one spare part alone is not enough, because the queue moves to the test track and the release officer. One more part and earlier release together are enough. The suggestion adds an earlier parts store and rework on the test track, and misses no mission in the base condition. It still misses one or two when a test fails, the turntable is closed for an hour, or the store opens late. A second shunting crew and vehicle change nothing with a single turntable. Times, stocks and authorities are synthetic. This is not a site, safety, staffing or investment approval.

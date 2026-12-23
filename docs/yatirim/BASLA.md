# Yatırım · Filo büyürken neyi, hangi yıl sipariş etmeli?

**Simulation Studio Pro 0.6.6, kararlı yerel paket.** Bütün veriler sentetiktir. Saha, yatırım ve emniyet onayı yoktur. Kapsam, test özeti ve açık kabuller: [SURUM.md](SURUM.md).

## Açılacak dosyalar

Tarayıcıda açmak için [canlı örnekler sayfasını](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/) kullanın. Tablodaki bağlantılar indirdiğiniz depoda çalışır, GitHub'da ise dosyanın kaynağını gösterir.

| | Örnek B, hızlı ön arama | Yetkili test C, geniş tarama |
|---|---|---|
| Yönetici özeti, 1 sayfa | [ozet.html](Ornek-B/belgeler/ozet.html) | [ozet.html](Yetkili-Test-C/belgeler/ozet.html) |
| Fizibilite raporu | [fizibilite.html](Ornek-B/belgeler/fizibilite.html) | [fizibilite.html](Yetkili-Test-C/belgeler/fizibilite.html) |
| Sunum, 13 slayt | [sunum.pptx](Ornek-B/belgeler/sunum.pptx) | [sunum.pptx](Yetkili-Test-C/belgeler/sunum.pptx) |
| Etkileşimli deney, iki 3B saha | [yatirim.html](Ornek-B/kayit/yatirim.html) | [yatirim.html](Yetkili-Test-C/kayit/yatirim.html) |
| Kaç plan denendi? | 50 planın 12 tanesi, tam arama değildir | 50 planın tamamı |
| Bağımsız teyit | Yok | Var, sonucu belirsiz |

**B** varsayılan komutun çıktısıdır. **C** yalnız sentetik örnekle ve açık seçimle koşturulan testtir. Kimsenin gerçek kararı değildir. İki kayıt birbirini değiştirmez.

Dosyalar çift tıklamayla, internetsiz açılır. HTML belgeleri Ctrl+P ile PDF olur.

## Kısa cevap

Sentetik filo beş yılda 10 lokomotiften 13 lokomotife çıkıyor.

| Ne zaman | Ne yapılır | Tutar |
|---|---|---|
| Bugün | Torna ekibinin vardiyası bir saat öne alınır, akşam bakım ekibi torna yetkisi alır | Yılda 1,8 milyon TL |
| **2. yılın başı** | **İkinci atölye yeri sipariş edilir**, 3. yılda devreye girer | 30 milyon TL |
| **4. yılın başı** | **İkinci torna ve ekibi sipariş edilir**, 5. yılda devreye girer | 48 milyon TL |

| | Hiçbir şey | Yalnız yeniden dağıtım | Seçilen takvim |
|---|---|---|---|
| Bugünkü maliyet, işletme dahil, milyon TL. 16 taban geleceğinin ortalaması | 537,9 | 518,1 | **524,5** |
| 5. yılda zamanında çıkan görev, eşik %97 | %88,2 | %94,0 | **%98,4** |
| 5. yılda ortak kesinti olursa, eşik %95,5 | %85,1 | %90,5 | **%98,2** |

Seçilen takvimin tutarı her aşamada ayrı sentetik geleceklerle yeniden ölçüldü:

| Aşama | Gelecek sayısı | Milyon TL | Ne için? |
|---|---|---|---|
| Taban, B ve C | 16 | 524,5 | Eleme ve yukarıdaki kıyas |
| Ek tekrar, B | 32 | 524,5 | B'nin seçimi |
| Ek tekrar, C | 64 | 526,3 | C'nin seçimi |
| Bağımsız teyit, C | 200 | 525,1 | Seçimin sınanması |

Bu satırların farkı kazanç veya kayıp değildir. İki plan yalnız aynı aşamanın içinde kıyaslanır.

- **Yatırım yapılmazsa** eşik 2. yıla kadar korunuyor, 5. yılda 433 görev aksıyor. Bu yol taban geleceklerinde 13,3 milyon TL daha pahalı.
- **Karar hâlâ açık.** Atölyeyi bir yıl geç, 3. yılda sipariş etmek teyitte 1,6 milyon TL ucuz çıktı. O yıl izin verilen aksama 100,14, ölçülen ortalama 101,15 (97,4–104,9). %97 eşiğini sağladığı da sağlamadığı da kesin değil.
- **Öneri.** Eşik %97 kalacaksa seçilen takvimde kalın: görülmemiş 200 gelecekte bütün koşulları sağladı. Teyidin birlikte %95 güvencesi yalnız dondurulan 3 plan içindir, öteki 47 plan bütçeyi aşıyor veya önceki aşamalarda elendi. Önce eşiğin gerçekten bu düzeyde gerekip gerekmediğini karara bağlayın.
- **Gerçek yatırım için: GİTME.** Yetkili maliyet belgesi, saha ölçümü ve emniyet değerlendirmesi yok.

Karar şu durumlarda değişir (seçilen takvim, 16 taban geleceği): torna 50.000.000 TL'yi aşarsa (bugün 48.000.000) bütçeye sığan uygun plan kalmıyor, aksayan görev bedeli 292.587 TL'yi aşarsa (bugün 140.000) atölye 1. yılda sipariş edilmeli, arıza hızı %50 artarsa veya rutinler %10 uzarsa iki sipariş de öne çekilmeli.

## Kendiniz çalıştırın

`simulation-studio-pro` klasöründe, Python 3.12 ile. Ek paket gerekmez.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py yatirim-butce
python -B -X utf8 scripts/lab.py yatirim yatirim1 --onbellek onbellek1
python -B -X utf8 scripts/lab.py yatirim-dogrula yatirim1
python -B -X utf8 scripts/lab.py yatirim-belge yatirim1 belge1
```

Bütün kümeyi taramak ayrı bir seçimdir: `yatirim KLASÖR --mod C --kapsamli-onay`. Bütçe, önbellek, istatistik yöntemi ve hata tanısı [yöntem belgesinde](../../simulation-studio-pro/references/yatirim.md).

Bilgisayar başka işlerle tamamen doluysa B 60 saniyeye sığmayabilir. O zaman kayıt "kısmi" yazar, eksiği söyler ve kesin seçim vermez, gördüğü plan yalnız ön izdir. Aynı `--onbellek` klasörüyle yeni bir kayıt klasörüne yineleyin.

## English summary

This offline synthetic experiment asks which investment to order in which year while a fleet grows from 10 to 13 locomotives in five years. The default quick mode (B) tries 12 of 50 plans within 60 seconds and never claims an optimum. The full scan (C) starts only when the user asks for it. Both select the same schedule: rearrange shifts now, order a second workshop bay in year 2 and a second wheel lathe in year 4. Its five-year present cost averages 524,5 million TL (decimal comma) over 16 screening futures and 525,1 over 200 confirmation futures, including fleet operating cost. A run that stops at its time or memory limit reports no selection, only a preview. In an independent frozen test on 200 unseen futures the schedule met every condition, but a slightly cheaper plan sits exactly on the 97% on-time limit, so the decision stays open. A management summary, a feasibility report and an editable slide deck are generated from the same record. This is not an investment, site or safety approval.

# Erken uyarı · Önümüzdeki hafta hangi araçlara inceleme ayırmayı denemeli?

**Simulation Studio Pro 0.6.8.** Bütün veriler sentetiktir. Saha, bakım ve emniyet onayı yoktur. Testler, kimlikler ve uyumluluk: [SURUM.md](../saha-akis/SURUM.md).

## Açılacak sayfalar

| Sayfa | Ne gösterir? |
|---|---|
| **[Erken uyarı sayfası](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/)** | Asıl sonuç: önerilen araç ve saat, boş bırakılacak yerler, model ile basit kuralın kıyası, haftalar ve araçlar |
| [Sinyalsiz kayıt](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/Karsi-Sinyalsiz/erken-uyari.html) | Kayıtlar arızayı haber vermiyorsa: öneri çıkmaz |
| [Seyrek arıza](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/Karsi-Seyrek/erken-uyari.html) | Arıza çok azsa: model kurulmaz |

Sayfalar tarayıcıda hemen açılır. İndirilen HTML çift tıklamayla, internetsiz de çalışır. Aynı kayıt yanlarındaki `erken-uyari.json` dosyasındadır.

![Örneğin ilk ekranı](Kanit/ornek-ilk.png)

## Kısa cevap

**Haftada 5 inceleme yeriniz varsa önümüzdeki hafta yalnız A06'ya yer ayırmayı deneyin: Salı 14:00.** Kalan 4 yeri boş bırakın. A06'nın riski %55,7, sıradaki aracınki %8,8, varsayılan eşik %12,5.

Bu öneri iki ayrı ölçüme dayanır. Önce iki sıra aynı sabit kapasitede kıyaslandı:

| Kilitli 76 hafta, 380 inceleme, görülebilir 153 arıza | Listeye giren arıza | O hafta arıza çıkmayan inceleme | Sonucu bilinmeyen inceleme |
|---|---|---|---|
| Model | **83** | 297 | 0 |
| En yüksek gözlem puanı kuralı | 60 | 320 | 0 |
| Rastgele, beklenen | 20,0 | | |

100 inceleme başına fark 6,1 arıza (2,1 ile 10,0). Sonra önerilen yolun karşılığı ölçüldü: yalnız eşiğe ulaşan araçlara yer verilseydi 260 inceleme 74 arızayı listeye alırdı. 100 incelemede 28,5 (22,6 ile 34,2), varsayılan puanın istediği 12,5.

- **Kıyas listesi öneri değildir.** Modelin ilk beşi A06, A30, A20, A02, A03, kuralınki A06, A29, A20, A02, A13. A06 dışındakilere yer yazılmadı.
- **Kapasite sonucu değiştirir.** Haftada 3 yerle kıyas kesin değil ve öneri çıkmaz. 8 yerle model önde, öneri yine yalnız A06. 12 yer vardiyaya sığmaz, en çok 9.
- **Ekip kaybı.** Akşam bakım ekibi yoksa inceleme yeri kalmaz ve A06 açıkta kalır. Sabah ekibi yoksa veya bakım hattı 14:00'e kadar kapalıysa 3 yer kalır, öneri sığar.
- **Yedek yok.** Model kullanılamazsa öneri de kalkar. Basit kural rastgele seçimi geçti, ama doldurduğu yerlerin karşılığı kesin değil.

**Bu sonuç önleme kanıtı değildir.** Araçlar bu listelere göre incelenmedi. Sinyal sentetik dünyaya bilerek kuruldu, bu yüzden modelin önde çıkması gerçek filo için bir şey söylemez.

## Kendiniz çalıştırın

`simulation-studio-pro` klasöründe, Python 3.12 ile. Ek paket gerekmez, birkaç saniye sürer.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py erken-uyari uyari1
python -B -X utf8 scripts/lab.py erken-uyari-dogrula uyari1
python -B -X utf8 scripts/lab.py erken-uyari uyari8 --kapasite 8
```

Kendi sentetik kesitiniz için iki komuta da `--dosya kesit.json --yerel-izin` ekleyin. Türkçe soruyla da başlatılabilir: "Önümüzdeki hafta hangi araçlar için inceleme kapasitesi ayırmayı denemeliyim, basit sıra kuralıyla kıyasla."

## Yöntem ve kısıtlar

- Her pazartesi yalnız daha önceki bir günde **kayda girmiş** bilgi kullanılır. Sonradan öğrenilen kayıtlar sahtesiyle değiştirilir, işaretler değişirse komut durur.
- Model, rakip kural ve eşikler dış dönemden önce dondurulur. İki yöntem aynı haftaları, araçları ve kapasiteyi kullanır.
- Aynı arıza bir kez sayılır. Filodan ayrılan aracın sonucu bilinmiyor sayılır, arızasız sayılmaz.
- **Dayanağı tutmayan sıra önerilmez.** Kıyas kesin değilse, dış dönemde arıza azsa, risk yüzdesi tutmadıysa veya yerin karşılığı belirsizse araç adı ve saat verilmez, basit kurala da yönlendirilmez. Hiç kullanılmamış 200 sinyalsiz kesitin hiçbirinde öneri çıkmadı.
- Örnek tek kesittir. Aynı sentetik dünyanın hiç kullanılmamış 60 kesitinde model 48'inde öne çıktı, 12'sinde fark kesin değildi. Öneri 43'ünde çıktı.
- Gerçek arşiv kapalıdır. Kesit salt okunur, kaynağı, sürümü ve özeti denetlenir.

Ayrıntı: [yöntem belgesi](../../simulation-studio-pro/references/erken-uyari.md).

## P3'te ne kaldı?

SSP-211 bu deneyle **Açık**'tan **Kısmi**'ye geçti: hata ve kalibrasyon sentetik dış dönemde ölçüldü, uyarının gerçek faydası ölçülmedi. Önceden planlanmış saha denemesi, inceleme sonucu kaydı ve yetkilinin onayladığı hata eşiği gerekir. 53 anahtarın kalan işleri [sürümün başlangıç belgesindedir](../saha-akis/BASLA.md#p3te-ne-kaldı).

**T13b için bugün eksik olanlar.** Veri: göreve tahsis ve gerçekleşme, aracın hazır olma aralığı, inceleme sonucu, yatırım ön süresi. Yetki: veri sahibinin izni, teknik limit, maliyet, risk eşiği, bakım uzmanı, emniyet değerlendirmesi. Bu liste sayfanın sonunda da durur. Bütün alanlar dolsa bile sentetik veri gerçek onay vermez.

## English summary

This offline synthetic trial asks which vehicles should get limited weekly inspection capacity next week, and whether an explainable risk model beats a simple ordering rule. In a locked later period of 76 weeks with 5 inspections a week, the model listed 83 of 153 observable failures, the best simple rule 60 and random choice about 20. The suggestion is decided separately: only vehicle A06 exceeds the assumed risk threshold, so one slot is suggested (Tuesday 14:00) and four stay empty. With 3 inspections the comparison is not conclusive and nothing is suggested, and 12 do not fit the shifts. When the records carry no signal, hold too few failures or the predicted risks do not match the later period, the tool names no vehicle and does not fall back to the simple rule. Nobody inspected these vehicles, so a listed failure is not a prevented failure. The signal was built into the synthetic fleet on purpose. This is not a site, safety or maintenance approval.

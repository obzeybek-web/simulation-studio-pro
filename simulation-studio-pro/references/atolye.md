# Atölye ayı

Gerçek atölye formundan (`form-6`) gelecek ayın aksama olasılığını kestirir, seçenekleri kıyaslar, geçmişi sınar ve karneyle puanlar.

## Yapay zekâya talimat

- Gerçek formun içini açma, başlığına bakma; "yerel" geçen dosyaları açma.
- Komutu `--yerel-izin` ile çalıştır; örnekte yalnız `--ornek` kullan.
- Onay penceresini kullanıcı yanıtlar; tıklama, açıldığını bildirip bekle.
- Sonucu yorumla; aynı soruyu yanıtlarken sonuçtaki sayıları değiştirme.
- `Tür 01`, `Yer 01`, `Gün 12`, `Seçenek 2` takma adlardır; gerçeğini sorma.

## Form nasıl doldurulur

Boş şablon `atolye-form --cikti FORM.xlsx` ile üretilir (6 sayfa + `Açıklama`). Sayfa ilk dolu satırdaki başlıkla tanınır; başlığı değiştirmeyin, sütun sırası serbest, boş satır atlanır. Sınır: 8 MiB, 50.000 satır/sayfa, 500 araç, 20 tür, 10 yer, 4 seçenek; formül ve makro yok. Kişi adı, telefon, TCKN, IBAN yazmayın; kodlar en çok 48 karakter, harfi harfinedir, adlar metindir (`0012` sıfırını korur). Tarih `GG.AA.YYYY` veya `YYYY-AA-GG` (2000–2099), anlarda `SS:DD` (yoksa `00:00`), saat `SS:DD`; saniye dakikaya yuvarlanır (30 yukarı).

| Sayfa | Başlıklar | Kurallar |
|---|---|---|
| Görev planı | Tarih, Saat, Süre (dk), Araç türü, Adet | Kestirilecek ve geçmiş aylar. Süre 1–1440 dk, adet 1–99. |
| Filo durumu | Araç, Tür, Başlangıç, Bitiş | Filodaki aralık; bitiş boşsa sürüyor, doluysa başlangıçtan sonra. Tür değişmez, örtüşmez. |
| Bakım takvimi | Araç, Giriş, Süre (saat), Yer | Geçmiş ve gelecek planlı bakım (boş kalabilir). 0,5–2000 saat. Ay başında planlandığı hâliyle yazılır; sonradan çıkan Arıza'ya girer. Örtüşmez. |
| Arıza | Araç, Arıza anı, Giriş, Dönüş, Yer | Giriş başlangıç (boşsa bekliyor), dönüş boşsa açık. `arıza <= giriş < dönüş`, dönüşte giriş doludur. Örtüşmez, açık arıza sondur (bakımla örtüşebilir). |
| Atölye yeri | Seçenek, Yer, Adet, Açılış, Kapanış, Günler | Seçenek boş/1 bugünkü düzen; 2–4 kesintisiz, yalnız 1'deki değişen yerler. Adet 1–99. Kapanış <= açılış ertesi gün (00:00–00:00 = 24 sa). Günler: `her gün`, `Pzt-Cum`, `Cmt-Pzt` veya `Pzt, Çar, Cmt` (`Pzt Sal Çar Per Cum Cmt Paz`). |
| Gerçekleşen görev | Tarih, Araç türü, İstenen, Karşılanan | Gün ve tür başına tek satır; 0–999 tam sayı, `karşılanan <= istenen`. |

Araç ve tür Filo durumu'nda, yer Atölye yeri'nde geçmelidir. `atolye` ilk 5 sayfayı, `atolye-sina` 6'sını, `karne` yalnız Gerçekleşen görev'i okur. `atolye` için en az 90 günlük arıza geçmişi, 10 biten onarım ve en az 5 araçlı türde o ay görev başlangıcı gerekir.

## Dört komut

Skill kökünde `python -B -X utf8 scripts/lab.py` ile çalışır; seçenekler tam adıyla yazılır.

- `atolye-form --cikti FORM.xlsx`: Boş form yazar; veri okumaz, onay istemez, var olanın üzerine yazmaz.
- `atolye --dosya FORM.xlsx --yerel-izin --ay YYYY-AA --kesim YYYY-AA-GG [--karne KLASÖR] [--cikti KLASÖR] [--yalniz-yerel]`: Hedef ayın aksama olasılığını ve seçenekleri hesaplar (kesim ay başından 0–31 gün önce). `--karne` kayıt ekler, `--cikti` `atolye.json` ve yerel rapor yazar, `--yalniz-yerel` kısa durum verir. Örnek: `atolye --ornek` (`--dosya`, `--yerel-izin`, `--ay`, `--kesim` yok).
- `atolye-sina --dosya FORM.xlsx --yerel-izin [--cikti KLASÖR] [--yalniz-yerel]`: Geçmiş aylarda geri sınama yapar. Örnek: `atolye-sina --ornek` (`--dosya`, `--yerel-izin` yok).
- `karne --kayit KLASÖR --dosya FORM.xlsx --yerel-izin [--uygulanan AY=N,...] [--yalniz-yerel]`: Kayıtları puanlar. Varsayılan seçenek 1; değişen aylar `--uygulanan 2026-11=2,2026-12=1`.

## "Gelecek ay hangi gün aksar?" akışı

1. Form yoksa `atolye-form --cikti FORM.xlsx` ile şablon üret, kuralları özetle.
2. Form hazırsa `--ay` ve `--kesim` al; dosyayı açma.
3. `atolye --dosya FORM.xlsx --yerel-izin --ay YYYY-AA --kesim YYYY-AA-GG` çalıştır (gerekirse `--karne KLASÖR`); onay penceresini bildirip bekle.
4. Sayıları değiştirmeden aktar: `riskli` (`p >= 0,5`, en çok 40, `riskli_kalan`), `olasilik`, çoklu seçenekte `secenekler` (beklenen aksama, `doluluk`) ve `oneri` (`no`, `rakip`, `fark`, `aralik`, `kesin`; `kesin` yanlışsa kesin fark yok de), `uyarilar`, `varsayimlar`, `sinir`. 5'ten az araçlı türlerin olasılığı yalnız yerel rapordadır. `--karne` varsa `karne.no` ve 12 haneli `karne.karma` değerini ayrı saklat.
5. Gerçekleşen geçmiş varsa kıyas için `atolye-sina` öner.

## Geri sınama hükmü

`atolye-sina`, uygun en yeni 12 aya kadar (90 günlük geçmiş, 10 hücre, ay başında 30 gerçekleşen satır) bugünkü düzenle Brier puanını `tur_payi`, `tur_hafta_gunu`, `gecmis_serviste` ile kıyaslar.

- `daha-iyi`: Üçüne karşı blok farklarının %95 aralığı > 0 ve ayların en az %80'inde (3–4 ayda hepsinde) aylık fark üçüne karşı > 0.
- `daha-kotu`: En az birine karşı aralık bütünüyle < 0; model o kuraldan geridedir.
- `ayirt-edilemedi`: Üstünlük veya geride kalma kesinleşmemiştir.
- `yetersiz-veri`: Uygun ay 3'ten veya dolu blok 6'dan az; puan yok.

Geri sınama, görev planının ve bakım takviminin ay başında bilindiği hâliyle yazıldığını ve atölye düzeninin değişmediğini varsayar. Bunlar sonradan değiştirildiyse sonuç olduğundan iyi görünebilir.

## Karnenin yakalayamadıkları

`--karne`, `kestirim-NNNN.json` ve paylaşılmayan `kestirim-NNNN.yerel.json` ile zincir kurar; `karne` zamanında, yinelenmemiş, ayı bitmiş kayıtları puanlar (`hakli`, `brier`, beş dilim). Zincir dosya değişimini ve kopuk sırayı yakalar ama üç şeyi tek başına yakalayamaz: sondan silinen kayıt, bütünüyle yeniden kurulmuş zincir ve geri alınmış bilgisayar saati. Ekrandaki 12 haneli karma ayrı saklanırsa ilk ikisi görülür.

## Paylaşılan çıkıştan ne çıkarılabilir

Araç adı, gerçek adlar, tür ve yer kırılımlı arıza sayısı, onarım süresi, arıza hızı, maruziyet ve 5'ten az araçlı türlerin sonuçları paylaşılmaz; sayımlar yuvarlanır, 20'den az hücre gizlenir. Gün gün olasılık yüzünden üç sınır kalır:

- Yedeği az türde olasılığın yükseldiği gün bakım gününe denk gelebilir; atölyedeki aracın tahmini dönüşü de sezilebilir (araç adı yazılmaz).
- Karne puanı saklanan tahminle okununca bazı günlerin aksayıp aksamadığı çıkarılabilir. Yuvarlama ve ay sonu koşulu zorlaştırır, önlemez.
- Aynı form başka kesim günüyle veya tek satır değiştirilerek ardı ardına koşulup farka bakılabilir. Engellenmez; her koşu ayrı onay ister.

## Varsayımlar

- Arıza hızı ay boyunca sabittir (tür başına tek hız; yaş, mevsim, araç farkı yok).
- Yerler, arıza ve bakım arasında geliş sırasıyla dolar (yer adedi eşzamanlı iş sayısıdır; ekip, parça, hat ayrımı yok).
- Planlı bakım takvimdeki saatte gelir; tür içindeki araçlar birbirinin yerine geçer; kesimden sonraki filo değişimi sayılmaz.
- Arıza yalnız serviste geçen takvim süresinde birikir (kilometre değil); onarım süresi girişten dönüşe takvim süresidir.

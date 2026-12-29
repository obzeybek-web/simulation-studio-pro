# Şablondan taslak oluştur ve sakla

Kütüphane, hazır soruları kendi sayılarınla doldurur. Örneklerdeki sayılar uydurmadır.
Kütüphane komutları benzetim çalıştırmaz ve onay penceresi açmaz.
Komutları `scripts` klasöründen çalıştır.

## Şablon seç

`python lab.py kutuphane`

`alanlar` içinde alanın `ad` değerini, ardından `sablonlar` listesini bul.
Her şablonun `parametreler` listesinde ad, açıklama, tür, alt ve üst sınır ile varsayılan değer bulunur.

| Şablon | Sorduğu soru |
|---|---|
| `bakim/usta-sayisi` | Bir usta daha almak gerekir mi? |
| `bakim/onarim-kontrol` | Onarım ve son kontrol için en ucuz ekip hangisi? |
| `bakim/bekleme-alani` | Araçların ne kadarı yer bulamaz? |
| `cagri/temsilci-sayisi` | Bir temsilci daha alınırsa vazgeçenlerin payı hedefi tutar mı? |
| `cagri/vardiya` | Bekleme hedefini en düşük maliyetle kaç temsilci tutturur? |
| `cagri/uzman-destegi` | Kayıt ve destek kuyruklarında toplam ne kadar beklenir? |
| `saglik/hekim-sayisi` | Bekleme hedefi için bir hekim daha gerekir mi? |
| `saglik/en-ucuz-kadro` | Kayıt ve muayene için en ucuz kadro hangisi? |
| `saglik/beklemekten-vazgecenler` | Hastaların ne kadarı beklemekten vazgeçiyor? |

`kilitsiz`, güvenilirliği doğrulanamayan paket sayısıdır. Bu paketler listelenmez ve kurulmaz.
`alan` komutu 20 sabit örneği gösterir.

## Sayıları değiştir

`python lab.py kutuphane-kur --sablon bakim/usta-sayisi --deger usta=3 --deger aralik=9,5 --cikti atolyem`

Bu örnekte 3 ve 4 usta karşılaştırılır. Ortalama geliş aralığı 9,5 dakikadır.
Verilmeyen parametreler varsayılan değerini korur.

`python lab.py kutuphane-kur --sablon cagri/vardiya --deger hedef=1.5 --deger maliyet=500 --cikti vardiyam`

- Her parametre için ayrı `--deger ad=sayı` yaz. Aynı adı yineleme.
- `tam` için tam sayı, `ondalik` için en çok üç ondalık hane kullan. Virgül ve nokta geçerlidir.
- Alt ve üst sınırlar dahildir. Birimi `soz` alanından kontrol et.
- `--cikti` için henüz bulunmayan bir klasör seç.
- `tur` hangi komutla hesap yapılacağını, `okuma` takma adlarla modelin anlamını gösterir.
- Taslak denetimden geçmezse dosya yazılmaz.

## Hesapla

`python lab.py model --dosya atolyem/taslak.json --yerel-izin`

`python lab.py eniyi --dosya vardiyam/taslak.json --yerel-izin`

Önce soruyu ve model okumasını karşılaştır. Özellikle süreleri, hedef yönünü ve maliyet dönemini denetle.
Ayrıntılar [model](model.md) ve [eniyi](eniyi.md) kılavuzlarındadır.
Birden fazla taslağı birlikte incelemek için [panoyu](pano.md) kullan.

## Kendi alan dosyanı denetle

`python lab.py kutuphane --alan benim.json --yerel-izin`

`alan_dosyasi.durum` değerine bak. `gecerli` ise `sablon` şablon sayısını verir.
`bozuk` ise `yer` ilk hatanın yoludur. Okunabilen JSON için çıkış kodu 0 olabilir.

`python lab.py kutuphane-kur --alan benim.json --yerel-izin --sablon usta-sayisi --cikti benimtaslagim`

Kendi paketinde yalnız şablon adını yaz. Çıktı `taslak.yerel.json` olur.

- `alan-1` örneği için `examples/alanlar/bakim.json` dosyasını incele.
- Dosya en çok 1 MB, alan başına 1–20 şablon, şablon başına 1–12 parametre kabul edilir.
- `{usta}` gibi yer tutucuları yalnız soruda ve dayanakların `soz`, `hesap` alanlarında kullan.
- Her parametre soruda ve en az bir hesapta geçmelidir.
- Dayanak sözü harfle başlamalı, yer tutucular `{}` olduğunda soruda yalnız bir kez bulunmalıdır.
- Varsayılan, alt ve üst değerlerle doldurulan taslakların üçü de koşmaya hazır olmalıdır.

## Taslağı sakla ve yeniden kullan

`python lab.py kutuphane-sakla --dosya atolyem/taslak.json --yerel-izin --klasor arsiv`

`python lab.py kutuphane --klasor arsiv --yerel-izin`

`no` kayıt numarasıdır. `yeni` yanlışsa aynı içeriğin sağlam kaydı zaten vardır.
İlk kayıt `arsiv/kayit-0001.json` olur. Değiştirilmiş taslağı saklarken önceki kayda bağlamak için `--onceki 1` ekle.
Eski kayıt korunur. En çok 999 kayıt tutulur.

| Durum | Anlamı |
|---|---|
| `saglam` | Dosya kayıt anındaki haliyle duruyor. |
| `degismis` | Dosyanın içeriği değişmiş. |
| `yok` | Kayıtlı dosya bulunamadı. |
| `dizinsiz` | Dosya var, dizinde kaydı yok. |

`python lab.py model --dosya arsiv/kayit-0001.json --yerel-izin`

Bir `dizin.jsonl` satırı bozuksa kayıt işlemi durur, dizini elle onarma.
Mevcut klasörü sakla ve yeni bir klasörle devam et.

Değişmiş bir dosyayı kullanmadan önce içeriğini denetle.

## Gizlilik

Kayıtlar yereldir ve taslağın gerçek adlarını, sorusunu ve sayılarını aynen taşır.
Kişisel numara yazma. Kayıt klasörünü paylaşma. `--yalniz-yerel` ekranda yalnız `bitti` gösterir.
PDF gerekiyorsa [pano](pano.md) ile rapor oluştur ve tarayıcıdan yazdır.

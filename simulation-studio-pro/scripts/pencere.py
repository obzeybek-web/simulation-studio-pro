"""Tek onay ekranı: sütun rolleri, belirsiz yazımlar, şüpheli hücre kararları, "göster" ve "yalnız yerel" birlikte.

Onay yalnız Onayla düğmesine basılınca döner. Enter, süre dolması, kapatma veya hata onay üretmez.
Ekrana yazılmaz, stdin okunmaz. Dosyadan gelen metin yalnız etikettir.
"""
import gc
import time
import unicodedata

import onay

METIN = 80  # Dosyadan gelen metnin pencerede görünen en uzun hâli.
ROL = dict(zip(onay.ROLLER, ("geliş", "başlama", "bitiş", "sipariş tarihi", "teslim tarihi", "söz verilen tarih", "arıza", "göreve dönüş",
                             "süre", "miktar", "stok", "giren", "çıkan", "kaynak", "düzey")))
TUR = dict(zaman="tarih", gun="gün", saat="saat", sure="süre", sayi="sayı", kimlik="kimlik", kategori="kategori", mantik="evet veya hayır", metin="metin", bos="boş", karisik="karışık", onay="karar bekliyor")
KARAR = dict(haric="Bu hücreleri hariç tut", gercek="Gerçek miktar, kullan", kullanma="Sütunu kullanma")
YAZIM = {"gun-ay": "Önce gün: 31.12.2026", "ay-gun": "Önce ay: 12.31.2026", "virgul": "Ondalık virgül: 1.234,5", "nokta": "Ondalık nokta: 1,234.5",
         "sn": "Saniye", "dk": "Dakika", "sa": "Saat", "gun": "Gün"}
SORU = dict(tarih="Tarih yazımını seçin", ondalik="Ondalık işaretini seçin", sure="Süre birimini seçin")
EK = dict(kaynak="Kaynak kimliklerini göster", gorev="Görev kimliklerini göster")


def temiz(metin):
    """Satır sonu, denetim ve yön işaretlerini atar."""
    return " ".join("".join(" " if unicodedata.category(c)[0] == "C" else c for c in str(metin)).split())


def etiket(metin):
    m = temiz(metin)
    return m if len(m) <= METIN else m[:METIN - 1] + "…"


def bekleyen(taslak, durum):
    """Kullanıcının henüz karar vermediği şüpheli sütunlar."""
    return [s for yer, s in onay.sutunlar(taslak).items()
            if s["supheli"] and not s["kisisel"] and durum["roller"][yer] != "kullanma" and not durum["supheli"].get(yer)]


def yanit_kur(durum):
    """Penceredeki durumdan yanıtı kurar. Durum onay.ilk_durum biçimindedir, seçilmemiş alan None olabilir."""
    y = {alan: {yer: v for yer, v in durum[alan].items() if v} for alan in ("roller", "supheli", *onay.BELIRSIZ)}
    y["supheli"] = {yer: v for yer, v in y["supheli"].items() if y["roller"][yer] != "kullanma"}  # Kapatılan sütunun kararı kalmaz.
    return dict(y, kip=durum["kip"], goster=sorted(set(durum["goster"])))


def tablo_adi(t):
    return " · ".join(filter(None, (t["ad"], etiket(t["dosya_adi"]), etiket(t["sayfa_adi"] or ""), f"{t['satir']} satır")))


def ekran(tk, ttk, taslak, sure):
    """Pencereyi açar. Yanıtı, vazgeçmede None, süre dolunca hata kodunu döner."""
    durum, tablolar, sonuc, son = onay.ilk_durum(taslak), taslak["tablolar"], [], time.monotonic() + sure
    pen = tk.Tk()
    try:
        def bitir(deger):
            sonuc.append(deger)
            pen.quit()

        def tik():  # Kısa aralık Ctrl+C'nin de işlenmesini sağlar.
            if time.monotonic() >= son:
                bitir("SSP-ONAY-SURE")
            else:
                pen.after(200, tik)

        pen.report_callback_exception = lambda tur, hata, iz: bitir(hata)  # Tk'nin kendisi hatayı stderr'e yazar.
        pen.protocol("WM_DELETE_WINDOW", lambda: bitir(None))
        pen.title("Simulation Studio Pro · Onay")
        pen.unbind_class("TCombobox", "<MouseWheel>")  # Liste kaydırılırken üstünden geçilen seçim değişmesin.
        yazi = tk.font.nametofont("TkDefaultFont", root=pen)
        yazi.configure(size=10)
        kalin = yazi.copy()
        kalin.configure(weight="bold")
        en, zemin = yazi.measure("0"), ttk.Style(pen).lookup("TFrame", "background")  # Ölçüler yazıdan gelir, ekran ölçeğiyle büyür.
        genis, yuksek = min(142 * en, int(.95 * pen.winfo_screenwidth())), min(100 * en, int(.85 * pen.winfo_screenheight()))
        pen.geometry(f"{genis}x{yuksek}+{(pen.winfo_screenwidth() - genis) // 2}+{(pen.winfo_screenheight() - yuksek) // 3}")

        def yaz(ust, metin, **ek):
            return ttk.Label(ust, text=metin, justify="left", **dict(dict(wraplength=genis - 4 * en), **ek))

        def kutu(ust, secenekler, deger, sec, genislik):
            """(değer, görünen ad) listesinden seçim kutusu."""
            k = ttk.Combobox(ust, values=[ad for _, ad in secenekler], state="readonly", width=genislik, font=yazi)
            k.current([d for d, _ in secenekler].index(deger))

            def secildi(_):
                k.selection_clear()
                sec(secenekler[k.current()][0])
            k.bind("<<ComboboxSelected>>", secildi)
            return k

        def isaret(ust, metin, acik, sec):
            v = tk.BooleanVar(pen, acik)
            return ttk.Checkbutton(ust, text=metin, variable=v, command=lambda: sec(v.get()))

        def ata(alan, yer):
            def sec(deger):
                durum[alan][yer] = deger
                yenile()
            return sec

        def goster(ad):
            return lambda acik: durum["goster"].append(ad) if acik else durum["goster"].remove(ad)

        ust = ttk.Frame(pen, padding=(2 * en, en))
        ust.pack(side="top", fill="x")
        okuma = OKUMA_KOMUT.get(taslak.get("komut"), OKUMA)
        yaz(ust, okuma[0] if "okuma" in taslak else "Sütunların nasıl okunacağını denetleyip onaylayın. Onay vermeden hesap başlamaz. Yazımı seçilmeyen sütun hesaba girmez.", font=kalin).pack(anchor="w")
        yaz(ust, okuma[1] if "okuma" in taslak else "Sohbete yalnız özet çıkar. Başlık ve kimlikler, göster demedikçe takma adla yazılır.").pack(anchor="w")
        yaz(ust, f"Yerel klasör: {temiz(taslak['yerel_klasor'])}").pack(anchor="w", pady=(en // 2, 0))
        if len(tablolar) > 1:
            secici = ttk.Frame(ust)
            secici.pack(fill="x", pady=(en, 0))
            ttk.Label(secici, text=f"Tablo ({len(tablolar)} adet):", font=kalin).pack(side="left", padx=(0, en))
            liste = ttk.Combobox(secici, state="readonly", font=yazi)
            liste.pack(side="left", fill="x", expand=True)
            liste.bind("<<ComboboxSelected>>", lambda _: (liste.selection_clear(), tablo_ac(liste.current())))
        else:
            liste = None
            yaz(ust, tablo_adi(tablolar[0]) if tablolar else okuma[2], font=kalin).pack(anchor="w", pady=(en, 0))

        alt = ttk.Frame(pen, padding=(2 * en, en))
        alt.pack(side="bottom", fill="x")  # Listeden önce yerleşir, küçük ekranda düğmeler dışarıda kalmaz.
        for ad in taslak["goster_ek"]:
            isaret(alt, EK[ad], False, goster(ad)).pack(anchor="w")
        yerel = isaret(alt, "Yalnız yerel: sohbete hiçbir sonuç yazılmaz, rapor yalnız yerel klasöre kaydedilir.", durum["kip"] == "yerel",
                       lambda acik: durum.update(kip="yerel" if acik else "paylas"))
        yerel.pack(anchor="w")
        if taslak["yerel_sabit"]:
            yerel.state(["disabled"])
        neden = yaz(alt, "", foreground="#8a3200")
        neden.pack(anchor="w", pady=(en // 2, 0))
        dugmeler = ttk.Frame(alt)
        dugmeler.pack(fill="x", pady=(en // 2, 0))
        ttk.Label(dugmeler, text=f"Yanıt verilmezse pencere {max(1, round(sure / 60))} dakikada onaysız kapanır.").pack(side="left")
        vazgec = ttk.Button(dugmeler, text="Vazgeç", command=lambda: bitir(None))
        onayla = ttk.Button(dugmeler, text="Onayla", command=lambda: bitir(yanit_kur(durum)))
        onayla.pack(side="right")
        vazgec.pack(side="right", padx=en)

        orta = ttk.Frame(pen)
        orta.pack(fill="both", expand=True)
        tuval = tk.Canvas(orta, highlightthickness=0, background=zemin)
        dikey, yatay = ttk.Scrollbar(orta, command=tuval.yview), ttk.Scrollbar(orta, orient="horizontal", command=tuval.xview)
        tuval.configure(yscrollcommand=dikey.set, xscrollcommand=yatay.set)
        yatay.pack(side="bottom", fill="x")
        dikey.pack(side="right", fill="y")
        tuval.pack(fill="both", expand=True)
        ic = ttk.Frame(tuval, padding=(2 * en, en))
        ic.columnconfigure(0, weight=1)
        cerceve = tuval.create_window(0, 0, anchor="nw", window=ic)

        def sigdir(_=None):
            tuval.itemconfigure(cerceve, width=max(tuval.winfo_width(), ic.winfo_reqwidth()))
            tuval.configure(scrollregion=(0, 0, ic.winfo_reqwidth(), ic.winfo_reqheight()))

        def teker(e):
            if not isinstance(e.widget, str) and ic.winfo_reqheight() > tuval.winfo_height():  # Açık seçim listesi kendi kayar, adı metin gelir.
                tuval.yview_scroll(-3 if e.delta > 0 else 3, "units")
        ic.bind("<Configure>", sigdir)
        tuval.bind("<Configure>", sigdir)
        tuval.configure(yscrollincrement=4 * en)
        pen.bind_all("<MouseWheel>", teker)

        def satir(i, s):
            yer, hucre, bosluk = s["yer"], dict(row=i, sticky="w", pady=en // 2), (0, 2 * en)
            bas = ttk.Frame(ic)
            bas.grid(column=0, padx=bosluk, **hucre)
            yaz(bas, etiket(s["baslik"]) or "Başlık boş", font=kalin, wraplength=30 * en).pack(anchor="w")
            yaz(bas, f"Sütun {yer.split(':')[1]} · {TUR.get(s['tur'], 'belirsiz')} · {s['dolu']} dolu", wraplength=30 * en).pack(anchor="w")
            if s["kisisel"]:
                yaz(ic, "Kapalı. Kişisel bilgi olabilir, hesaba girmez.", wraplength=70 * en).grid(column=1, columnspan=4, **hucre)
                return
            oneri = f"Öneri: {ROL.get(s['rol'], 'rol yok')}"
            if taslak["komut"] == "firsat":
                kutu(ic, [("oneri", oneri), *ROL.items(), ("kullanma", "Kullanma")], durum["roller"][yer], ata("roller", yer), 22).grid(column=1, padx=bosluk, **hucre)
            else:  # Görev ve kuyruk dosyasında bütün alanlar gereklidir, rol değişmez.
                yaz(ic, "Gerekli alan").grid(column=1, padx=bosluk, **hucre)
            if alan := s["belirsiz"]:
                kutu(ic, [(None, SORU[alan]), *((d, YAZIM[d]) for d in s["belirsiz_secenekler"])], durum[alan].get(yer), ata(alan, yer), 24).grid(column=2, padx=bosluk, **hucre)
            elif s["birim"]:
                yaz(ic, f"Birim: {etiket(s['birim'])}", wraplength=24 * en).grid(column=2, padx=bosluk, **hucre)
            if s["supheli"]:
                karar = ttk.Frame(ic)
                karar.grid(column=3, padx=bosluk, **hucre)
                soru = f"{s['supheli']} hücre: gerçek miktar mı, virgülü kaymış numara mı?" + ("" if "gercek" in s["secenekler"] else " Sütunda açık numara da var.")
                yaz(karar, soru, wraplength=26 * en, foreground="#8a3200").pack(anchor="w")
                kutu(karar, [(None, "Karar verin"), *((d, KARAR[d]) for d in s["secenekler"])], durum["supheli"].get(yer), ata("supheli", yer), 24).pack(anchor="w")
            if s["goster"]:
                isaret(ic, "Başlığı göster", yer in durum["goster"], goster(yer)).grid(column=4, **hucre)

        def tablo_ac(i):
            for w in ic.winfo_children():
                w.destroy()
            for j, ad in enumerate(("Sütun", "Rol", "Birim veya yazım", "Şüpheli hücreler", "Sohbette")):
                ttk.Label(ic, text=ad).grid(row=0, column=j, sticky="w")
            for j, s in enumerate(tablolar[i]["sutunlar"]):
                ttk.Separator(ic).grid(row=2 * j + 1, column=0, columnspan=5, sticky="ew")
                satir(2 * j + 2, s)
            tuval.yview_moveto(0)
            tuval.xview_moveto(0)

        def yenile():
            kalan = bekleyen(taslak, durum)
            onayla.state(["disabled" if kalan else "!disabled"])
            adlar = ", ".join(f"{s['yer'].split(':')[0]} “{etiket(s['baslik'])}”" for s in kalan[:3]) + (" ve öbürleri" if len(kalan) > 3 else "")
            neden.configure(text=f"Onayla kapalı. Karar bekleyen {len(kalan)} sütun var: {adlar}" if kalan else "")
            if liste:
                secili = liste.current()
                bekler = [s["yer"].split(":")[0] for s in kalan]
                liste["values"] = [tablo_adi(t) + (f" · {bekler.count(t['ad'])} karar bekliyor" if t["ad"] in bekler else "") for t in tablolar]
                if secili >= 0:
                    liste.current(secili)

        yenile()
        bekler = {s["yer"].split(":")[0] for s in bekleyen(taslak, durum)}
        ilk = next((i for i, t in enumerate(tablolar) if t["ad"] in bekler), 0)
        if liste:
            liste.current(ilk)
        tablo_ac(ilk) if tablolar else okuma_ac(tk, ttk, orta, taslak["okuma"], yazi, en)
        pen.lift()
        pen.attributes("-topmost", True)
        pen.after(1500, lambda: pen.attributes("-topmost", False))
        vazgec.focus_force()
        pen.after(0, tik)  # Döngü başlamadan verilen quit yok sayılır, pencere hiç kapanmazdı.
        pen.mainloop()
    finally:
        for no in pen.tk.splitlist(pen.tk.call("after", "info")):  # Bekleyen zamanlayıcı pencere kapandıktan sonra stderr'e yazar.
            pen.after_cancel(no)
        pen.destroy()
    if sonuc and isinstance(sonuc[0], BaseException):
        raise sonuc[0]
    return sonuc[0] if sonuc else None


def sor(taslak, sure=900):
    """Yanıtı döner. Vazgeçme ve kapatma None'dır. Süre dolması ve açılamayan pencere OnayHatasi olur."""
    sonuc = "SSP-ONAY-PENCERE"
    try:
        import tkinter as tk
        from tkinter import font, ttk  # font, tk.font olarak kullanılır.
    except ImportError:
        tk = None
    if tk:
        try:
            sonuc = ekran(tk, ttk, taslak, sure)
        except tk.TclError:
            pass
    gc.collect()  # Tk nesneleri sonradan başka bir iş parçacığında toplanırsa süreç çöker.
    if isinstance(sonuc, str):
        raise onay.OnayHatasi(sonuc)  # except dışında: Tk'nin iletisi hata zincirine girmez.
    return sonuc


OKUMA = ("Sorunuzdan kurulan modeli okuyup onaylayın. Onay vermeden hesap başlamaz. Yanlış bir sayı veya kural görürseniz Vazgeç'e basın.",
         "Sohbete yalnız takma adlı sonuç çıkar. Buradaki adlar ve sözler yazılmaz.",
         "Modelin geri okuması (varsayımlar ve kullanılmayan sayılar sondadır):")
OKUMA_KOMUT = {
    "pano": ("Tüm kararları sırayla denetleyin. Tek onayla hepsi birlikte hesaplanır.",
             OKUMA[1] + "\nPaylaşılan pano ve rapor süreleri, adetleri ve maliyetleri içerir.",
             "Kararların geri okuması"),
    "eniyi": ("Modeli, kararları ve hedefleri okuyup onaylayın. Onay vermeden arama başlamaz.",
              OKUMA[1] + "\nPaylaşılabilir sayfa bütün planların sayılarını ve maliyetlerini taşır.",
              "Modelin ve aramanın geri okuması (varsayımlar ve kullanılmayan sayılar sondadır):"),
    "canli": (OKUMA[0],
              OKUMA[1] + "\nPaylaşılabilir canlı sayfa yazılacak. Sayfa modelin sayılarını taşır, adları taşımaz.",
              OKUMA[2]),
    "atolye": ("Formdan okunan ay bilgisini denetleyip onaylayın. Onay vermeden hesap başlamaz. Yanlış bir sayı veya ad görürseniz Vazgeç'e basın.",
               "Sohbete yalnız takma adlı özet çıkar. Buradaki adlar, araçlar ve dosya yolları yazılmaz.",
               "Atölye ayının geri okuması (uyarılar ve varsayımlar sondadır):"),
    "atolye-sina": ("Geri sınama için formdan okunan özeti denetleyip onaylayın. Onay vermeden hesap başlamaz. Yanlış bir sayı veya ad görürseniz Vazgeç'e basın.",
                    "Sohbete yalnız özet çıkar. Buradaki adlar, araçlar ve dosya yolları yazılmaz.",
                    "Geri sınamanın geri okuması (uyarılar ve sınır sondadır):"),
    "karne": ("Karne puanlaması için okunan kayıt ve form özetini onaylayın. Onay vermeden hesap başlamaz. Yanlış bir bilgi görürseniz Vazgeç'e basın.",
              "Sohbete yalnız özet çıkar. Buradaki tür adları ve dosya yolları yazılmaz.",
              "Karne girdisinin geri okuması (sınır sondadır):"),
}


def okuma_ac(tk, ttk, orta, cumleler, yazi, en):
    """Sütun ızgarasının yerine kaydırmalı, salt okunur metin. Yüzlerce satırda da açılır."""
    for w in orta.winfo_children():
        w.pack_forget()
    kutu = tk.Text(orta, wrap="word", font=yazi, relief="flat", highlightthickness=0, padx=2 * en, pady=en, spacing3=en // 2)
    cubuk = ttk.Scrollbar(orta, command=kutu.yview)
    kutu.configure(yscrollcommand=cubuk.set)
    cubuk.pack(side="right", fill="y")
    kutu.pack(fill="both", expand=True)
    kutu.insert("1.0", "\n".join(map(temiz, cumleler)))
    kutu.configure(state="disabled")

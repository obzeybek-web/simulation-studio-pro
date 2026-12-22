'''Sınırlı Türkçe istekler. Yalnız yorum üretir, yetki vermez.'''
import re
import unicodedata

from reader import check, folded, minutes


# Ondalık ayırıcılar cümlecik sonu değildir.
SPLIT = re.compile(r"(?:[.,](?!\d)|[;!]|\b(?:ve|ama|fakat|ancak)\b)")
TIME = r"[0-9]+(?:[.,][0-9]+)? *(?:dakika|dk|saat|sa)"
DURATION = re.compile(rf"(?<![\w.,:+−-]){TIME}\b")
SHIFT = re.compile(
    rf"(?P<id>[^\W\d_][\w-]{{0,47}})'y?[ıiuü] ({TIME}) (?:daha )?"
    r"(?:erkene (?:al|çek)|öne (?:al|çek)|erken getir)"
)
RESOURCE = r"(?:(?:bir|yeni|ek|1) ){0,2}(?:ekip|kaynak|personel)"
ADD = re.compile(rf"{RESOURCE} ekle(?:yin|yiniz)?")
BAN = re.compile(
    rf"{RESOURCE} (?:ekleme(?:yin|yiniz|den)?|olmadan)"
    r"|(?:ekip|kaynak|personel) sayısını artt?ırma(?:yın|yınız)?"
)
BLOCK = re.compile(
    r"(?:c(?:'yi)?|kapsamlı (?:deney|deneyi|analizi|çalışmayı)) "
    r"(?:başlatma|çalıştırma|yapma)(?:yın|yınız)?"
)
WAIT = re.compile(
    rf"(?:(?:bekleme süresini|beklemeyi) (?:(?:{TIME} )?(?:azalt|kısalt)|yarıya indir)|{TIME} bekleme)"
)
WITHOUT = re.compile(rf"{RESOURCE} (?:eklemeden|olmadan) ")


# An exact group of three can be a thousands separator or a fraction.
AMBIGUOUS_GROUP = re.compile(r"\d[.,]\d{3}(?!\d)")


def _duration(key):
    if AMBIGUOUS_GROUP.search(key):
        return None, True
    matches = DURATION.findall(key)
    if not matches:
        return None, False
    if len(matches) == 1:
        try:
            value = minutes(matches[0])
            if value > 0:
                return value, False
        except ValueError:
            pass
    return None, True


def intent(text):
    '''Tüm cümlecikler tanınmadan hedef ve zaman değişikliği önerme.'''
    check(isinstance(text, str) and 0 < len(text.strip()) <= 500, "Amaç eksik veya çok uzun.")
    clean = unicodedata.normalize("NFC", " ".join(text.split())).replace("’", "'").replace("‘", "'")
    key = folded(clean)
    count, review = _duration(key)
    add = ban = blocked = False
    goals = set()
    target = None
    # Türkçe büyük harfleri yalnız eşleştirmede dönüştür, özgün kimliği koru.
    if re.search(r"\b(?:ve|ama|fakat|ancak)$", key):
        review = True
    # Historical compact command, e.g. "A 12 dakika erken". Match the whole
    # request so an unrecognised suffix can never become an instruction.
    if re.fullmatch(rf"[a-z] {TIME} erken", key):
        clean = clean[0] + "'yı " + clean[2:] + "e al ve görevleri karşılaştır"
        key = folded(clean)
    start = 0
    for sep in SPLIT.finditer(key + ";"):
        clause = key[start:sep.start()].strip()
        original = clean[start:sep.start()].strip()
        start = sep.end()
        if not clause:
            review |= sep.group().isalpha()
            continue
        if prefix := WITHOUT.match(clause):
            ban = True
            clause = clause[prefix.end():]
            original = original[prefix.end():]
        if ADD.fullmatch(clause):
            add = True
        elif BAN.fullmatch(clause):
            ban = True
        elif BLOCK.fullmatch(clause):
            blocked = True
        elif re.fullmatch(r"dosya(?:yı)? okuma(?:yın|yınız)?", clause):
            continue
        elif WAIT.fullmatch(clause):
            goals.add("bekleme")
        elif clause in ("görevleri karşılaştır", "görevleri kıyasla"):
            goals.add("görev")
        elif SHIFT.fullmatch(clause):
            target = original.split("'", 1)[0]
        else:
            review = True

    resource = "çelişki" if add and ban else "yasak" if ban else "ekle" if add else "yok"
    if not goals and review:
        for stem in ("bekleme", "görev", "yatırım"):
            if re.search(rf"\b{stem}\w*\b", key):
                goals.add(stem)
    goal = next(iter(goals)) if len(goals) == 1 else "belirsiz"
    review |= goal == "belirsiz" or resource == "çelişki"
    if target is not None:
        review |= goal != "görev" or count is None or (folded(target) == "c" and blocked)
    return dict(amac=goal, dakika=count, birim="dk" if count is not None else None,
                yeni_kaynak_yasak=ban, kaynak_istegi=resource, kapsamli_yasak=blocked,
                hedef=None if review else target,
                onerilen_erken_dk=count if target and not review else None,
                inceleme=review, dosya_izni=False, kapsamli_izin=False, calistir=False)

"""Yerel, denetlenebilir yönlendirme. Hiçbir giriş komut veya izin üretmez."""
from pathlib import Path
import re
from reader import folded, minutes, check

GUIDE = Path(__file__).resolve().parents[1]/"references"/"guide.md"
def catalogue():
    text=GUIDE.read_text(encoding="utf8")
    rows=re.findall(r"^- \*\*(S\d\d) · (.+?)\. “(.+?)”\*\* (.+)$", text, re.M)
    check([r[0] for r in rows]==[f"S{i:02}" for i in range(1,31)],"Yönlendirme sözlüğü eksik.")
    return rows


def route(prompt):
    norm=lambda s: " ".join(re.findall(r"\w+", folded(s)))
    token=norm(prompt)
    for code, field, question, note in catalogue():
        if token in (code.lower(),norm(question)):
            action={"S01":"dene","S02":"kuyruk","S08":"kuyruk","S11":"dene",
                    "S14":"kuyruk","S17":"dene"}.get(code)
            return dict(code=code, field=field, question=question, boundary=note,
                        action=action, automatic=False)
    return dict(code=None, boundary="Soru için amaç ve uygunluk kuralını netleştir.",automatic=False)


def intent(prompt):
    """Sınırlı, açık ifadeler. Belirsizliği model kararıyla tamamlama."""
    key=folded(prompt)
    stop=bool(re.search(r"\b(?:ekleme|eklemeyin|artırma|arttırma|olmadan)\b",key))
    result=dict(no_add=stop, explicit_permission=False, shift=None, target=None)
    negative=bool(re.search(r"\b(?:alma(?:yın|yınız)?|değiştirme(?:yin|yiniz)?|çekme(?:yin|yiniz)?|getirme(?:yin|yiniz)?|kısaltma(?:yın|yınız)?|yapma(?:yın|yınız)?|istemiyorum)\b",key))
    pattern=r"(?<![\w.,+\-])(\d+(?:[.,]\d+)?)\s*(dakika|dk|saat|sa)\s+(?:daha\s+)?(?:erken\w*|öne\b)"
    values=list(re.finditer(pattern,key))
    if len(values)==1 and not negative:
        match=values[0]
        result["shift"]=minutes(match[1]+" "+match[2])
        prior=prompt[:match.start()].strip()
        ident=re.search(r"(?:^|\s)([\w.-]+)(?:['’](?:y?[ıiuü]))?(?:\s+(?:kaynağını|hazırlığını))?$",prior)
        if ident:
            result["target"]=ident.group(1)
    result["review"]=negative or len(values)>1
    return result

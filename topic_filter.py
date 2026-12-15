# -*- coding: utf-8 -*-
"""
topic_filter.py — فلترة المواضيع الخدمية وتنقية السكربت قبل الصوت
================================================================
القناة محتواها أخبار وملخصات وتحليل كورة. المواضيع الخدمية اللي محورها
القنوات الناقلة/الترددات/طريقة المشاهدة/البث المجاني/موعد مباراة بس
مش خبر كورة ولازم تترفض في مسار الترندات ومسار المصادر معاً.

وكمان فحص صارم للسكربت المولّد قبل توليد الصوت:
- مفيش تسريب تعليمات/برومبت (إنجليزي تعليمي أو كلام meta عن التوليد/اللهجة)
- مفيش عناوين/مواضيع جانبية مش من الخبر المختار (طقس، تعليم، سياسة...)
- مفيش محور خدمي (قنوات/تردد/مشاهدة مجانية/اشتراك)
- مفيش ادعاء «اليوم/النهارده» لو المصدر بيقول تاريخ مختلف صراحة
- اللغة عربي أساسًا في السكربت والعنوان والوصف (مفيش مخرج إنجليزي يعدي)

الدوال نقية (من غير شبكة/ملفات) عشان تتختبر محلياً بأمثلة.
"""
import re
import unicodedata
from datetime import date, datetime

_AR_DIACRITICS = re.compile(r'[ً-ْٰـ]')


def normalize_ar(text):
    """تطبيع عربي بسيط للمقارنة: همزات/تاء مربوطة/ألف مقصورة/تشكيل/ترقيم"""
    t = unicodedata.normalize('NFKD', text or '')
    t = _AR_DIACRITICS.sub('', t)
    t = (t.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
           .replace('ة', 'ه').replace('ى', 'ي').replace('ؤ', 'و')
           .replace('ئ', 'ي'))
    t = re.sub(r'[^\w\s]', ' ', t, flags=re.UNICODE)
    return re.sub(r'\s+', ' ', t).strip().lower()


# عبارات خدمية قوية: وجودها في العنوان يعني الموضوع نفسه خدمي
# (إلا لو العنوان فيه حدث كروي فعلي وذكر القناة عرضي — انظر NEWS_MARKERS)
SERVICE_PHRASES = [
    "القنوات الناقله", "قنوات ناقله", "القناه الناقله", "قناه ناقله",
    "القنوات المفتوحه", "قناه مجانيه", "قنوات مجانيه", "قناه مفتوحه",
    "طريقه مشاهده", "كيفيه مشاهده", "ازاي تتفرج", "ازاي تشاهد",
    "كيف تشاهد", "مشاهده مباراه", "مشاهده المباراه",
    "بث مباشر مجاني", "البث المباشر المجاني", "مشاهده مجانا",
    "مشاهده مجانيه", "بدون اشتراك", "من غير اشتراك", "دون اشتراك",
    "تردد قناه", "تردد القناه", "ترددات القنوات", "التردد الجديد",
    "رابط مشاهده", "رابط البث", "روابط مشاهده",
    "فك تشفير", "القنوات المشفره", "قنوات مشفره",
    "سعر اشتراك", "اسعار الاشتراك", "باقات بين سبورت", "اشتراك بين سبورت",
    "اشتراك بي ان", "how to watch", "live stream free", "free live stream",
    "tv channel", "broadcast channel", "watch free",
]

# تلميحات خدمية أضعف: لوحدها مش كفاية للرفض، بتقوى بمحتوى خدمي
SERVICE_HINTS = [
    "قناه", "قنوات", "تردد", "مشاهده", "بث مباشر", "اشتراك",
    "بين سبورت", "بي ان سبورت", "bein",
]

# موعد/توقيت مباراة بس من غير خبر فعلي
SCHEDULE_PATTERNS = [
    r"(موعد|توقيت|ميعاد)\s+(مباراه|المباراه|ماتش|لقاء)",
    r"(امتي|متى|متي)\s+(مباراه|المباراه|ماتش)",
    r"جدول\s+(مباريات|المباريات)",
    r"مباريات\s+(اليوم|النهارده)\s*$",
]

# علامات خبر كروي فعلي: لو موجودة في العنوان، ذكر القناة/الموعد عرضي
NEWS_MARKERS = [
    "فاز", "يفوز", "هزم", "يهزم", "تعادل", "خسر", "يخسر", "سجل", "احرز",
    "هدف", "اهداف", "جون", "اصابه", "يغيب", "غياب", "عوده", "يعود",
    "انتقال", "ينتقل", "يوقع", "وقع", "ضم", "يضم", "صفقه", "رحيل",
    "يرحل", "اقاله", "يستقيل", "عقوبه", "ايقاف", "غرامه", "تصريح",
    "يعلن", "اعلن", "قرار", "تاجيل", "تغيير موعد", "تقديم موعد",
    "تشكيل", "قائمه", "استبعاد", "يستبعد", "انتصار", "هزيمه", "ريمونتادا",
    "ضربه جزاء", "ركله جزاء", "طرد", "انذار", "حكم", "فار", "تحكيم",
    "تجديد", "يجدد", "عقد", "راتب", "مفاوضات", "عرض رسمي", "اهتمام",
    "ازمة", "ازمه", "خلاف", "مشكله", "فضيحه", "تحقيق", "شكوي", "احتجاج",
    "بطل", "تتويج", "لقب", "صعود", "هبوط", "ترتيب", "صداره",
]


def _contains_any(norm_text, phrases):
    return [p for p in phrases if p in norm_text]


def is_service_topic(title, text=""):
    """
    يرجع (True, سبب) لو الموضوع خدمي (قنوات/مشاهدة/تردد/موعد بس)،
    و(False, "") لو خبر كورة فعلي — حتى لو بيذكر قناة عرضًا.
    """
    norm_title = normalize_ar(title)
    if not norm_title:
        return False, ""
    has_news = bool(_contains_any(norm_title, NEWS_MARKERS))

    strong = _contains_any(norm_title, SERVICE_PHRASES)
    if strong and not has_news:
        return True, "موضوع خدمي (قنوات/مشاهدة): " + strong[0]

    for pat in SCHEDULE_PATTERNS:
        if re.search(pat, norm_title) and not has_news:
            return True, "موعد/جدول مباراة من غير خبر فعلي"

    # محتوى خدمي تقيل: العنوان فيه تلميح والمتن مليان عبارات خدمية،
    # أو المتن نفسه خدمي بالكامل من أوله. مقال خبر حقيقي بيذكر القناة
    # الناقلة في فقرة أخيرة مش هيقع هنا لأن عباراته قليلة ومتأخرة.
    if text and not has_news:
        head = normalize_ar(text[:1800])
        found = _contains_any(head, SERVICE_PHRASES)
        hints = _contains_any(norm_title, SERVICE_HINTS)
        if len(found) >= 3 and hints:
            return True, "محتوى خدمي (قنوات/مشاهدة): " + "، ".join(found[:3])
        if len(found) >= 5:
            return True, "محتوى خدمي بالكامل: " + "، ".join(found[:3])

    return False, ""


# ----------------------------------------------------------------------
# فحص السكربت المولّد قبل الصوت
# ----------------------------------------------------------------------

# تسريب تعليمات/برومبت: إنجليزي تعليمي أو كلام meta عن التوليد
PROMPT_LEAK_PHRASES = [
    "transcript", "instructions", "do not read", "read only",
    "egyptian arabic", "cairo accent", "colloquial", "dialect",
    "voice over", "voice-over", "system prompt", "prompt",
    "json", "video_script", "shorts_script", "speak only",
    "perform the", "commentator talking",
    "تعليمات", "اللهجه المصريه", "العاميه المصريه", "النص التالي",
    "اقرا النص", "اقرأ النص", "لا تقرا", "متقراش التعليمات",
    "ذكاء اصطناعي", "نموذج لغوي", "برومبت", "السكريبت ده",
    "حسب التعليمات", "وفقا للتعليمات",
]

# مواضيع جانبية مش كورة: لو ظهرت في السكربت ومش في الخبر المختار = حشو
OFF_TOPIC_PHRASES = [
    "طقس", "امطار", "درجات الحراره", "سانت كاترين", "تحت الصفر",
    "وزاره التعليم", "الثانويه العامه", "استماره", "طلبه الثانويه",
    "امتحانات", "نتيجه الثانويه", "تنسيق الجامعات",
    "اسعار الذهب", "سعر الدولار", "اسعار الحديد", "اسعار الاسمنت",
    "بورصه", "انتخابات", "مجلس النواب", "الحكومه تعلن",
    "زلزال", "حادث مروري", "حريق", "جريمه قتل",
    "مسلسل", "فيلم جديد", "اغنيه جديده", "حفله غنائيه",
]

# محور خدمي جوه السكربت نفسه
SCRIPT_SERVICE_PHRASES = [
    "قناه مجانيه", "قنوات مجانيه", "بدون اشتراك", "من غير اشتراك",
    "القنوات الناقله", "القناه الناقله", "تردد القناه", "تردد قناه",
    "ازاي تتفرج", "طريقه مشاهده", "مشاهده مجانا", "بث مباشر مجاني",
    "اشتراك بين سبورت", "باقات بين",
]

_MONTHS_AR = {
    "يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "أبريل": 4,
    "مايو": 5, "يونيو": 6, "يوليو": 7, "اغسطس": 8, "أغسطس": 8,
    "سبتمبر": 9, "اكتوبر": 10, "أكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}


def _explicit_dates(text):
    """تواريخ صريحة (يوم شهر سنة) أو (يوم/شهر/سنة) في النص"""
    out = []
    t = text or ""
    for m in re.finditer(r"(\d{1,2})\s+(يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)\s+(\d{4})", t):
        try:
            out.append(date(int(m.group(3)), _MONTHS_AR[m.group(2)], int(m.group(1))))
        except (ValueError, KeyError):
            pass
    for m in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", t):
        try:
            out.append(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            pass
    return out


def _cairo_today():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Africa/Cairo")).date()
    except Exception:
        return date.today()


_AR_LETTER = re.compile(r'[\u0621-\u064A\u066E-\u06D3]')
_LATIN_LETTER = re.compile(r'[A-Za-z]')


def arabic_share(text):
    """نسبة الحروف العربية من مجموع الحروف العربية+اللاتينية (0..1)"""
    t = text or ""
    ar = len(_AR_LETTER.findall(t))
    la = len(_LATIN_LETTER.findall(t))
    if ar + la == 0:
        return 0.0
    return ar / (ar + la)


# حدود اللغة: السكربت/الوصف عربي شبه كامل (أسماء أجنبية قليلة بحروف
# لاتينية مسموحة)، والعنوان أقصر فحدّه أخف شوية عشان اسم نادي/لاعب.
_LANGUAGE_FIELDS = [
    ("video_script", "سكربت الفيديو", 0.80),
    ("shorts_script", "سكربت الشورت", 0.80),
    ("video_title", "عنوان الفيديو", 0.65),
    ("shorts_title", "عنوان الشورت", 0.65),
    ("video_description", "وصف الفيديو", 0.75),
    ("facebook_post", "بوست فيسبوك", 0.75),
]


def language_problems(content):
    """
    مشاكل لغة صارمة: أي حقل مش عربي أساسًا (إنجليزي أو مخلوط تقيل)
    يترفض ويتجرب موديل تاني — مفيش نشر بإنجليزي على قناة عربية.
    الحقول الفاضية بتتخطى (غيابها مشكلة تانية بيعالجها باقي الكود).
    """
    probs = []
    for key, label, min_share in _LANGUAGE_FIELDS:
        val = (content.get(key) or "").strip()
        if not val:
            continue
        share = arabic_share(val)
        if share < min_share:
            probs.append(
                f"{label} مش عربي (نسبة العربي {share:.0%} "
                f"والحد {min_share:.0%}): {val[:60]}")
    return probs


def script_hard_problems(content, source_text, today=None):
    """
    مشاكل صارمة في المحتوى المولّد: وجود أي واحدة يعني السكربت ميتنشرش
    (إعادة توليد بموديل تاني، ومش بيتحفظ كـ«أفضل مرشح» بملاحظات).
    content: dict فيه video_title/shorts_title/video_script/shorts_script
    """
    probs = language_problems(content)
    title = (content.get("video_title") or "") + " " + (content.get("shorts_title") or "")
    script = (content.get("video_script") or "") + "\n" + (content.get("shorts_script") or "")
    norm_title = normalize_ar(title)
    norm_script = normalize_ar(script)
    norm_source = normalize_ar(source_text)

    # 1) تسريب تعليمات/برومبت
    leaks = _contains_any(norm_script + " " + (script or "").lower(),
                          PROMPT_LEAK_PHRASES)
    if leaks:
        probs.append("تسريب تعليمات/برومبت في السكربت: " + "، ".join(leaks[:3]))

    # 2) محور خدمي: عنوان خدمي أو سكربت مليان كلام قنوات/مشاهدة
    svc, reason = is_service_topic(title)
    if svc:
        probs.append("عنوان خدمي: " + reason)
    svc_in_script = _contains_any(norm_script, SCRIPT_SERVICE_PHRASES)
    if len(svc_in_script) >= 2:
        probs.append("السكربت محوره القنوات/المشاهدة: " + "، ".join(svc_in_script[:3]))

    # 3) عناوين/مواضيع جانبية مش من الخبر المختار
    off = [p for p in OFF_TOPIC_PHRASES
           if p in norm_script and p not in norm_source]
    if off:
        probs.append("مواضيع جانبية مش من الخبر: " + "، ".join(off[:3]))

    # 4) ادعاء «اليوم» والمصدر بيقول تاريخ مختلف صراحة
    today = today or _cairo_today()
    claims_today = any(w in norm_title or w in norm_script
                       for w in ("اليوم", "النهارده", "النهاردة", "الليله"))
    if claims_today:
        dates = _explicit_dates(source_text)
        if dates and today not in dates:
            probs.append(
                "بيقول «اليوم» والمصدر تاريخه " +
                "، ".join(d.isoformat() for d in dates[:2]) +
                f" والنهارده {today.isoformat()}")

    return probs

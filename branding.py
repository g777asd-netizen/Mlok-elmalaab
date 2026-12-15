# -*- coding: utf-8 -*-
"""
branding.py — الهوية البصرية الموحدة لقناة ملوك الملعب
=======================================================
- ألوان ثابتة: كحلي + ذهبي (نفس هوية القناة)
- خط Cairo العربي (يُحمّل تلقائياً من Google Fonts ويُخزّن في assets/fonts)
- رسم عربي صحيح: raqm أولاً، ومع arabic_reshaper + python-bidi كخطة بديلة
- مكونات: شريط سفلي (Lower Third) + بطاقة افتتاحية + بطاقة ختامية + تحسين الصور
"""

import os
import re
import requests
import PIL.Image
from PIL import ImageDraw, ImageFont, ImageFilter, ImageEnhance, features

# ====================== الهوية ======================
BRAND = {
    "navy": (10, 26, 51),        # الكحلي الأساسي
    "navy_dark": (6, 17, 34),    # كحلي أغمق للتدرج
    "gold": (212, 175, 55),      # الذهبي
    "white": (255, 255, 255),
    "gray": (200, 205, 215),
    "red": (198, 16, 46),        # شارة "عاجل"
}

CHANNEL_NAME_AR = "ملوك الملعب"
CHANNEL_NAME_EN = "KINGS OF THE STADIUM"

# ألوان الأندية: (كلمات البحث، لون الإطار/التمييز، لون الإبراز)
CLUB_COLORS = [
    (("الأهلي", "الاهلي"), (198, 16, 46), (255, 90, 90)),
    (("الزمالك",), (225, 228, 235), (230, 60, 80)),
    (("بيراميدز",), (70, 160, 230), (120, 205, 255)),
    (("منتخب مصر", "الفراعنة"), (198, 16, 46), (212, 175, 55)),
    (("ريال مدريد",), (225, 228, 235), (212, 175, 55)),
    (("برشلونة", "برشلونه"), (165, 0, 68), (255, 80, 140)),
    (("ليفربول",), (200, 16, 46), (255, 100, 100)),
    (("مانشستر سيتي", "السيتي"), (108, 171, 221), (160, 215, 255)),
    (("الهلال",), (0, 84, 180), (90, 165, 255)),
    (("النصر",), (255, 200, 0), (255, 220, 90)),
]
FIRE = (255, 110, 30)          # لون ناري للأرقام والكلمات الساخنة
_HOT_WORDS = ("عاجل", "حصري", "رسميًا", "رسميا", "صفقة", "انتقال", "هدف", "أهداف",
              "فوز", "خسارة", "بطولة", "كأس", "إصابة", "رحيل", "تجديد", "مليون",
              "نهائي", "قمة", "ديربي", "تاريخي", "قياسي")
_CLUB_WORDS = tuple(k for keys, _, _ in CLUB_COLORS for k in keys)


def detect_accent(*texts):
    """يرجع (لون الإطار، لون الإبراز) حسب النادي المذكور، أو الكحلي/الذهبي الافتراضي"""
    blob = " ".join(t or "" for t in texts)
    for keys, frame_c, hi_c in CLUB_COLORS:
        if any(k in blob for k in keys):
            return frame_c, hi_c
    return BRAND["gold"], BRAND["gold"]


def _word_color(word, accent_hi):
    """تلوين تلقائي: أرقام/نتائج ونسب = ناري، أندية = لون النادي، كلمات ساخنة = ذهبي"""
    w = word.strip("،,.!؟?()«»\"'-")
    if any(ch.isdigit() for ch in w) or "%" in w or "٪" in w:
        return FIRE
    if w in _CLUB_WORDS or any(w == k.split()[-1] and len(w) > 3 for k in _CLUB_WORDS):
        return accent_hi
    if w in _HOT_WORDS:
        return BRAND["gold"]
    return BRAND["white"]


# كلمات بتتشال في prepare_for_speech فمش بتتنطق أصلاً
_UNSPOKEN_WORDS = {"لقد", "سوف", "إذ", "حيث"}
# كلمات منطوقها مختلف الطول عن المعروض (مصرنة)
_SPOKEN_LEN = {"الآن": 5, "حالياً": 5, "حاليا": 5, "لماذا": 3, "كيف": 4,
               "ماذا": 3, "كثيراً": 3, "كثيرا": 3, "جداً": 3, "جدا": 3,
               "أيضاً": 4, "أيضا": 4, "فقط": 2, "غداً": 4, "غدا": 4,
               "أمس": 5, "الذين": 4, "الذي": 4, "التي": 4}


def _spoken_word_weight(word):
    """وزن توقيت الكلمة بزمن نطقها الفعلي مش طولها المعروض:
    تشكيل ما بيتحسبش، الأرقام بتتنطق كلمات (4-1 = أربعة واحد)،
    علامات الترقيم وقفات، وكلمات محذوفة في النطق وزنها شبه صفر."""
    w = re.sub(r"[\u064B-\u0652\u0640]", "", word)
    core = w.strip("،,.!؟?()«»\"':؛-")
    if core in _UNSPOKEN_WORDS:
        return 0.2
    if core in _SPOKEN_LEN:
        weight = float(_SPOKEN_LEN[core] + 2)
    elif any(ch.isdigit() for ch in core):
        # كل رقم بيتنطق كلمة (~٤ حروف) والنتيجة رقمين بينهم وقفة قصيرة
        digits = sum(ch.isdigit() for ch in core)
        weight = digits * 4.5 + 2
        if "%" in core or "٪" in core:
            weight += 6            # «في المية»
    else:
        weight = len(core) + 2.0
    # وقفات الترقيم
    if w.endswith(("،", "؛", ":")):
        weight += 3.0
    elif w.endswith((".", "!", "؟", "?")):
        weight += 5.0
    return weight


def _is_breaking(title):
    return any(k in (title or "") for k in ("عاجل", "حصري", "رسميًا", "رسميا", "الآن", "فورًا", "فورا"))


def _rr(draw, box, radius=0, **kw):
    """rounded_rectangle آمن: يقص الـ radius لحدود الشكل عشان PIL ميقعش
    لما الـ radius يقرب من نص العرض/الارتفاع (سبب تجمد عينة سابقة)"""
    (x0, y0), (x1, y1) = (box[0], box[1]) if isinstance(box[0], (list, tuple)) \
        else ((box[0], box[1]), (box[2], box[3]))
    w, h = abs(x1 - x0), abs(y1 - y0)
    r = max(0.0, min(float(radius or 0), w / 2 - 0.5, h / 2 - 0.5))
    if w < 2 or h < 2:
        draw.rectangle(box, fill=kw.get('fill'))
        return
    draw.rounded_rectangle(box, radius=r, **kw)


# ====================== الخطوط ======================
FONT_DIR = os.path.join("assets", "fonts")
CAIRO_FONT_PATH = os.path.join(FONT_DIR, "Cairo.ttf")
CAIRO_FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"


def ensure_fonts():
    """تحميل خط Cairo مرة واحدة وتخزينه محلياً"""
    os.makedirs(FONT_DIR, exist_ok=True)
    if not os.path.exists(CAIRO_FONT_PATH) or os.path.getsize(CAIRO_FONT_PATH) < 100000:
        print("🔤 تحميل خط Cairo ...")
        r = requests.get(CAIRO_FONT_URL, timeout=60)
        r.raise_for_status()
        with open(CAIRO_FONT_PATH, "wb") as f:
            f.write(r.content)
    return CAIRO_FONT_PATH


def get_font(size, bold=True):
    """خط Cairo بوزن Bold/Regular من الخط المتغير، مع بدائل آمنة"""
    candidates = [
        CAIRO_FONT_PATH,
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in candidates:
        try:
            font = ImageFont.truetype(path, int(size))
            if "Cairo" in path:
                try:
                    font.set_variation_by_name("Bold" if bold else "Regular")
                except Exception:
                    pass
            return font
        except Exception:
            continue
    return ImageFont.load_default()


# ====================== رسم النص العربي ======================
RAQM = features.check("raqm")

_reshaper = None
_get_display = None
if not RAQM:
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        _reshaper = arabic_reshaper
        _get_display = get_display
    except ImportError:
        pass


def _ar(text):
    """إرجاع (النص، kwargs) المناسبين لرسم عربي صحيح الاتجاه والتشكيل"""
    if RAQM:
        return text, {"direction": "rtl", "language": "ar"}
    if _reshaper and _get_display:
        return _get_display(_reshaper.reshape(text)), {}
    return text, {}


def draw_rtl(draw, xy, text, font, fill, **kwargs):
    t, kw = _ar(text)
    draw.text(xy, t, font=font, fill=fill, **kw, **kwargs)


def text_size(draw, text, font):
    t, kw = _ar(text)
    try:
        bbox = draw.textbbox((0, 0), t, font=font, **kw)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    except Exception:
        return len(text) * font.size // 2, font.size


def wrap_rtl(draw, text, font, max_width, max_lines=3):
    """تقسيم النص لسطور بعرض أقصى. يرجع (السطور، هل تم الاختصار)"""
    words = text.split()
    lines, current = [], ""
    for w in words:
        trial = (current + " " + w).strip()
        if not current or text_size(draw, trial, font)[0] <= max_width:
            current = trial
        else:
            lines.append(current)
            current = w
    if current:
        lines.append(current)
    truncated = len(lines) > max_lines
    if truncated:
        lines = lines[:max_lines]
        used = len(" ".join(lines).split())
        if used < len(words):
            lines[-1] = lines[-1].rstrip("،,. ") + " ..."
    return lines, truncated


# ====================== المكونات ======================
def create_brand_overlay(width, height, breaking=True, out_path=None):
    """الشريط السفلي الموحد: شريط كحلي بخط ذهبي + اسم القناة + شارة عاجل"""
    img = PIL.Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    bar_h = int(height * 0.13)
    bar_y = height - bar_h

    # الشريط الكحلي + الخط الذهبي أعلاه
    draw.rectangle([(0, bar_y), (width, height)], fill=BRAND["navy"] + (235,))
    draw.rectangle([(0, bar_y), (width, bar_y + max(4, height // 180))], fill=BRAND["gold"] + (255,))

    # اسم القناة بالعربي (يمين) بالذهبي — مواضع ثابتة داخل الشريط
    name_font = get_font(bar_h * 0.38, bold=True)
    nw, nh = text_size(draw, CHANNEL_NAME_AR, name_font)
    pad = int(width * 0.02)
    draw_rtl(draw, (width - pad - nw, bar_y + bar_h * 0.10), CHANNEL_NAME_AR,
             name_font, BRAND["gold"] + (255,))

    # الاسم الإنجليزي تحته صغير
    en_font = get_font(bar_h * 0.17, bold=False)
    ew, eh = text_size(draw, CHANNEL_NAME_EN, en_font)
    draw.text((width - pad - ew, bar_y + bar_h * 0.62), CHANNEL_NAME_EN,
              font=en_font, fill=BRAND["gray"] + (220,))

    # ميدالية صغيرة يسار الشريط
    chip_font = get_font(bar_h * 0.30, bold=True)
    chip_text = "كورة على مدار الساعة"
    cw, ch = text_size(draw, chip_text, chip_font)
    chip_pad_x, chip_pad_y = int(width * 0.012), int(bar_h * 0.12)
    chip_x0 = pad
    chip_y0 = bar_y + (bar_h - (ch + chip_pad_y * 2)) / 2
    chip_rect = [(chip_x0, chip_y0), (chip_x0 + cw + chip_pad_x * 2, chip_y0 + ch + chip_pad_y * 2)]
    _rr(draw, chip_rect, radius=(chip_rect[1][1] - chip_rect[0][1]) / 2,
                           outline=BRAND["gold"] + (255,), width=max(2, height // 400))
    draw_rtl(draw, (chip_x0 + chip_pad_x, chip_y0 + chip_pad_y - ch * 0.1), chip_text,
             chip_font, BRAND["white"] + (235,))

    # شارة عاجل فوق الشريط
    if breaking:
        badge_font = get_font(int(height * 0.032), bold=True)
        badge_text = "عاجل"
        bw, bh = text_size(draw, badge_text, badge_font)
        bp_x, bp_y = int(width * 0.014), int(height * 0.010)
        b_w = bw + bp_x * 2
        b_h = bh + bp_y * 2
        bx0 = width - b_w - int(width * 0.02)
        by0 = bar_y - b_h - int(height * 0.015)
        _rr(draw, [(bx0, by0), (bx0 + b_w, by0 + b_h)], radius=b_h / 2,
                               fill=BRAND["red"] + (255,))
        draw_rtl(draw, (bx0 + bp_x, by0 + bp_y - bh * 0.1), badge_text, badge_font,
                 BRAND["white"] + (255,))

    # لوجو صغير أعلى اليمين (علامة مائية نصية)
    wm_font = get_font(int(height * 0.030), bold=True)
    wm_text = CHANNEL_NAME_AR
    ww, wh = text_size(draw, wm_text, wm_font)
    wx = width - ww - int(width * 0.02)
    wy = int(height * 0.025)
    box_pad = int(width * 0.008)
    _rr(draw, 
        [(wx - box_pad, wy - box_pad // 2), (wx + ww + box_pad, wy + wh + box_pad)],
        radius=(wh + box_pad) / 2, fill=BRAND["navy"] + (170,),
        outline=BRAND["gold"] + (220,), width=max(2, height // 450))
    draw_rtl(draw, (wx, wy - wh * 0.1), wm_text, wm_font, BRAND["gold"] + (255,))

    out_path = out_path or f"overlay_{width}x{height}.png"
    img.save(out_path)
    return out_path


def _bg_navy(width, height):
    """خلفية كحلية متدرجة بسيطة"""
    img = PIL.Image.new("RGB", (width, height), BRAND["navy"])
    top = PIL.Image.new("RGB", (width, height // 2), BRAND["navy_dark"])
    img.paste(top, (0, 0))
    img = img.filter(ImageFilter.GaussianBlur(radius=max(8, height // 40)))
    return img


def _gold_frame(draw, width, height):
    m = int(min(width, height) * 0.035)
    draw.rectangle([(m, m), (width - m, height - m)], outline=BRAND["gold"],
                   width=max(3, height // 300))


def create_intro_card(title, out_path="intro_card.png", width=1920, height=1080, date_str=""):
    """بطاقة افتتاحية: عنوان الخبر بخط كبير على هوية القناة"""
    ensure_fonts()
    img = _bg_navy(width, height)
    draw = ImageDraw.Draw(img)
    _gold_frame(draw, width, height)

    # ترويسة القناة
    head_font = get_font(int(height * 0.045), bold=True)
    hw, hh = text_size(draw, CHANNEL_NAME_AR, head_font)
    draw_rtl(draw, ((width - hw) / 2, int(height * 0.12)), CHANNEL_NAME_AR, head_font, BRAND["gold"])
    en_font = get_font(int(height * 0.022), bold=False)
    ew, _ = text_size(draw, CHANNEL_NAME_EN, en_font)
    draw.text(((width - ew) / 2, int(height * 0.12) + hh + int(height * 0.015)), CHANNEL_NAME_EN,
              font=en_font, fill=BRAND["gray"])

    # خط ذهبي فاصل
    line_y = int(height * 0.26)
    draw.rectangle([(int(width * 0.35), line_y), (int(width * 0.65), line_y + max(3, height // 300))],
                   fill=BRAND["gold"])

    # العنوان بأكبر خط يتسع في 3 سطور بدون اختصار
    size = int(height * 0.085)
    title_font = get_font(size, bold=True)
    lines, truncated = wrap_rtl(draw, title, title_font, int(width * 0.80), max_lines=3)
    while truncated and size > int(height * 0.038):
        size = int(size * 0.9)
        title_font = get_font(size, bold=True)
        lines, truncated = wrap_rtl(draw, title, title_font, int(width * 0.80), max_lines=3)

    total_h = 0
    sizes = []
    for ln in lines:
        lw, lh = text_size(draw, ln, title_font)
        sizes.append((lw, lh))
        total_h += lh + int(size * 0.35)
    y = int(height * 0.34) + (int(height * 0.40) - total_h) // 2
    for ln, (lw, lh) in zip(lines, sizes):
        # ظل خفيف ثم النص
        draw_rtl(draw, ((width - lw) / 2 + 3, y + 3), ln, title_font, (0, 0, 0))
        draw_rtl(draw, ((width - lw) / 2, y), ln, title_font, BRAND["white"])
        y += lh + int(size * 0.35)

    # التاريخ أسفل
    if date_str:
        d_font = get_font(int(height * 0.028), bold=False)
        dw, dh = text_size(draw, date_str, d_font)
        draw_rtl(draw, ((width - dw) / 2, int(height * 0.86)), date_str, d_font, BRAND["gold"])

    img.save(out_path)
    return out_path


def create_outro_card(out_path="outro_card.png", width=1920, height=1080):
    """بطاقة ختامية: دعوة للاشتراك"""
    ensure_fonts()
    img = _bg_navy(width, height)
    draw = ImageDraw.Draw(img)
    _gold_frame(draw, width, height)

    main_font = get_font(int(height * 0.085), bold=True)
    line1 = "اشترك في القناة"
    w1, h1 = text_size(draw, line1, main_font)
    draw_rtl(draw, ((width - w1) / 2, int(height * 0.32)), line1, main_font, BRAND["gold"])

    sub_font = get_font(int(height * 0.045), bold=False)
    line2 = "وفعل الجرس عشان يوصلك كل جديد أول بأول"
    w2, h2 = text_size(draw, line2, sub_font)
    draw_rtl(draw, ((width - w2) / 2, int(height * 0.32) + h1 + int(height * 0.05)), line2,
             sub_font, BRAND["white"])

    chip_font = get_font(int(height * 0.035), bold=True)
    cw, ch = text_size(draw, CHANNEL_NAME_AR, chip_font)
    cy = int(height * 0.72)
    _rr(draw, 
        [((width - cw) / 2 - int(width * 0.015), cy - int(height * 0.012)),
         ((width + cw) / 2 + int(width * 0.015), cy + ch + int(height * 0.018))],
        radius=(ch + int(height * 0.03)) / 2, outline=BRAND["gold"], width=max(3, height // 350))
    draw_rtl(draw, ((width - cw) / 2, cy - ch * 0.1), CHANNEL_NAME_AR, chip_font, BRAND["gold"])

    img.save(out_path)
    return out_path


def enhance_image(path):
    """تحسين بسيط لجودة صورة الخبر: ألوان + تباين + حدة"""
    try:
        img = PIL.Image.open(path).convert("RGB")
        img = ImageEnhance.Color(img).enhance(1.08)
        img = ImageEnhance.Contrast(img).enhance(1.06)
        img = ImageEnhance.Sharpness(img).enhance(1.15)
        img.save(path, "JPEG", quality=95)
        print("✨ تم تحسين الصورة")
    except Exception as e:
        print(f"⚠️ تخطي تحسين الصورة: {e}")


def draw_anchored(draw, xy, text, font, fill, anchor="la"):
    """رسم نص عربي بموضع دقيق: xy هو نقطة المرساة (l/m/r أفقياً، وأعلى الحبر رأسياً).
    يعتمد على قياس الحبر الفعلي textbbox فيعمل بشكل صحيح مع وبدون raqm."""
    t, kw = _ar(text)
    bbox = draw.textbbox((0, 0), t, font=font, **kw)
    x, y = xy
    if anchor.startswith('m'):
        x = x - (bbox[0] + bbox[2]) / 2
    elif anchor.startswith('r'):
        x = x - bbox[2]
    else:
        x = x - bbox[0]
    draw.text((x, y - bbox[1]), t, font=font, fill=fill, **kw)


# ====================== شرائح المحتوى (فيديو بدون أي صور خارجية) ======================
def _fit_font(draw, text, start_size, max_width, max_lines, min_size):
    """أكبر خط يجعل النص يتسع في max_lines بدون اختصار"""
    size = int(start_size)
    while size > min_size:
        font = get_font(size, bold=True)
        lines, truncated = wrap_rtl(draw, text, font, max_width, max_lines=max_lines)
        if not truncated:
            return font, lines
        size = int(size * 0.92)
    font = get_font(min_size, bold=True)
    lines, _ = wrap_rtl(draw, text, font, max_width, max_lines=max_lines)
    return font, lines


def _to_arabic_digits(n):
    return "".join("٠١٢٣٤٥٦٧٨٩"[int(d)] if d.isdigit() else d for d in str(n))


def create_content_slide(text, out_path, width, height, index=1, total=1, kicker=""):
    """
    شريحة محتوى أصلية بالهوية البصرية: خلفية كحلية متدرجة + إطار ذهبي
    + شارة القناة أعلى + النص بخط كبير في المنتصف + شريط تقدم ذهبي أسفل.
    تُستخدم بدلاً من صور المواقع (صفر محتوى محمي بحقوق ملكية).
    """
    ensure_fonts()
    img = _bg_navy(width, height)
    draw = ImageDraw.Draw(img)
    _gold_frame(draw, width, height)

    safe_bottom = int(height * 0.90)   # منطقة آمنة فوق الشريط السفلي

    # شارة القناة أعلى اليمين
    chip_font = get_font(int(height * 0.030), bold=True)
    cw, ch = text_size(draw, CHANNEL_NAME_AR, chip_font)
    pad_x, pad_y = int(width * 0.012), int(height * 0.010)
    cx1 = width - int(width * 0.045) - cw - pad_x * 2
    cy0 = int(height * 0.045)
    _rr(draw, 
        [(cx1, cy0), (cx1 + cw + pad_x * 2, cy0 + ch + pad_y * 2)],
        radius=(ch + pad_y * 2) / 2, fill=BRAND["navy_dark"],
        outline=BRAND["gold"], width=max(2, height // 450))
    draw_anchored(draw, (cx1 + cw + pad_x, cy0 + pad_y), CHANNEL_NAME_AR,
                  chip_font, BRAND["gold"], anchor="ra")

    # العداد أعلى اليسار
    if total > 1:
        # الرسم RTL يعكس ترتيب السلسلة: نبنيها معكوسة لتظهر "الحالي / الإجمالي"
        counter = f"{_to_arabic_digits(total)} / {_to_arabic_digits(index)}"
        cnt_font = get_font(int(height * 0.026), bold=False)
        draw_anchored(draw, (int(width * 0.05), cy0 + pad_y), counter, cnt_font,
                      BRAND["gray"], anchor="la")

    # سطر افتتاحي صغير (اختياري)
    top_y = int(height * 0.18)
    if kicker:
        k_font = get_font(int(height * 0.034), bold=True)
        kw, kh = text_size(draw, kicker, k_font)
        draw_anchored(draw, (width / 2, top_y), kicker, k_font, BRAND["gold"], anchor="ma")
        line_y = top_y + kh + int(height * 0.028)
        draw.rectangle([(int(width * 0.42), line_y), (int(width * 0.58), line_y + max(2, height // 350))],
                       fill=BRAND["gold"])
        top_y = line_y + int(height * 0.04)

    # النص الرئيسي: أكبر خط يتسع في 4 سطور داخل المنطقة الآمنة
    max_lines = 4 if height >= width else 5
    area_top = top_y + int(height * 0.03)
    area_bottom = safe_bottom - int(height * 0.06)
    font, lines = _fit_font(draw, text, int(height * 0.075), int(width * 0.82),
                            max_lines, int(height * 0.030))
    line_gap = int(font.size * 0.38)
    sizes = [text_size(draw, ln, font) for ln in lines]
    total_h = sum(lh for _, lh in sizes) + line_gap * (len(lines) - 1)
    y = area_top + max(0, (area_bottom - area_top - total_h) // 2)
    for ln, (lw, lh) in zip(lines, sizes):
        draw_anchored(draw, (width / 2 + 3, y + 3), ln, font, (0, 0, 0), anchor="ma")
        draw_anchored(draw, (width / 2, y), ln, font, BRAND["white"], anchor="ma")
        y += lh + line_gap

    # شريط التقدم الذهبي أسفل
    if total > 1:
        bar_w = int(width * 0.5)
        bar_x = (width - bar_w) // 2
        bar_y = safe_bottom - int(height * 0.012)
        _rr(draw, [(bar_x, bar_y), (bar_x + bar_w, bar_y + max(4, height // 220))],
                               radius=max(2, height // 440), fill=BRAND["navy_dark"],
                               outline=BRAND["gray"], width=1)
        fill_w = int(bar_w * index / total)
        if fill_w > 0:
            _rr(draw, [(bar_x, bar_y), (bar_x + fill_w, bar_y + max(4, height // 220))],
                                   radius=max(2, height // 440), fill=BRAND["gold"])

    img.save(out_path)
    return out_path



def _cover_crop(img, w, h, focal=(0.5, 0.5)):
    """قصّ وتغطية بنقطة تركيز (0..1) — قصّات مختلفة من نفس الصورة للتنوع"""
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    img = img.resize((nw, nh), PIL.Image.LANCZOS)
    x = int((nw - w) * min(max(focal[0], 0.0), 1.0))
    y = int((nh - h) * min(max(focal[1], 0.0), 1.0))
    return img.crop((x, y, x + w, y + h))


def _hero_layer(hero_image, w, h, accent, radius=24, overscan=0.06, focal=(0.5, 0.5)):
    """طبقة صورة بطل جاهزة: قصّ/تغطية + تدرج كحلي سفلي + إطار بلون النادي.
    overscan يضيف هامش حركة بطيئة خفيفة (بان) من غير إعادة تحجيم كل إطار.
    يرجع None لو مفيش صورة أو فشل فتحها — التخطيط يرجع للعنصر الفيكتور."""
    if not hero_image:
        return None
    try:
        img = PIL.Image.open(hero_image).convert("RGB")
    except Exception:
        return None
    ow, oh = int(w * (1 + overscan)), int(h * (1 + overscan))
    img = _cover_crop(img, ow, oh, focal=focal)
    # تدرج كحلي من الأسفل لدمج الصورة مع الهوية
    grad = PIL.Image.linear_gradient("L").resize((ow, oh))
    grad = grad.point(lambda v: int(max(0, v - 110) * 1.5))
    navy = PIL.Image.new("RGB", (ow, oh), BRAND["navy_dark"])
    img = PIL.Image.composite(navy, img, grad)
    img = ImageEnhance.Color(img).enhance(1.06)
    rgba = img.convert("RGBA")
    # زوايا دائرية + إطار
    mask = PIL.Image.new("L", (ow, oh), 0)
    md = ImageDraw.Draw(mask)
    _rr(md, [(0, 0), (ow - 1, oh - 1)], radius=radius, fill=255)
    rgba.putalpha(mask)
    d = ImageDraw.Draw(rgba)
    _rr(d, [(1, 1), (ow - 2, oh - 2)], radius=radius,
                        outline=accent + (255,), width=max(3, h // 220))
    return _Layer(rgba) if '_Layer' in globals() else rgba


def _ball_vector(draw, cx, cy, r, accent):
    """عنصر فيكتور كبير: كرة قدم مبسطة بحلقات توهج (بديل الصورة الافتراضي)"""
    for k, a in ((1.45, 40), (1.25, 70)):
        rr = r * k
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=accent + (a,),
                     width=max(2, int(r * 0.03)))
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 246, 248, 255),
                 outline=accent + (255,), width=max(3, int(r * 0.035)))
    import math as _m
    pr = r * 0.34
    pts = [(cx + pr * _m.cos(-_m.pi / 2 + i * 2 * _m.pi / 5),
            cy + pr * _m.sin(-_m.pi / 2 + i * 2 * _m.pi / 5)) for i in range(5)]
    draw.polygon(pts, fill=(18, 24, 38, 255))
    for i in range(5):
        ang = -_m.pi / 2 + i * 2 * _m.pi / 5
        x1, y1 = cx + pr * _m.cos(ang), cy + pr * _m.sin(ang)
        x2, y2 = cx + r * 0.97 * _m.cos(ang), cy + r * 0.97 * _m.sin(ang)
        draw.line([(x1, y1), (x2, y2)], fill=(18, 24, 38, 255), width=max(2, int(r * 0.03)))
        px, py = cx + r * 0.82 * _m.cos(ang + 0.63), cy + r * 0.82 * _m.sin(ang + 0.63)
        sr = r * 0.16
        sp = [(px + sr * _m.cos(ang + j * 2 * _m.pi / 5),
               py + sr * _m.sin(ang + j * 2 * _m.pi / 5)) for j in range(5)]
        draw.polygon(sp, fill=(18, 24, 38, 255))


def create_thumbnail(title, out_path="thumbnail.png", width=1280, height=720,
                     breaking=None, hero_image=None, hero_images=None):
    """
    ثامبنيل بأسلوب مشبع: خلفية بلون النادي (أحمر ناري للأهلي، أزرق داكن للعام)
    + توهج/دخان + كولاج صور الخبر كبيرة في المقدمة + نص سفلي سطرين
    (أبيض ثم أصفر/برتقالي) بخط عريض وحد أسود سميك + شارة القناة أعلى اليمين.
    شارة «عاجل» بس لو العنوان يدل على عاجل فعلاً.
    """
    ensure_fonts()
    if breaking is None:
        breaking = _is_breaking(title)
    frame_c, accent = detect_accent(title)
    # خلفية مشبعة: لون النادي لو معروف، وإلا أزرق داكن
    bg_color = frame_c if frame_c != BRAND["gold"] else (8, 32, 84)
    if bg_color in ((225, 228, 235), (255, 200, 0)):   # أبيض/أصفر لا يصلح خلفية
        bg_color = (8, 32, 84)
    img = PIL.Image.new("RGBA", (width, height), bg_color + (255,))
    # تدرج تعتيم سفلي + توهج ودخان
    grad = PIL.Image.linear_gradient("L").resize((width, height))
    grad = grad.point(lambda v: int(max(0, v - 90) * 1.35))
    img = PIL.Image.composite(PIL.Image.new("RGBA", (width, height), (2, 6, 16, 255)),
                              img, grad)
    glow = _glow_sprite(int(width * 0.8), (255, 255, 255), 0.20) if '_glow_sprite' in globals() else None
    if glow is not None:
        glow.put(img, width * 0.5 - glow.w / 2, -glow.h * 0.35)
    draw = ImageDraw.Draw(img, "RGBA")
    for k in range(7):   # خطوط دخانية قطرية خفيفة
        x0 = width * (0.08 + 0.14 * k)
        draw.line([(x0, height), (x0 + width * 0.28, 0)],
                  fill=(255, 255, 255, 16), width=int(height * 0.05))

    # كولاج صور الخبر: حتى ٦ صور/وجوه مزدحمة في المقدمة على خلفية مشبعة
    heroes = list(hero_images or ([hero_image] if hero_image else []))
    collage_h = int(height * 0.66)
    if heroes:
        n = min(6, len(heroes))
        _all_slots = [(0.00, 0.03, 0.40, 0.64), (0.36, 0.00, 0.34, 0.60),
                      (0.66, 0.04, 0.34, 0.62), (0.16, 0.24, 0.34, 0.46),
                      (0.50, 0.26, 0.32, 0.44), (0.78, 0.28, 0.24, 0.42)]
        slots = _all_slots[:n] if n > 1 else [(0.18, 0.03, 0.64, 0.63)]
        if n == 2:
            slots = [(0.02, 0.04, 0.52, 0.62), (0.50, 0.02, 0.48, 0.58)]
        elif n == 3:
            slots = [(0.02, 0.04, 0.52, 0.62), (0.50, 0.02, 0.48, 0.58),
                     (0.30, 0.20, 0.42, 0.50)]
        for src, (fx, fy, fw, fh) in zip(heroes, slots):
            layer = _hero_layer(src, int(width * fw), int(height * fh), frame_c,
                                radius=int(height * 0.03), overscan=0.0,
                                focal=(0.5, 0.35))
            if layer is not None:
                layer.put(img, width * fx, height * fy)
    else:
        _ball_vector(draw, width * 0.5, height * 0.34, height * 0.27, accent)

    # شارة القناة أعلى اليمين
    chip_f = get_font(int(height * 0.045), bold=True)
    cw, ch = text_size(draw, CHANNEL_NAME_AR, chip_f)
    px, py = int(width * 0.014), int(height * 0.012)
    bx1, by0 = width - int(width * 0.02), int(height * 0.025)
    _rr(draw, [(bx1 - cw - px * 2, by0), (bx1, by0 + ch + py * 2)],
                           radius=(ch + py * 2) / 2, fill=(6, 17, 34, 235),
                           outline=BRAND["gold"] + (255,), width=max(2, height // 300))
    draw_anchored(draw, (bx1 - px, by0 + py), CHANNEL_NAME_AR, chip_f,
                  BRAND["gold"], anchor="ra")
    if breaking:
        bf = get_font(int(height * 0.055), bold=True)
        bw, bh = text_size(draw, "عاجل", bf)
        _rr(draw, [(int(width * 0.02), by0),
                                (int(width * 0.02) + bw + px * 2, by0 + bh + py * 2)],
                               radius=(bh + py * 2) / 2, fill=BRAND["red"] + (255,))
        draw_anchored(draw, (int(width * 0.02) + bw + px, by0 + py), "عاجل", bf,
                      BRAND["white"], anchor="ra")

    # نص سفلي: الجملة كاملة (مش مقصوصة) على سطرين متوازنين، سطر أبيض
    # وسطر أصفر/برتقالي بحد أسود سميك، بهوامش أمان والخط بيصغر لحد
    # ما النص كله يدخل جوه حدود الصورة بالحد بتاعه
    words = [w for w in title.replace(":", " ").split()
             if w.strip("،,.!؟?") and w.strip("،,.!؟?") != "ملف"]
    if len(words) > 8:      # عناوين البوت أصلاً ≤٧ كلمات؛ ده سقف أمان بس
        words = words[:8]
    if len(words) <= 3:
        lines = [" ".join(words)]
    else:
        # تقسيم متوازن: أقل فرق عرض بين السطرين
        best = None
        for cut in range(1, len(words)):
            a, b = " ".join(words[:cut]), " ".join(words[cut:])
            probe = get_font(int(height * 0.17), bold=True)
            diff = abs(text_size(draw, a, probe)[0] - text_size(draw, b, probe)[0])
            if best is None or diff < best[0]:
                best = (diff, [a, b])
        lines = best[1]
    lines = [ln for ln in lines if ln]
    max_text_w = width * 0.88          # هامش أمان ٦٪ من كل ناحية
    size = int(height * 0.17)
    while size > int(height * 0.05):
        font = get_font(size, bold=True)
        stroke = max(4, size // 14)
        # القياس بعد التشكيل وباحتساب الحد الأسود من الناحيتين
        fits = True
        for ln in lines:
            t, kw = _ar(ln)
            bbox = draw.textbbox((0, 0), t, font=font, stroke_width=stroke, **kw)
            if bbox[2] - bbox[0] > max_text_w:
                fits = False
                break
        if fits:
            break
        size = int(size * 0.94)
    font = get_font(size, bold=True)
    line_h = int(size * 1.18)
    y = height - line_h * len(lines) - int(height * 0.035)
    # شريط تعتيم خلف النص
    draw.rectangle([(0, y - int(height * 0.02)), (width, height)],
                   fill=(0, 0, 0, 110))
    for li, ln in enumerate(lines):
        color = BRAND["white"] if li == 0 else (255, 190, 0)
        t, kw = _ar(ln)
        bbox = draw.textbbox((0, 0), t, font=font,
                             stroke_width=max(4, size // 14), **kw)
        x = width / 2 - (bbox[0] + bbox[2]) / 2
        # ضمان الهامش: النص ما يلمسش الحواف أبداً
        x = min(max(x, width * 0.04 - bbox[0]), width * 0.96 - bbox[2])
        draw.text((x, y - bbox[1]), t, font=font, fill=color + (255,),
                  stroke_width=max(4, size // 14), stroke_fill=(0, 0, 0, 255), **kw)
        y += line_h

    img.convert("RGB").save(out_path)
    return out_path


# =====================================================================
#  محرك الفيديو المتحرك — كل إطار يُرسم بالكود (بدون أي صورة خارجية)
#  خلفية كحلية حية + كروت تنزلق + نص يظهر سطراً سطراً + تايم لاين ذهبي
#  + عدّاد + انتقالات بشريط ضوئي. مناسب لـ 16:9 و 9:16.
# =====================================================================
import math
import random
import numpy as np


def _ease_out(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def _ease_in(x):
    x = min(max(x, 0.0), 1.0)
    return x ** 3


def _ease_back(x):
    x = min(max(x, 0.0), 1.0)
    c1, c3 = 1.2, 2.2
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _lut(f):
    f = min(max(f, 0.0), 1.0)
    return [int(i * f) for i in range(256)]


class _Layer:
    """طبقة RGBA جاهزة للّصق بشفافية متغيرة"""
    def __init__(self, rgba):
        self.w, self.h = rgba.size
        self.rgb = rgba.convert("RGB")
        self.alpha = rgba.getchannel("A")

    def put(self, frame, x, y, opacity=1.0):
        if opacity <= 0.01:
            return
        a = self.alpha if opacity >= 0.99 else self.alpha.point(_lut(opacity))
        frame.paste(self.rgb, (int(x), int(y)), a)


def _text_layer(text, font, fill, pad=14, shadow=True):
    tmp = PIL.Image.new("RGBA", (8, 8))
    d = ImageDraw.Draw(tmp)
    tw, th = text_size(d, text, font)
    w, h = tw + pad * 2 + 6, th + pad * 2 + 6
    img = PIL.Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if shadow:
        draw_anchored(d, (w / 2 + 3, pad + 3), text, font, (0, 0, 0, 170), anchor="ma")
    draw_anchored(d, (w / 2, pad), text, font, fill + (255,), anchor="ma")
    return _Layer(img)


def _word_layer(text, font, fill, active=False, accent=None):
    """طبقة كلمة واحدة؛ النسخة النشطة (كاريوكي) بخلفية مميزة ونص ذهبي"""
    pad = max(8, font.size // 5)
    tmp = PIL.Image.new("RGBA", (8, 8))
    tw, th = text_size(ImageDraw.Draw(tmp), text, font)
    w, h = tw + pad * 2 + 6, th + pad * 2 + 6
    img = PIL.Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if active:
        _rr(d, [(1, 1), (w - 2, h - 2)], radius=h // 2,
                            fill=(accent or BRAND["gold"]) + (235,))
        draw_anchored(d, (w / 2, pad), text, font, (10, 18, 34), anchor="ma")
    else:
        draw_anchored(d, (w / 2 + 3, pad + 3), text, font, (0, 0, 0, 170), anchor="ma")
        draw_anchored(d, (w / 2, pad), text, font, fill + (255,), anchor="ma")
    return _Layer(img)


def _glow_sprite(size, color, strength):
    yy, xx = np.mgrid[0:size, 0:size]
    r = np.sqrt((xx - size / 2) ** 2 + (yy - size / 2) ** 2) / (size / 2)
    a = np.clip(1 - r, 0, 1) ** 2 * strength
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = color
    rgba[..., 3] = (a * 255).astype(np.uint8)
    return _Layer(PIL.Image.fromarray(rgba, "RGBA"))


def _stock_frames(path, w, h, fps=10):
    """استخراج إطارات مقطع مرخص مقصوصة على مقاس الإطار (ffmpeg) مع كاش على القرص.
    يرجع قائمة صور PIL أو [] عند أي فشل."""
    try:
        import hashlib, subprocess
        key = hashlib.md5(f"{path}|{w}x{h}".encode()).hexdigest()[:12]
        fdir = os.path.join("assets", "stock", f"frames-{key}")
        os.makedirs(fdir, exist_ok=True)
        existing = sorted(f for f in os.listdir(fdir) if f.endswith(".jpg"))
        if len(existing) < 10:
            vf = (f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,"
                  f"crop={w}:{h}")
            r = subprocess.run(["ffmpeg", "-y", "-i", path, "-vf", vf,
                                "-q:v", "5", os.path.join(fdir, "f%03d.jpg")],
                               capture_output=True, timeout=120)
            if r.returncode != 0:
                return []
            existing = sorted(f for f in os.listdir(fdir) if f.endswith(".jpg"))
        return [PIL.Image.open(os.path.join(fdir, f)).convert("RGB")
                for f in existing[:80]]
    except Exception:
        return []


class AnimatedScene:
    """يبني فيديو كامل: (مقدمة) + شرائح متحركة + (خاتمة) كدالة زمن → إطار"""

    def __init__(self, slide_texts, durations, width, height, is_shorts,
                 title="", kicker="", date_str="", intro=0.0, outro=0.0, visuals=None, hero_image=None, hero_images=None,
                 stock_clips=None, word_timings=None):
        # word_timings اختياري: قائمة لكل شريحة من (بداية, نهاية) بالثواني
        # نسبة لبداية الشريحة لكل كلمة — لما تتوفر (عينة edge-tts) الكابشن
        # بيبقى متزامن حرفياً، ومن غيرها بنوزع بأوزان النطق داخل الشريحة
        self.word_timings = word_timings
        ensure_fonts()
        import visuals as _vz
        self._vz = _vz
        self.vdata = visuals or {}
        self.plan = _vz.plan_scenes(len(slide_texts), self.vdata, title, is_shorts)
        if hero_image or hero_images:   # صور البطل تحل محل المشاهد العامة، ومشاهد البيانات تفضل
            self.plan = [k if (k in ('match', 'stats', 'player')
                               or (len(slide_texts) >= 7 and i % 6 == 5 and i < len(slide_texts) - 1)) else 'card'
                         for i, k in enumerate(self.plan)]  # مشهد فيكتور كل ٦ شرائح بس، والصور هي الأساس
        self.W, self.H = width, height
        self.is_shorts = is_shorts
        self.title, self.kicker, self.date_str = title, kicker, date_str
        self.intro, self.outro = intro, outro
        self.texts = list(slide_texts)
        self.n = len(self.texts)
        self.durs = list(durations)
        self.starts = []
        t = intro
        for d in self.durs:
            self.starts.append(t)
            t += d
        self.content_end = t
        self.total = t + outro
        self.rng = random.Random(7)
        base = _bg_navy(width, height)
        # تدرج رأسي خفيف يعطي عمق
        arr = np.asarray(base).astype(np.float32)
        grad = np.linspace(1.12, 0.78, height, dtype=np.float32)[:, None, None]
        self.bg = PIL.Image.fromarray(np.clip(arr * grad, 0, 255).astype(np.uint8))
        s = int(max(width, height) * 0.75)
        self.glow_gold = _glow_sprite(s, BRAND["gold"], 0.20)
        self.glow_blue = _glow_sprite(s, (40, 90, 170), 0.32)
        self._build_stripes()
        self.particles = [(self.rng.random(), self.rng.random(),
                           self.rng.uniform(0.02, 0.07), self.rng.uniform(2, 5),
                           self.rng.random() * 6.28) for _ in range(26 if not is_shorts else 20)]
        self.hero_images = list(hero_images or ([hero_image] if hero_image else []))
        self.stock_clips = list(stock_clips or [])
        self._stock_cache = {}
        self.hero_image = self.hero_images[0] if self.hero_images else None
        self._hero_cache = {}
        # استهلاك متسلسل للصور: صورة جديدة كل ٣-٤ ثواني تقريباً، بدون تكرار متتالٍ
        self._img_starts, _acc = [], 0
        for _d in self.durs:
            self._img_starts.append(_acc)
            _acc += max(1, int(round(_d / 3.5)))
        self.frame_c, self.accent = detect_accent(title, kicker, " ".join(slide_texts))
        self.chip = None
        self._cache = {}
        self.u = height / 1080.0 if not is_shorts else width / 1080.0

    def _build_stripes(self):
        W, H = self.W, self.H
        self.period = int(max(W, H) * 0.16)
        img = PIL.Image.new("RGBA", (W + self.period, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for x in range(-H, W + self.period, self.period):
            d.line([(x, H), (x + H * 0.6, 0)], fill=BRAND["gold"] + (22,), width=max(2, H // 400))
        self.stripes = _Layer(img)

    # ---------- مكونات ----------
    def _draw_background(self, frame, t):
        W, H = self.W, self.H
        a = t * 0.35
        self.glow_blue.put(frame, W * (0.2 + 0.15 * math.sin(a)) - self.glow_blue.w / 2,
                           H * (0.25 + 0.12 * math.cos(a * 1.3)) - self.glow_blue.h / 2)
        self.glow_gold.put(frame, W * (0.82 + 0.1 * math.cos(a * 0.9)) - self.glow_gold.w / 2,
                           H * (0.78 + 0.1 * math.sin(a * 1.1)) - self.glow_gold.h / 2)
        self.stripes.put(frame, -((t * 22) % self.period), 0, 1.0)
        d = ImageDraw.Draw(frame)
        for px, py, sp, r, ph in self.particles:
            y = (py - t * sp) % 1.0
            x = px + 0.015 * math.sin(t * 0.8 + ph)
            tw = 0.5 + 0.5 * math.sin(t * 2 + ph)
            rr = r * self.u * (0.8 + 0.4 * tw)
            c = int(90 + 120 * tw)
            d.ellipse([x * W - rr, y * H - rr, x * W + rr, y * H + rr],
                      fill=(min(255, c + 100), min(255, c + 60), 70))

    def _frame_chrome(self, frame, t):
        """شارة القناة + إطار ذهبي نابض"""
        W, H = self.W, self.H
        d = ImageDraw.Draw(frame)
        m = int(min(W, H) * 0.035)
        d.rectangle([(m, m), (W - m, H - m)], outline=self.frame_c,
                    width=max(3, H // 300))
        if self.chip is None:
            f = get_font(int(H * 0.030 if not self.is_shorts else W * 0.034), bold=True)
            tmp = PIL.Image.new("RGBA", (8, 8))
            cw, ch = text_size(ImageDraw.Draw(tmp), CHANNEL_NAME_AR, f)
            px, py = int(W * 0.014), int(H * 0.008)
            w, h = cw + px * 2 + 8, ch + py * 2 + 8
            img = PIL.Image.new("RGBA", (w, h), (0, 0, 0, 0))
            dd = ImageDraw.Draw(img)
            _rr(dd, [(1, 1), (w - 2, h - 2)], radius=h // 2,
                                 fill=BRAND["navy_dark"] + (255,), outline=BRAND["gold"],
                                 width=max(2, H // 450))
            draw_anchored(dd, (w - px - 4, py + 4), CHANNEL_NAME_AR, f, BRAND["gold"], anchor="ra")
            self.chip = _Layer(img)
        chip_x = W - int(W * 0.045) - self.chip.w   # واترمارك أعلى اليمين طول الفيديو
        self.chip.put(frame, chip_x, int(H * 0.045))

    def _timeline(self, frame, t):
        W, H = self.W, self.H
        d = ImageDraw.Draw(frame)
        if self.is_shorts:   # فوق واجهة شورتس/تيك توك وبعيداً عن أزرار اليمين
            y, x_r, x_l = int(H * 0.815), W * 0.76, W * 0.10
        else:
            y, x_r, x_l = int(H * 0.925), W * 0.88, W * 0.12
        lw = max(4, H // 200)
        _rr(d, [x_l, y - lw / 2, x_r, y + lw / 2], radius=lw / 2,
                            fill=(35, 55, 90))
        span = max(self.content_end - self.intro, 0.1)
        prog = min(max((t - self.intro) / span, 0), 1)
        xp = min(x_r - (x_r - x_l) * prog, x_r - 2)
        if x_r - xp >= 4:
            _rr(d, [xp, y - lw / 2, x_r, y + lw / 2],
                                radius=min(lw / 2, (x_r - xp) / 2), fill=self.accent)
        r0 = max(5, int(H * 0.0075))
        for i, st in enumerate(self.starts):
            fx = x_r - (x_r - x_l) * ((st - self.intro) / span)
            done = t >= st
            cur = st <= t < st + self.durs[i]
            r = r0 * (1.6 + 0.35 * math.sin(t * 6)) if cur else r0
            d.ellipse([fx - r, y - r, fx + r, y + r],
                      fill=self.accent if done else (35, 55, 90),
                      outline=BRAND["white"] if cur else self.accent, width=2)
        # العدّاد
        total = self.n
        idx = max(1, min(self.n, 1 + sum(1 for s in self.starts if s <= t) - 1)) if self.n else 1
        counter = f"{_to_arabic_digits(idx)} / {_to_arabic_digits(total)}"
        f = get_font(int(H * 0.026 if not self.is_shorts else W * 0.032), bold=True)
        cy_ = int(H * 0.052)
        draw_anchored(d, (int(W * 0.06), cy_), counter, f, BRAND["gray"], anchor="la")

    def _slide_layers(self, i):
        if i in self._cache:
            return self._cache[i]
        W, H = self.W, self.H
        text = self.texts[i]
        tmp = PIL.Image.new("RGBA", (8, 8))
        d = ImageDraw.Draw(tmp)
        card_w = int(W * (0.86 if not self.is_shorts else 0.88))
        card_h = int(H * (0.56 if not self.is_shorts else 0.50))
        kind = self.plan[i] if i < len(self.plan) else 'card'
        custom = kind != 'card' or bool(self.hero_images)  # مساحة لطبقة البطل
        if custom:   # كارت أصغر + مساحة للمشهد الرسومي
            if self.is_shorts:
                card_w, card_h = int(W * 0.88), int(H * 0.30)
            else:
                card_w, card_h = int(W * 0.50), int(H * 0.56)
        start = int((H if not self.is_shorts else W * 1.4) * 0.07)
        while True:
            font, lines = _fit_font(d, text, start, int(card_w * 0.84),
                                    5 if not self.is_shorts else 8, int(H * 0.026))
            lh = [text_size(d, ln, font)[1] + 34 for ln in lines]
            need = sum(lh) + int(font.size * 0.22) * (len(lines) - 1)
            if need <= card_h * 0.86 or start <= int(H * 0.028):
                break
            start = int(start * 0.9)
        # بطاقة زجاجية
        card = PIL.Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        _rr(cd, [(0, 0), (card_w - 1, card_h - 1)], radius=int(H * 0.025),
                             fill=(8, 22, 45, 215), outline=self.frame_c + (255,),
                             width=max(3, H // 330))
        bar_w = max(8, int(card_w * 0.012))
        side = i % 3
        _rr(cd, [(card_w - bar_w - 18, 22), (card_w - 18, card_h - 22)],
                             radius=bar_w // 2, fill=self.accent + (255,)) if side != 1 else \
            _rr(cd, [(18, 22), (18 + bar_w, card_h - 22)],
                                 radius=bar_w // 2, fill=self.accent + (255,))
        # طبقات كلمات (كاريوكي + تلوين كلمات مفتاحية/أرقام) — RTL من اليمين
        tmpd = ImageDraw.Draw(PIL.Image.new("RGBA", (8, 8)))
        space_w = max(8, text_size(tmpd, "كلمة كلمة", font)[0] -
                      2 * text_size(tmpd, "كلمة", font)[0])
        gap = int(font.size * 0.22)
        line_hs = [text_size(tmpd, ln, font)[1] + max(16, font.size // 2) for ln in lines]
        total_h = sum(line_hs) + gap * (len(lines) - 1)
        y = (card_h - total_h) // 2
        words_meta = []          # (طبقة, طبقة نشطة, x, y, رقم السطر, وزن التوقيت)
        for li, ln in enumerate(lines):
            ws = ln.split()
            widths = [text_size(tmpd, w, font)[0] for w in ws]
            line_w = sum(widths) + space_w * max(0, len(ws) - 1)
            cursor = card_w / 2 + line_w / 2     # الحافة اليمنى للسطر
            for w, ww in zip(ws, widths):
                base = _word_layer(w, font, _word_color(w, self.accent))
                act = _word_layer(w, font, BRAND["gold"], active=True, accent=self.accent)
                words_meta.append((base, act, cursor - ww - (base.w - ww) / 2, y, li,
                                   _spoken_word_weight(w)))
                cursor -= ww + space_w
            y += line_hs[li] + gap
        line_layers, positions = [], []
        ghost_font = get_font(int(H * (0.55 if not self.is_shorts else 0.30)), bold=True)
        ghost = _text_layer(_to_arabic_digits(i + 1), ghost_font, BRAND["gold"], shadow=False)
        ghost.alpha = ghost.alpha.point(_lut(0.07))
        kf = get_font(int(H * 0.034 if not self.is_shorts else W * 0.04), bold=True)
        kick = _text_layer(self.kicker, kf, self.accent, shadow=False) if self.kicker else None
        out = dict(kind=kind, card=_Layer(card), words=words_meta, ghost=ghost,
                   kick=kick, card_w=card_w, card_h=card_h)
        # حذف الشرائح القديمة لتوفير الذاكرة
        for k in [k for k in self._cache if isinstance(k, int) and k < i - 1]:
            del self._cache[k]
        self._cache[i] = out
        return out

    _FOCALS = [(0.5, 0.42), (0.28, 0.4), (0.72, 0.4), (0.5, 0.25), (0.38, 0.55), (0.62, 0.55)]

    def _hero(self, w, h, slide=0, zoom=1.0, img_idx=None):
        """صورة بطل الشريحة: تناوب متسلسل + قصّة مختلفة لكل صورة"""
        if not self.hero_images:
            return None
        idx = slide if img_idx is None else img_idx
        key = (idx, w, h, round(zoom, 2))
        if key not in self._hero_cache:
            src = self.hero_images[idx % len(self.hero_images)]
            focal = self._FOCALS[idx % len(self._FOCALS)]
            self._hero_cache[key] = _hero_layer(
                src, int(w * zoom), int(h * zoom), self.frame_c,
                radius=int(min(w, h) * 0.06), focal=focal)
        return self._hero_cache[key]

    def _draw_slide(self, frame, i, t):
        W, H = self.W, self.H
        lt = t - self.starts[i]
        dur = self.durs[i]
        self._cur_slide = i
        L = self._slide_layers(i)
        side = i % 3
        tin, tout = 0.65, 0.4
        pin = _ease_out(lt / tin)
        pout = _ease_in((lt - (dur - tout)) / tout)
        kind = L["kind"]
        cx = (W - L["card_w"]) / 2
        cy = H * (0.50 if not self.is_shorts else 0.47) - L["card_h"] / 2
        # تنوع التخطيط: 0 صورة جنب/فوق النص، 1 صورة خلفية كاملة، 2 صورة بالجهة المقابلة
        variant = (1, 0, 1, 3, 1, 2)[i % 6] if (kind == 'card' and (self.hero_images or self.stock_clips)) else -1
        if variant in (1, 3):
            pw, ph = W, H
        elif self.is_shorts:
            pw, ph = int(W * 0.88), int(H * 0.27)
        else:
            pw, ph = int(W * 0.36), int(H * 0.56)
        hero = self._hero(pw, ph, slide=i) if variant >= 0 else None
        if kind != 'card':
            if self.is_shorts:
                cy = H * 0.53
            else:
                cx = W * 0.44
        elif hero is not None:
            if self.is_shorts:
                cy = (H * 0.50 if variant == 0 else
                      H * 0.47 - L["card_h"] / 2 if variant in (1, 3) else H * 0.17)
            else:
                cx = (W * 0.44 if variant == 0 else
                      (W - L["card_w"]) / 2 if variant in (1, 3) else W * 0.05)
        travel = W * 0.35
        if side == 0:
            dx, dy = (1 - pin) * travel - pout * travel, 0
        elif side == 1:
            dx, dy = -(1 - pin) * travel + pout * travel, 0
        else:
            dx, dy = 0, (1 - _ease_back(lt / tin)) * H * 0.25 + pout * H * 0.15
        op = min(pin * 1.4, 1.0) * (1 - pout)
        stock_bg = None
        if variant == 1 and self.stock_clips and i % 2 == 1:
            clip = self.stock_clips[(i // 2) % len(self.stock_clips)]
            if clip not in self._stock_cache:
                self._stock_cache[clip] = _stock_frames(clip, W, H)
            frames = self._stock_cache[clip]
            if frames:
                stock_bg = frames[int(lt * 10) % len(frames)]
        if stock_bg is not None:
            frame.paste(stock_bg, (0, 0))
            d = ImageDraw.Draw(frame, "RGBA")
            d.rectangle([(0, 0), (W, H)], fill=(5, 13, 28, int(150 * op)))
        elif hero is not None:
            if variant in (1, 3):
                px, py = 0, 0
            elif self.is_shorts:
                px = (W - pw) / 2
                py = H * 0.15 if variant == 0 else H * 0.53
            else:
                px = W * 0.06 if variant == 0 else W * 0.58
                py = H * 0.50 - ph / 2
            # تبديل الصورة كل ٣-٤ ثواني داخل الشريحة مع مزج ناعم
            seg = max(1, int(round(dur / 3.5)))
            seg_len = dur / seg
            cur_seg = min(seg - 1, int(lt / seg_len)) if seg_len > 0 else 0
            base_idx = self._img_starts[i] if i < len(self._img_starts) else i
            draws = [(base_idx + cur_seg, 1.0)]
            fade_t = lt - cur_seg * seg_len
            if cur_seg > 0 and fade_t < 0.45:
                draws = [(base_idx + cur_seg - 1, 1.0),
                         (base_idx + cur_seg, fade_t / 0.45)]
            for img_idx, img_op in draws:
                phase = min(max((lt - cur_seg * seg_len) / max(seg_len, 0.1), 0.0), 1.0)
                mode = img_idx % 4   # بان يمين/شمال، زووم داخل، زووم خارج بالتناوب
                pan = (phase - 0.5) * pw * 0.045 * (1 if mode == 0 else -1 if mode == 1 else 0)
                hlayer = self._hero(pw, ph, slide=i, img_idx=img_idx)
                if hlayer is None:
                    continue
                hlayer.put(frame, px - (hlayer.w - pw) / 2 + pan,
                           py - (hlayer.h - ph) / 2, op * img_op)
                if mode in (2, 3):
                    zh = self._hero(pw, ph, slide=i, zoom=1.14, img_idx=img_idx)
                    if zh is not None:
                        zo = (phase if mode == 2 else 1 - phase) * op * img_op
                        zh.put(frame, px - (zh.w - pw) / 2, py - (zh.h - ph) / 2, zo)
            if variant in (1, 3):   # تعتيم الخلفية الكاملة عشان النص يقرأ
                d = ImageDraw.Draw(frame, "RGBA")
                d.rectangle([(0, 0), (W, H)], fill=(5, 13, 28, int(165 * op)))
            if variant == 3:
                self._draw_article_card(frame, i, op)
        # رقم شبحي كبير خلف الكارت
        gx = W * (0.5 if self.is_shorts else 0.14) - L["ghost"].w / 2 + (1 - pin) * 80 - pout * 80
        L["ghost"].put(frame, gx, H * 0.5 - L["ghost"].h / 2, op)
        L["card"].put(frame, cx + dx, cy + dy, op)
        # كابشن حركي كلمة كلمة: توقيتات حقيقية لو متوفرة، وإلا توزيع
        # بأوزان زمن النطق على مدة الشريحة كاملة (من غير ضغط أول/آخر الشريحة)
        words = L["words"]
        active_idx = len(words) - 1
        timings = None
        if self.word_timings and i < len(self.word_timings):
            timings = self.word_timings[i]
        if timings and len(timings) == len(words):
            active_idx = 0
            for wi, (ws, _we) in enumerate(timings):
                if lt >= ws:
                    active_idx = wi
        else:
            total_w = sum(m[5] for m in words) or 1
            prog = min(max(lt / max(dur, 0.1), 0.0), 0.999)
            acc = 0.0
            for wi, m in enumerate(words):
                acc += m[5] / total_w
                if prog < acc:
                    active_idx = wi
                    break
        for wi, (base, act, lx, ly, li, _w) in enumerate(words):
            lp = _ease_out((lt - 0.25 - 0.14 * li) / 0.5)
            lo = lp * (1 - pout)
            layer = act if wi == active_idx else base
            layer.put(frame, cx + dx + lx, cy + dy + ly + (1 - lp) * H * 0.04, lo)
        # كابشن محروق أسفل الشاشة على شريط أسود شبه شفاف + كلمة ضخمة صفراء
        self._draw_caption(frame, words, active_idx, lt, op)
        if kind != 'card':
            if self.is_shorts:
                pw, ph = int(W * 0.88), int(H * 0.27)
                px, py = (W - pw) / 2, H * 0.15
            else:
                pw, ph = int(W * 0.36), int(H * 0.56)
                px, py = W * 0.06, H * 0.50 - ph / 2
            panel = self._vz.render_panel(kind, self.vdata, (pw, ph), min(lt / 1.2, 1.0), t)
            pl = _Layer(panel)
            off = (1 - pin) * (-W * 0.25 if not self.is_shorts else -H * 0.1) - pout * (-W * 0.15 if not self.is_shorts else -H * 0.05)
            if self.is_shorts:
                pl.put(frame, px, py + off, op)
            else:
                pl.put(frame, px + off, py, op)
        # كيكر + خط ذهبي يتمدد
        if L["kick"] is not None:
            ky = cy - L["kick"].h - H * 0.035
            kcx = cx + L["card_w"] / 2
            L["kick"].put(frame, kcx - L["kick"].w / 2, ky, op)
            d = ImageDraw.Draw(frame)
            wl = (W * 0.16) * _ease_out((lt - 0.2) / 0.6) * (1 - pout)
            d.rectangle([kcx - wl, ky + L["kick"].h + 2, kcx + wl,
                         ky + L["kick"].h + 2 + max(3, H // 330)], fill=self.accent)
        # شريط الانتقال الضوئي عند بداية كل شريحة
        if i > 0 and lt < 0.55:
            sx = W * (1.15 - 1.3 * (lt / 0.55))
            band = PIL.Image.new("RGB", (int(W * 0.10), H), BRAND["gold"])
            mask = PIL.Image.linear_gradient("L").rotate(90).resize((band.width, H))
            mask = mask.point(lambda v: int((255 - abs(v - 127) * 2) * 0.35))
            frame.paste(band, (int(sx), 0), mask)

    def _draw_article_card(self, frame, i, op):
        """بطاقة عنوان مقال بيضاء فوق الصورة الضبابية مع تظليل أصفر على العبارة المهمة"""
        if op <= 0.05:
            return
        W, H = self.W, self.H
        headline = (self.title or self.kicker or "").strip()
        if not headline:
            return
        words = headline.split()
        phrase = " ".join(words[:6])
        d = ImageDraw.Draw(frame, "RGBA")
        cw = int(W * 0.88)
        f = get_font(int(W * (0.052 if self.is_shorts else 0.030)), bold=True)
        while f.size > 14 and text_size(d, phrase, f)[0] > cw * 0.9:
            f = get_font(int(f.size * 0.92), bold=True)
        tw, th = text_size(d, phrase, f)
        ch = int(th * 2.4)
        x0, y0 = (W - cw) / 2, H * (0.10 if self.is_shorts else 0.08)
        _rr(d, [(x0, y0), (x0 + cw, y0 + ch)], radius=int(H * 0.02),
            fill=(250, 250, 247, int(242 * op)))
        # تظليل أصفر خلف العبارة المهمة (قلم تحديد)
        hx1 = x0 + cw * 0.95
        _rr(d, [(hx1 - tw - 14, y0 + ch * 0.16), (hx1, y0 + ch * 0.16 + th * 1.25)],
            radius=int(th * 0.18), fill=(255, 224, 0, int(215 * op)))
        draw_anchored(d, (hx1 - 7, y0 + ch * 0.16 + th * 0.08), phrase, f,
                      (18, 20, 26), anchor="ra")
        src = self.kicker or CHANNEL_NAME_AR
        sf = get_font(int(W * (0.034 if self.is_shorts else 0.020)), bold=True)
        draw_anchored(d, (hx1 - 7, y0 + ch * 0.80), src, sf,
                      (150, 30, 40), anchor="ra")

    def _draw_caption(self, frame, words, active_idx, lt, op):
        if not words or op <= 0.05:
            return
        W, H = self.W, self.H
        line = words[active_idx][4]
        line_words = [(idx, m) for idx, m in enumerate(words) if m[4] == line]
        # نص السطر الحالي من طبقات الكلمات غير متاح كنص؛ نعيد بناءه من الشريحة
        d = ImageDraw.Draw(frame, "RGBA")
        bar_h = int(H * (0.075 if self.is_shorts else 0.085))
        bar_y = int(H * (0.865 if self.is_shorts else 0.845))
        d.rectangle([(0, bar_y), (W, bar_y + bar_h)], fill=(0, 0, 0, int(165 * op)))
        d.rectangle([(0, bar_y), (W, bar_y + max(3, H // 360))],
                    fill=self.accent + (int(255 * op),))
        # الكلمات مرسومة من طبقاتها الجاهزة مصغرة داخل الشريط
        scale = (bar_h * 0.92) / max(m[0].h for _i, m in line_words)
        total_w = sum(m[0].w * scale for _i, m in line_words)
        if total_w > W * 0.94:
            scale *= (W * 0.94) / total_w
            total_w = W * 0.94
        x = (W + total_w) / 2     # RTL: البداية من اليمين
        for idx, m in line_words:
            layer = m[1] if idx == active_idx else m[0]
            nw, nh = int(layer.w * scale), int(layer.h * scale)
            if nw < 4 or nh < 4:
                continue
            img = layer.rgb.resize((nw, nh), PIL.Image.LANCZOS)
            alpha = layer.alpha.resize((nw, nh), PIL.Image.LANCZOS)
            if op < 0.99:
                alpha = alpha.point(_lut(op))
            frame.paste(img, (int(x - nw), bar_y + (bar_h - nh) // 2), alpha)
            x -= nw
        # كلمة/رقم ضخم أصفر بحد أسود عند الكلمات الساخنة
        cur = words[active_idx]
        # نستدل على السخونة من لون الطبقة النشطة عبر إعادة فحص نص الشريحة
        text_words = self.texts[self._cur_slide].split() if hasattr(self, "_cur_slide") else []
        if active_idx < len(text_words):
            wtxt = text_words[active_idx].strip("،,.!؟?")
            if _word_color(wtxt, self.accent) in (FIRE, BRAND["gold"]):
                f = get_font(int(W * (0.13 if self.is_shorts else 0.075)), bold=True)
                draw_anchored(d, (W / 2 + 4, H * 0.13 + 4), wtxt, f,
                              (0, 0, 0, int(230 * op)), anchor="ma")
                draw_anchored(d, (W / 2, H * 0.13), wtxt, f,
                              (255, 210, 0, int(255 * op)), anchor="ma")

    def _draw_intro(self, frame, t):
        W, H = self.W, self.H
        if self.intro > 0:
            t = t * (3.0 / self.intro)   # نفس إيقاع الحركة داخل مقدمة أقصر
        hero = self._hero(int(W * 0.34), int(H * 0.62))
        if hero is not None:
            hero.put(frame, W * 0.05 - (hero.w - W * 0.34) / 2,
                     H * 0.19 - (hero.h - H * 0.62) / 2, min(t / 0.6, 1.0))
        c = self._cache.get("intro")
        if c is None:
            d = ImageDraw.Draw(PIL.Image.new("RGBA", (8, 8)))
            hf = get_font(int(H * 0.075), bold=True)
            head = _text_layer(CHANNEL_NAME_AR, hf, BRAND["gold"])
            ef = get_font(int(H * 0.026), bold=False)
            en = _text_layer(CHANNEL_NAME_EN, ef, BRAND["gray"], shadow=False)
            font, lines = _fit_font(d, self.title, int(H * 0.085), int(W * 0.82), 3, int(H * 0.036))
            tl = [_text_layer(ln, font, BRAND["white"]) for ln in lines]
            df = get_font(int(H * 0.03), bold=False)
            date = _text_layer(self.date_str, df, BRAND["gold"], shadow=False) if self.date_str else None
            c = self._cache["intro"] = (head, en, tl, date)
        head, en, tl, date = c
        s = _ease_back(t / 0.7)
        head.put(frame, (W - head.w) / 2, H * 0.11 + (1 - s) * -H * 0.08, min(t / 0.5, 1))
        en.put(frame, (W - en.w) / 2, H * 0.11 + head.h + 4, min(max(t - 0.3, 0) / 0.5, 1))
        d = ImageDraw.Draw(frame)
        ly = H * 0.30
        wl = W * 0.17 * _ease_out((t - 0.3) / 0.8)
        d.rectangle([W / 2 - wl, ly, W / 2 + wl, ly + max(3, H // 300)], fill=BRAND["gold"])
        total_h = sum(l.h for l in tl)
        y = H * 0.38 + (H * 0.38 - total_h) / 2
        for k, l in enumerate(tl):
            p = _ease_out((t - 0.6 - 0.25 * k) / 0.6)
            l.put(frame, (W - l.w) / 2 + (1 - p) * W * 0.12, y, p)
            y += l.h
        if date is not None:
            date.put(frame, (W - date.w) / 2, H * 0.86, min(max(t - 1.4, 0) / 0.6, 1))

    def _draw_outro(self, frame, t):
        W, H = self.W, self.H
        c = self._cache.get("outro")
        if c is None:
            f1 = get_font(int(H * 0.085), bold=True)
            f2 = get_font(int(H * 0.042), bold=False)
            c = self._cache["outro"] = (
                _text_layer("اشترك في القناة", f1, BRAND["gold"]),
                _text_layer("وفعل الجرس عشان يوصلك كل جديد أول بأول", f2, BRAND["white"]),
                _text_layer(CHANNEL_NAME_AR, get_font(int(H * 0.05), bold=True), BRAND["gold"]))
        a, b, ch = c
        p1 = _ease_back(t / 0.7)
        a.put(frame, (W - a.w) / 2, H * 0.30 + (1 - p1) * H * 0.12, min(t / 0.4, 1))
        b.put(frame, (W - b.w) / 2, H * 0.30 + a.h + H * 0.03, min(max(t - 0.4, 0) / 0.6, 1))
        pulse = 1 + 0.04 * math.sin(t * 5)
        d = ImageDraw.Draw(frame)
        cx, cy = W / 2, H * 0.72
        rw, rh = ch.w * 0.62 * pulse, ch.h * 0.75 * pulse
        _rr(d, [cx - rw, cy - rh, cx + rw, cy + rh], radius=int(rh),
                            outline=BRAND["gold"], width=max(3, H // 350))
        ch.put(frame, cx - ch.w / 2, cy - ch.h / 2, min(max(t - 0.7, 0) / 0.5, 1))

    def _draw_hook(self, frame, lt):
        """هوك أول إطار للشورت: عنوان مختصر عملاق يتراكب على أول شريحة (~ثانية)"""
        W, H = self.W, self.H
        c = self._cache.get("hook")
        if c is None:
            stop = {"في", "من", "إلى", "على", "عن", "أن", "ما", "لا", "بعد", "قبل", "مع"}
            ws = [w for w in self.title.replace(":", " ").split()
                  if w.strip("،,.!؟?") not in stop][:5]
            lines = [" ".join(ws[:2]), " ".join(ws[2:4]), " ".join(ws[4:5])]
            lines = [ln for ln in lines if ln]
            d = ImageDraw.Draw(PIL.Image.new("RGBA", (8, 8)))
            font, _ = _fit_font(d, max(lines, key=len), int(W * 0.16), int(W * 0.88), 1,
                                int(W * 0.07))
            layers = []
            for ln in lines:
                parts = [(w, _word_color(w, self.accent)) for w in ln.split()]
                layers.append((parts, font))
            c = self._cache["hook"] = layers
        fade = min(lt / 0.18, 1.0) * (1 - _ease_in((lt - 0.8) / 0.25))
        if fade <= 0.01:
            return
        hero = self._hero(W, int(H * 0.62), slide=0)
        if hero is not None:   # صورة الهوك أعلى الشورت خلف العنوان
            hero.put(frame, -(hero.w - W) / 2, H * 0.06 - (hero.h - H * 0.62) / 2, fade)
        d = ImageDraw.Draw(frame, "RGBA")
        d.rectangle([(0, 0), (W, H)], fill=(4, 10, 22, int(150 * fade)))
        total_h = sum(font.size * 1.25 for _p, font in c)
        y = H * 0.30 - total_h / 2 + (1 - _ease_back(lt / 0.45)) * H * 0.05
        tmpd = ImageDraw.Draw(PIL.Image.new("RGBA", (8, 8)))
        for parts, font in c:
            widths = [text_size(tmpd, w, font)[0] for w, _ in parts]
            line_w = sum(widths) + int(font.size * 0.3) * max(0, len(parts) - 1)
            x = W / 2 + line_w / 2
            for (w, color), ww in zip(parts, widths):
                if color == BRAND["white"]:
                    color = BRAND["white"]
                draw_anchored(d, (x + 4, y + 4), w, font, (0, 0, 0, int(220 * fade)), anchor="ra")
                draw_anchored(d, (x, y), w, font, color + (int(255 * fade),), anchor="ra")
                x -= ww + int(font.size * 0.3)
            y += font.size * 1.25

    # ---------- الإطار ----------
    def frame_at(self, t):
        t = min(max(t, 0.0), self.total - 1e-3)
        frame = self.bg.copy()
        self._draw_background(frame, t)
        if t < self.intro:
            self._draw_intro(frame, t)
        elif t >= self.content_end:
            self._draw_outro(frame, t - self.content_end)
        else:
            i = max(k for k, s in enumerate(self.starts) if s <= t)
            self._draw_slide(frame, i, t)
            self._timeline(frame, t)
            if self.is_shorts and self.title and t - self.intro < 1.05:
                self._draw_hook(frame, t - self.intro)
        self._frame_chrome(frame, t)
        return np.asarray(frame)


def build_animated_clip(slide_texts, durations, width, height, is_shorts,
                        title="", kicker="", date_str="", intro=0.0, outro=0.0, visuals=None, hero_image=None, hero_images=None,
                        stock_clips=None, word_timings=None):
    """يرجع (VideoClip, المدة الكلية)"""
    from moviepy.editor import VideoClip
    scene = AnimatedScene(slide_texts, durations, width, height, is_shorts,
                          title=title, kicker=kicker, date_str=date_str,
                          intro=intro, outro=outro, visuals=visuals, hero_image=hero_image,
                          hero_images=hero_images, stock_clips=stock_clips,
                          word_timings=word_timings)
    return VideoClip(scene.frame_at, duration=scene.total), scene.total

# -*- coding: utf-8 -*-
"""
stock_clips.py — مقاطع ملاعب/جماهير مرخصة (Coverr) تُجلب وقت التشغيل
=====================================================================
- الترخيص: Coverr License — استخدام تجاري وتعديل مسموح، نسبة غير إلزامية،
  ممنوع إعادة بيع/رفع الملفات الخام أو استخدامها لتدريب نماذج AI.
  المصدر والترخيص لكل مقطع موثق في LICENSES.md.
- المقاطع لا تُخزّن في الريبو (حجم/ثنائي)؛ تُحمّل وقت التشغيل مع كاش محلي
  في assets/stock وتُقصّ لـ ٦ ثوانٍ 720p بدون صوت عبر ffmpeg لو متاح.
- أي فشل يرجع قائمة فاضية والرندر يرجع للصور/الفيكتور من غير ما يقع.
"""

import hashlib
import os
import subprocess

import requests

CACHE_DIR = os.path.join("assets", "stock")
CLIP_SECONDS = 6

# (slug على Coverr، وصف) — الرابط المباشر 720p من CDN الخاص بـ Coverr
STOCK_CLIPS = [
    ("coverr-cheering-soccer-fans-5833", "جماهير كرة قدم تحتفل"),
    ("coverr-soccer-field-4469", "ملعب كرة قدم"),
    ("coverr-soccer-match-with-a-view-4337", "مباراة كرة قدم من المدرجات"),
    ("coverr-goalkeeper-during-a-soccer-match-30", "حارس مرمى أثناء مباراة"),
    ("coverr-scoring-a-goal-in-a-soccer-match-8415", "تسجيل هدف في مباراة"),
    ("coverr-soccer-warm-up-4701", "إحماء لاعبي كرة قدم"),
    ("coverr-football-fans-sitting-on-and-standing-near-a-couch-1918", "جماهير تتابع مباراة"),
    ("coverr-frustrated-fans-watching-a-football-game-3584", "جماهير محبطة تتابع مباراة"),
]


def _url(slug):
    return f"https://cdn.coverr.co/videos/{slug}/720p.mp4"


def _trim(src, dst):
    """قصّ المقطع لـ ٦ ثوانٍ 720p بدون صوت وتقليل الحجم (ffmpeg)"""
    cmd = ["ffmpeg", "-y", "-i", src, "-t", str(CLIP_SECONDS), "-an",
           "-vf", "scale=-2:720", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "26", "-pix_fmt", "yuv420p", dst]
    r = subprocess.run(cmd, capture_output=True, timeout=120)
    return r.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 50_000


def get_stock_clips(seed_text="", count=2):
    """يرجع مسارات مقاطع جاهزة للرندر بالتناوب حسب بذرة (عنوان الخبر مثلًا).
    لا يكرر نفس المقطع ورا بعض، وأي فشل في مقطع يتخطاه."""
    if os.environ.get("STOCK_CLIPS", "1") == "0":
        return []
    os.makedirs(CACHE_DIR, exist_ok=True)
    start = int(hashlib.md5((seed_text or "mlok").encode("utf-8")).hexdigest(), 16)
    order = [STOCK_CLIPS[(start + i) % len(STOCK_CLIPS)] for i in range(len(STOCK_CLIPS))]
    out = []
    for slug, _desc in order:
        if len(out) >= count:
            break
        dst = os.path.join(CACHE_DIR, slug + ".mp4")
        if os.path.exists(dst) and os.path.getsize(dst) > 50_000:
            out.append(dst)
            continue
        raw = dst + ".raw.mp4"
        try:
            r = requests.get(_url(slug), timeout=60,
                             headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            if len(r.content) < 200_000:
                continue
            with open(raw, "wb") as f:
                f.write(r.content)
            if _trim(raw, dst):
                out.append(dst)
            elif os.path.exists(raw):
                os.replace(raw, dst)   # ffmpeg غير متاح: استخدم الأصلي
                out.append(dst)
        except Exception as e:
            print(f"🎞️ تعذر جلب مقطع مرخص {slug}: {e}")
        finally:
            if os.path.exists(raw):
                try:
                    os.remove(raw)
                except OSError:
                    pass
    if out:
        print(f"🎞️ مقاطع مرخصة جاهزة: {len(out)}")
    return out

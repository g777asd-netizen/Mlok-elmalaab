# -*- coding: utf-8 -*-
"""
cc_clips.py — بحث اختياري عن مقاطع Creative Commons فقط مرتبطة بالخبر
======================================================================
- فلتر ترخيص صريح في YouTube Data API: videoLicense=creativeCommon،
  ثم تحقق ثانٍ من status.license لكل فيديو قبل أي استخدام.
- لا تُستخدم أي لقطات مباريات/فيديوهات محمية؛ ترخيص غير مؤكد = رفض.
- عند الاستخدام تُضاف نسبة المصدر (عنوان الفيديو + القناة + الرابط) للوصف.
- مفتاح الإيقاف: CC_CLIPS=0. بدون YOUTUBE_API_KEY أو أي فشل يرجع None
  والرندر يكمل بالمقاطع المرخصة العامة وصور المصادر.
"""

import os
import subprocess

import requests

API = "https://www.googleapis.com/youtube/v3"


def _search_cc(query, api_key, max_results=5):
    r = requests.get(f"{API}/search", timeout=15, params={
        "part": "snippet", "q": query, "type": "video",
        "videoLicense": "creativeCommon",   # فلتر الترخيص الصريح
        "videoDuration": "short", "maxResults": max_results,
        "relevanceLanguage": "ar", "key": api_key})
    r.raise_for_status()
    return r.json().get("items", [])


def _verify_cc(video_ids, api_key):
    """تحقق ثانٍ: status.license لازم تكون creativeCommon فعليًا"""
    r = requests.get(f"{API}/videos", timeout=15, params={
        "part": "status,snippet,contentDetails",
        "id": ",".join(video_ids), "key": api_key})
    r.raise_for_status()
    out = []
    for it in r.json().get("items", []):
        if (it.get("status") or {}).get("license") == "creativeCommon":
            out.append(it)
    return out


def get_cc_clip(query, out_path="cc_clip.mp4"):
    """يرجع (مسار المقطع، سطر نسبة المصدر) أو (None, None). مقطع واحد كحد أقصى."""
    if os.environ.get("CC_CLIPS", "1") == "0":
        return None, None
    api_key = os.environ.get("YOUTUBE_API_KEY")
    if not api_key or not query:
        return None, None
    try:
        items = _search_cc(query, api_key)
        ids = [it["id"]["videoId"] for it in items if it.get("id", {}).get("videoId")]
        if not ids:
            return None, None
        verified = _verify_cc(ids, api_key)
        if not verified:
            print("🎞️ لا توجد مقاطع Creative Commons مؤكدة الترخيص لهذا الخبر")
            return None, None
        v = verified[0]
        vid = v["id"]
        title = (v.get("snippet") or {}).get("title", "")
        channel = (v.get("snippet") or {}).get("channelTitle", "")
        url = f"https://www.youtube.com/watch?v={vid}"
        # تحميل نسخة 720p قصيرة بدون صوت (المقطع مرخص CC صراحة)
        cmd = ["yt-dlp", "-f", "bestvideo[height<=720][ext=mp4]/best[height<=720]",
               "--download-sections", "*0-8", "--force-keyframes-at-cuts",
               "--no-playlist", "-o", out_path, url]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        if r.returncode != 0 or not os.path.exists(out_path) \
                or os.path.getsize(out_path) < 50_000:
            print("🎞️ تعذر تحميل مقطع Creative Commons — الرجوع للمقاطع المرخصة العامة")
            return None, None
        # إزالة الصوت وقصّ ٦ ثوانٍ
        trimmed = out_path.replace(".mp4", "_trim.mp4")
        r = subprocess.run(["ffmpeg", "-y", "-i", out_path, "-t", "6", "-an",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                            trimmed], capture_output=True, timeout=120)
        if r.returncode == 0 and os.path.exists(trimmed):
            os.replace(trimmed, out_path)
        attribution = f"مقطع مرخص Creative Commons: «{title}» — {channel} ({url})"
        print(f"🎞️ مقطع Creative Commons جاهز: {title[:60]}")
        return out_path, attribution
    except Exception as e:
        print(f"🎞️ بحث مقاطع Creative Commons فشل ({e}) — الرجوع للبدائل المرخصة")
        return None, None

# -*- coding: utf-8 -*-
"""
trending.py — رصد المواضيع الترندية في كرة القدم
==================================================
- يقرأ خلاصة Google Trends اللحظية (realtime RSS) لمصر أولاً ثم السعودية
- يفلتر المواضيع بالكلمات المفتاحية الكروية (تمرر من youtube_arabic)
- لكل موضوع ترندي يجلب المصادر الإخبارية المرتبطة به (عناوين + روابط)
- يجلب نص أفضل مقالين للسكريبت + صورة المقال الرئيسة (og:image) لطبقة البطل البصرية
- منع التكرار: مفتاح trend:<slug> وروابط المقالات تتسجل في history.json
"""

import re
import time
import unicodedata
import requests
import xml.etree.ElementTree as ET

TREND_FEEDS = [
    ("مصر", "https://trends.google.com/trending/rss?geo=EG"),
    ("السعودية", "https://trends.google.com/trending/rss?geo=SA"),
]

MAX_TREND_SECONDS = 150      # حد أقصى لمرحلة رصد الترند كاملة
MAX_ARTICLES_PER_TREND = 2   # أقصى عدد مقالات يُعتمد عليها لكل موضوع
MIN_ARTICLE_CHARS = 500

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

AR_DIACRITICS = re.compile(r'[ً-ْٰ]')


def trend_slug(title):
    """تطبيع عنوان الترند لمفتاح منع التكرار"""
    t = unicodedata.normalize('NFKD', title or '')
    t = AR_DIACRITICS.sub('', t)
    t = t.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ة', 'ه')
    t = re.sub(r'[^\w\s]', ' ', t, flags=re.UNICODE)
    t = re.sub(r'\s+', ' ', t).strip().lower()
    return t[:80]


TITLE_STOPWORDS = {
    "في", "من", "الى", "علي", "عن", "ما", "لا", "لم", "لن", "هو", "هي",
    "كان", "بعد", "قبل", "عند", "بين", "غير", "كل", "اي", "هذا", "هذه",
    "ذلك", "التي", "الذي", "مع", "او", "ان", "the", "a", "an", "of",
    "to", "in", "on", "for", "and", "vs",
}


def title_fingerprint(title):
    """بصمة عنوان مُطبّعة: كلمات مفتاحية مرتبة بعد تطبيع عربي بسيط وحذف كلمات الوقف"""
    pre = (title or "").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا") \
        .replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي").replace("ـ", "")
    def _stem(w):
        for pfx in ("بال", "فال", "لل", "ال"):
            if w.startswith(pfx) and len(w) > len(pfx) + 2:
                return w[len(pfx):]
        return w
    words = [_stem(w) for w in trend_slug(pre).split()
             if len(w) >= 3 and w not in TITLE_STOPWORDS]
    return "titlefp:" + " ".join(sorted(set(words)))


def is_duplicate_title(title, history_links):
    """نفس الخبر بصياغة مختلفة؟ مقارنة بصمة العنوان ببصمات history (تشابه جاكارد)"""
    words = set(title_fingerprint(title)[len("titlefp:"):].split())
    if not words:
        return False
    if len(words) < 3:
        return title_fingerprint(title) in history_links
    for entry in history_links:
        if not entry.startswith("titlefp:"):
            continue
        old = set(entry[len("titlefp:"):].split())
        if len(old) < 3:
            continue
        common = len(words & old)
        if common >= 3 and common / len(words | old) >= 0.6:
            return True
    return False


def _localname(tag):
    return tag.split('}')[-1]


def _parse_feed(xml_bytes):
    """تحليل خلاصة الترند: قائمة مواضيع مع مصادرها الإخبارية"""
    root = ET.fromstring(xml_bytes)
    trends = []
    for item in root.iter():
        if _localname(item.tag) != 'item':
            continue
        title = ''
        traffic = ''
        news_items = []
        for child in item:
            name = _localname(child.tag)
            if name == 'title':
                title = (child.text or '').strip()
            elif name == 'approx_traffic':
                traffic = (child.text or '').strip()
            elif name == 'news_item':
                news = {}
                for nc in child:
                    nname = _localname(nc.tag)
                    if nname == 'news_item_title':
                        news['title'] = (nc.text or '').strip()
                    elif nname == 'news_item_url':
                        news['url'] = (nc.text or '').strip()
                    elif nname == 'news_item_source':
                        news['source'] = (nc.text or '').strip()
                if news.get('title') and news.get('url'):
                    news_items.append(news)
        if title:
            trends.append({
                'topic': title,
                'traffic': traffic,
                'news': news_items,
            })
    return trends


def _matches(text, keywords, blacklist):
    low = (text or '').lower()
    for bl in blacklist:
        if bl.lower() in low:
            return False
    for kw in keywords:
        if kw.lower() in low:
            return True
    return False


def extract_og_image(soup, page_url):
    """صورة المقال الرئيسة الرسمية (og:image ثم twitter:image) كرابط مطلق"""
    from urllib.parse import urljoin
    for attrs in ({'property': 'og:image'}, {'name': 'twitter:image'},
                  {'property': 'twitter:image'}):
        tag = soup.find('meta', attrs=attrs)
        if tag and (tag.get('content') or '').strip():
            return urljoin(page_url, tag['content'].strip().replace('\\', '/'))
    return None


_IMG_SKIP = ('logo', 'icon', 'avatar', 'banner', 'sprite', 'placeholder',
             'default', 'socialshare', 'advert', '/ads/', 'tracking', 'pixel')


def extract_article_images(soup, page_url, limit=6):
    """صور المقال نفسه: الرئيسة (og:image) أولاً ثم صور المحتوى،
    مع استبعاد الشعارات/الأيقونات/الإعلانات قدر الإمكان"""
    from urllib.parse import urljoin
    out = []
    og = extract_og_image(soup, page_url)
    if og:
        out.append(og)
    for img in soup.find_all('img'):
        src = (img.get('data-src') or img.get('data-original') or
               img.get('src') or '').strip()
        if not src and img.get('srcset'):
            parts = [p.strip().split(' ')[0] for p in img['srcset'].split(',') if p.strip()]
            src = parts[-1] if parts else ''
        if not src or src.startswith('data:'):
            continue
        low = src.lower()
        if any(k in low for k in _IMG_SKIP):
            continue
        try:
            w = int(str(img.get('width') or 0).rstrip('px'))
            h = int(str(img.get('height') or 0).rstrip('px'))
            if (w and w < 400) or (h and h < 220):
                continue
        except ValueError:
            pass
        full = urljoin(page_url, src.replace('\\', '/'))
        if full not in out:
            out.append(full)
        if len(out) >= limit:
            break
    return out


def fetch_article(url):
    """جلب (نص المقال، رابط صورته الرئيسة og:image أو None)"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.content, 'html.parser')
        paragraphs = soup.find_all('p')
        text = " ".join(p.get_text().strip() for p in paragraphs if len(p.get_text().strip()) > 30)
        if len(text) < MIN_ARTICLE_CHARS:
            return None, None
        return text, extract_article_images(soup, url)
    except Exception:
        return None, None


def fetch_article_text(url):
    return fetch_article(url)[0]


def _try_trend_set(label, trends, history_links, keywords, blacklist, start):
    """يفحص قائمة ترندات من مصدر واحد ويرجع أول موضوع كروي جديد صالح"""
    for trend in trends:
        if time.time() - start > MAX_TREND_SECONDS:
            print("⏱️ انتهى الوقت المخصص لرصد الترند")
            return "timeout"

        topic = trend['topic']
        haystack = topic + " " + " ".join(n['title'] for n in trend['news'])
        # شرط مشدد: الكلمة الكروية لازم تكون في عنوان الترند نفسه،
        # مش بس في عنوان مقال مرتبط، وميكونش فيه كلمة محظورة في أي عنوان.
        if not _matches(topic, keywords, blacklist):
            continue
        if any(bl.lower() in haystack.lower() for bl in blacklist):
            continue
        if is_duplicate_title(topic, history_links):
            print(f"   ⏭️ خبر مكرر بصياغة مختلفة: {topic}")
            continue

        slug_key = "trend:" + trend_slug(topic)
        if slug_key in history_links:
            print(f"   ⏭️ موضوع مكرر (اتعمل عنه فيديو قبل كده): {topic}")
            continue

        print(f"🔥 موضوع كروي ترندي ({label}): {topic} ({trend['traffic']})")

        articles = []
        for news in trend['news']:
            if len(articles) >= MAX_ARTICLES_PER_TREND:
                break
            url = news['url']
            if 'news.google.com' in url:
                from sources_extra import resolve_news_url
                url = resolve_news_url(url)
                if not url:
                    continue
            if url in history_links:
                continue
            if is_duplicate_title(news['title'], history_links):
                continue
            text, image_urls = fetch_article(url)
            if text and any(text[:200] == a['text'][:200] for a in articles):
                continue
            if text:
                articles.append({
                    'title': news['title'],
                    'url': url,
                    'source': news.get('source') or 'مصدر إخباري',
                    'text': text,
                    'image_url': image_urls[0] if image_urls else None,
                    'image_urls': image_urls or [],
                })

        if not articles:
            print(f"   😔 لا توجد مقالات مصدر صالحة للموضوع: {topic}")
            continue

        return {
            'topic': topic,
            'traffic': trend['traffic'],
            'feed_label': label,
            'slug_key': slug_key,
            'articles': articles,
        }
    return None


def find_trending_topic(history_links, keywords, blacklist, get_service=None):
    """
    يرصد أول موضوع كروي ترندي غير مكرر مع مقالات مصدر كافية.
    المصادر بالترتيب: Google Trends (مصر ثم السعودية) ثم المصادر الإضافية
    (ترند يوتيوب الرسمي، Google News، Bing News).
    يرجع dict: topic, traffic, feed_label, slug_key, articles  أو None
    """
    start = time.time()

    for feed_label, feed_url in TREND_FEEDS:
        if time.time() - start > MAX_TREND_SECONDS:
            print("⏱️ انتهى الوقت المخصص لرصد الترند")
            return None
        try:
            print(f"📈 جاري رصد الترند من جوجل ({feed_label})...")
            resp = requests.get(feed_url, headers=HEADERS, timeout=15)
            trends = _parse_feed(resp.content)
            print(f"   📊 {len(trends)} موضوع ترندي")
        except Exception as e:
            print(f"⚠️ فشل جلب خلاصة الترند ({feed_label}): {e}")
            continue
        res = _try_trend_set("Google Trends " + feed_label, trends, history_links, keywords, blacklist, start)
        if res == "timeout":
            return None
        if res:
            return res

    try:
        from sources_extra import extra_trend_sets
        extra = extra_trend_sets(get_service)
    except Exception as e:
        print(f"⚠️ فشل تحميل المصادر الإضافية: {e}")
        extra = []
    for label, trends in extra:
        res = _try_trend_set(label, trends, history_links, keywords, blacklist, start)
        if res == "timeout":
            return None
        if res:
            return res

    print("😴 لا يوجد موضوع كروي ترندي جديد حالياً")
    return None


def _image_key(url):
    """مفتاح تقريبي لمنع تكرار نفس الصورة بأحجام/روابط مختلفة"""
    import os
    from urllib.parse import urlparse, unquote
    path = unquote(urlparse(url).path).lower()
    stem = os.path.splitext(os.path.basename(path))[0]
    stem = re.sub(r'[-_](xlarge|large|wide|thumb|medium|small|\d+x\d+).*$', '', stem)
    return stem[:48]


def collect_cross_source_images(title, existing_urls, limit=6, time_budget=45):
    """جمع صور نفس الخبر من مصادر أخرى تغطي نفس الموضوع (Google/Bing News).
    يرجع [(رابط الصورة، اسم المصدر)] فريدة، بحد زمني قصير، والفشل = قائمة فاضية."""
    import time as _time
    start = _time.time()
    seen = {_image_key(u) for u in (existing_urls or [])}
    out = []
    stop = {"في", "من", "إلى", "على", "عن", "أن", "ما", "لا", "بعد", "قبل", "مع",
            "هذا", "هذه", "التي", "الذي", "كان", "بين", "لدى", "عند", "ضد", "ملف"}
    words = [w.strip("،,.!؟?") for w in (title or "").split()
             if w.strip("،,.!؟?") not in stop]
    query = " ".join(words[:6])
    if not query:
        return out
    try:
        import sources_extra
        items = []
        try:
            items += sources_extra.google_news_rss(query, 'ar', 'EG', 3)
        except Exception:
            pass
        if _time.time() - start < time_budget:
            try:
                items += sources_extra.bing_news_rss(query)
            except Exception:
                pass
    except Exception:
        return out
    from bs4 import BeautifulSoup
    for it in items:
        if len(out) + len(existing_urls or []) >= limit:
            break
        if _time.time() - start > time_budget:
            break
        try:
            url = it.get('url') or ''
            if 'news.google.com' in url:
                url = sources_extra.resolve_news_url(url)
            if not url or not url.startswith('http'):
                continue
            resp = requests.get(url, headers=HEADERS, timeout=8)
            soup = BeautifulSoup(resp.content, 'html.parser')
            for img_url in extract_article_images(soup, url, limit=2):
                key = _image_key(img_url)
                if key in seen:
                    continue
                seen.add(key)
                out.append((img_url, it.get('source') or 'مصدر إخباري'))
                break   # صورة واحدة من كل مصدر للتنوع
        except Exception:
            continue
    return out

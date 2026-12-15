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

from topic_filter import is_service_topic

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
             'default', 'socialshare', 'advert', '/ads/', 'tracking', 'pixel',
             'favicon', 'watermark', 'sponsor', 'promo', 'thumbnail-default',
             'author', 'profile', 'emoji', 'sticker', 'button', 'arrow',
             'teamlogo', 'iosteams', 'tourlogo', 'staticimages', '/assets/',
             'livetv', 'appsection', 'socialimg', '.gif', '.svg')


def _srcset_best(srcset):
    """أكبر صورة في srcset حسب واصف العرض/الكثافة"""
    best, best_w = '', -1
    for part in (srcset or '').split(','):
        bits = part.strip().split()
        if not bits:
            continue
        w = 0
        if len(bits) > 1:
            m = re.match(r'(\d+(?:\.\d+)?)(w|x)$', bits[1])
            if m:
                w = float(m.group(1)) * (1000 if m.group(2) == 'x' else 1)
        if w >= best_w:
            best, best_w = bits[0], w
    return best


def extract_article_images(soup, page_url, limit=12):
    """صور المقال نفسه: الرئيسة (og:image) أولاً ثم كل صور المحتوى الصالحة،
    مع استبعاد الشعارات/الأيقونات/الإعلانات ومنع التكرار بمفتاح مُطبّع"""
    from urllib.parse import urljoin
    out, seen = [], set()

    def _add(raw):
        if not raw or raw.startswith('data:'):
            return
        low = raw.lower()
        if any(k in low for k in _IMG_SKIP):
            return
        full = urljoin(page_url, raw.replace('\\', '/'))
        # ترقية نسخ الصور الصغيرة المعروفة لنسخة أكبر لو النمط معروف
        for _a, _b in (('/medium/', '/verylarge/'), ('/thumb/', '/xlarge/'),
                       ('/wide/', '/xlarge/'), ('/small/', '/large/')):
            if _a in full:
                full = full.replace(_a, _b)
                break
        key = _image_key(full)
        if key and key not in seen:
            seen.add(key)
            out.append(full)

    _add(extract_og_image(soup, page_url))
    for tag in soup.find_all(['img', 'source']):
        if len(out) >= limit:
            break
        src = (_srcset_best(tag.get('data-srcset') or tag.get('srcset')) or
               tag.get('data-src') or tag.get('data-original') or
               tag.get('data-lazy-src') or tag.get('src') or '').strip()
        # استبعاد صور السايدبار/الأخبار المرتبطة/الهيدر والفوتر وشعارات png
        _ctx = ' '.join(' '.join((par.get('class') or [])) + ' ' + (par.name or '')
                        for par in tag.parents)
        if any(k in _ctx for k in ('latestArticle', 'related', 'sidebar',
                                   'matchesSlider', 'articleAuthor', 'header',
                                   'footer', 'nav', 'social', 'sponsor')):
            continue
        if (tag.get('alt') or '').strip().lower() in ('logo', 'socialimg'):
            continue
        if src.lower().split('?')[0].endswith('.png'):
            continue
        try:
            w = int(str(tag.get('width') or 0).rstrip('px'))
            h = int(str(tag.get('height') or 0).rstrip('px'))
            if (w and w < 400) or (h and h < 220):
                continue
        except ValueError:
            pass
        _add(src)
    return out[:limit]


_JUNK_CTX = ('related', 'sidebar', 'latest', 'most-read', 'mostread',
             'recommended', 'trending', 'newsletter', 'subscribe',
             'social', 'share', 'comment', 'advert', 'promo', 'sponsor',
             'breadcrumb', 'pagination', 'tags', 'author-box')


def article_paragraph_text(soup):
    """نص جسم المقال بس: فقرات المحتوى من غير حشو الصفحة (عناوين جانبية،
    أخبار مرتبطة/الأكثر قراءة، هيدر/فوتر/سايدبار) عشان الحشو ده ميدخلش
    نص السكربت. لو فيه حاوية مقال واضحة بنقتصر عليها."""
    root = (soup.find('article') or soup.find('main')
            or soup.find(attrs={'class': re.compile(
                r'article[-_]?(body|content|text)|post[-_]?(body|content)|entry[-_]?content', re.I)})
            or soup)
    parts = []
    for p in root.find_all('p'):
        skip = False
        for par in p.parents:
            if par.name in ('aside', 'nav', 'footer', 'header', 'form'):
                skip = True
                break
            ctx = ' '.join((par.get('class') or []) + [par.get('id') or '']).lower()
            if any(k in ctx for k in _JUNK_CTX):
                skip = True
                break
        if skip:
            continue
        t = p.get_text().strip()
        # عناوين جانبية قصيرة/روابط «اقرأ أيضاً» مش فقرات خبر
        if len(t) <= 30 or t.startswith(('اقرأ أيضاً', 'اقرأ أيضا', 'شاهد أيضاً',
                                          'شاهد أيضا', 'طالع أيضاً', 'طالع أيضا')):
            continue
        parts.append(t)
    return " ".join(parts)


def fetch_article(url):
    """جلب (نص المقال، رابط صورته الرئيسة og:image أو None)"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.content, 'html.parser')
        text = article_paragraph_text(soup)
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
        # موضوع خدمي (قنوات ناقلة/مشاهدة/تردد/موعد بس) مش خبر كورة: يترفض
        # حتى لو فيه اسم منتخب/نادي، وده اللي عدّى «طريقة مشاهدة مصر ومالاوي»
        _svc, _why = is_service_topic(topic)
        if _svc:
            print(f"   ⏭️ موضوع خدمي مرفوض: {topic} ({_why})")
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
            # مقال خدمي أو ملوش علاقة بموضوع الترند (عناوين جانبية) ميدخلش
            _svc, _why = is_service_topic(news['title'])
            if _svc:
                print(f"   ⏭️ مقال خدمي مرفوض: {news['title'][:60]} ({_why})")
                continue
            _topic_words = {w for w in trend_slug(topic).split()
                            if len(w) >= 3 and w not in TITLE_STOPWORDS}
            _news_words = set(trend_slug(news['title']).split())
            if _topic_words and not (_topic_words & _news_words):
                print(f"   ⏭️ مقال ملوش علاقة بالترند: {news['title'][:60]}")
                continue
            text, image_urls = fetch_article(url)
            if text:
                _svc, _why = is_service_topic(news['title'], text)
                if _svc:
                    print(f"   ⏭️ محتوى خدمي مرفوض: {news['title'][:60]} ({_why})")
                    continue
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


def collect_cross_source_images(title, existing_urls, limit=15, time_budget=90):
    """جمع صور نفس الخبر من مصادر أخرى تغطي نفس الموضوع (Google/Bing News)
    بصيغ بحث متعددة للعنوان وأسماء الأندية، بهدف 12-15 صورة فريدة.
    يرجع [(رابط الصورة، اسم المصدر)]، بحد زمني، والفشل = قائمة فاضية."""
    import time as _time
    from urllib.parse import urlparse
    start = _time.time()
    existing_urls = list(existing_urls or [])
    seen = {_image_key(u) for u in existing_urls}
    out = []
    stop = {"في", "من", "إلى", "على", "عن", "أن", "ما", "لا", "بعد", "قبل", "مع",
            "هذا", "هذه", "التي", "الذي", "كان", "بين", "لدى", "عند", "ضد", "ملف"}
    words = [w.strip("،,.!؟?") for w in (title or "").split()
             if w.strip("،,.!؟?") not in stop]
    if not words:
        return out
    clubs = ("الأهلي", "الزمالك", "بيراميدز", "منتخب مصر", "ريال مدريد", "برشلونة",
             "ليفربول", "مانشستر سيتي", "الهلال", "النصر", "الاتحاد", "الأهلي السعودي")
    found_clubs = [c for c in clubs if c in (title or "")]
    queries = []
    _qs = [" ".join(words[:7]), " ".join(words[:4]),
           " ".join(found_clubs + words[:3]) if found_clubs else "",
           " ".join(words[-4:]), " ".join(words[:3] + ["صور"])]
    for _c in found_clubs:
        _qs += [f"{_c} {words[0]}", f"{_c} مباراة اليوم"]
    for q in _qs:
        if q and q not in queries:
            queries.append(q)
    try:
        import sources_extra
    except Exception:
        return out
    items, seen_urls = [], set()
    for q in queries:
        if len(items) >= 60 or _time.time() - start > time_budget * 0.45:
            break
        # Bing أولاً: روابطه مباشرة، روابط Google تحتاج فك ترميز قد يفشل
        for fn, args in ((sources_extra.bing_news_rss, (q,)),
                         (sources_extra.google_news_rss, (q, 'ar', 'EG', 3))):
            try:
                for it in fn(*args)[:15]:
                    u = it.get('url') or ''
                    if u and u not in seen_urls:
                        seen_urls.add(u)
                        items.append(it)
            except Exception:
                pass
    from bs4 import BeautifulSoup
    per_domain = {}
    for it in items:
        if len(out) + len(existing_urls) >= limit:
            break
        if _time.time() - start > time_budget:
            break
        try:
            url = it.get('url') or ''
            if 'news.google.com' in url:
                url = sources_extra.resolve_news_url(url)
            if not url or not url.startswith('http'):
                continue
            domain = urlparse(url).netloc.lower()
            if per_domain.get(domain, 0) >= 4:
                continue
            # ارتباط المقال بالخبر: كلمة من العنوان أو اسم نادٍ في عنوان المقال
            _it_title = it.get('title') or ''
            if _it_title and not (any(w in _it_title for w in words[:6])
                                  or any(c in _it_title for c in found_clubs)):
                continue
            resp = requests.get(url, headers=HEADERS, timeout=8)
            soup = BeautifulSoup(resp.content, 'html.parser')
            taken = 0
            for img_url in extract_article_images(soup, url, limit=6):
                if taken >= 3 or len(out) + len(existing_urls) >= limit:
                    break
                key = _image_key(img_url)
                if key in seen:
                    continue
                seen.add(key)
                out.append((img_url, it.get('source') or 'مصدر إخباري'))
                taken += 1
                per_domain[domain] = per_domain.get(domain, 0) + 1
        except Exception:
            continue
    return out

"""يبني AppStore/preview.html: نسخة صفحة المتجر الرسمية كما هي (بلا JS من Apple).

يأخذ الصفحة المحفوظة AppStore/appstore/version-history-ar.html ويحوّل صور mzstatic
إلى لقطات محلية، ثم ينقل ما يليها إلى الصفحة:
  1024 × 500 (أيقونة + الاسم + القسم + السعر + شارات المعلومات)
  لقطات iPhone / iPad (من النسخة العربية)
  الوصف (5 أسطر + «المزيد») · التقييمات والمراجعات (4.7 + توزيع النجوم)
  ما الجديد · سجل الإصدارات · خصوصية التطبيق · المعلومات · المطور · Wallet

نص المراجعات نفسها لا يُنسخ.
"""
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPSTORE = ROOT / "AppStore"
SRC = APPSTORE / "appstore" / "version-history-ar.html"
OUT = APPSTORE / "preview.html"

PHONE = ["01", "02", "03", "04", "05", "06"]
IPAD = ["01", "02", "03", "04", "05", "06"]

SCALE = """
<script>
document.addEventListener('click', e => {
  const b = e.target.closest('button.long, button.more');
  if (!b) return;
  const t = b.closest('.long, .more-wrap') || b.parentElement;
  if (t) { t.classList.toggle('open'); b.textContent = t.classList.contains('open') ? 'أقل' : 'المزيد'; }
});
document.addEventListener('click', e => {
  const s = e.target.closest('.shot');
  if (s) { s.classList.toggle('big'); }
});
</script>
"""

CSS = """
:root{--sysBg:#fefefe;--txt:#1d1d1f;--sub:#6e6e73;--line:#e5e5e7;--blue:#0066cc;--orange:#f5a623}
*{box-sizing:border-box}
body{margin:0;background:var(--sysBg);color:var(--txt);
  font-family:-apple-system,"SF Arabic","SF Pro Text",system-ui,"Segoe UI",Tahoma,sans-serif;
  -webkit-text-size-adjust:100%}
.page{max-width:1000px;margin:0 auto}
section{padding:24px 20px;border-top:1px solid var(--line)}
section:first-of-type{border-top:0}
[hidden]{display:none!important}
h2{font-size:22px;margin:0 0 14px;letter-spacing:-.2px}
p{margin:0}
.hero{display:flex;gap:20px;align-items:flex-start;padding-top:28px}
.hero img{width:132px;height:132px;border-radius:29px;box-shadow:0 8px 24px rgba(0,0,0,.14);object-fit:cover}
.hero h1{font-size:28px;margin:0 0 6px;letter-spacing:-.4px}
.hero .cat{color:var(--sub);font-size:15px;margin-bottom:10px}
.hero .price{font-size:15px;font-weight:600;color:var(--blue)}
.ribbon{display:flex;gap:18px;overflow-x:auto;padding:14px 20px;border-top:1px solid var(--line);
  border-bottom:1px solid var(--line);scrollbar-width:none}
.ribbon::-webkit-scrollbar{display:none}
.badge{min-width:104px;text-align:center;font-size:11px;color:var(--sub);flex:0 0 auto}
.badge b{display:block;font-size:17px;color:var(--txt);margin-top:4px;letter-spacing:-.2px}
.badge .stars svg{width:54px;height:10px;margin-top:2px}
.shots{display:flex;gap:14px;overflow-x:auto;padding-bottom:6px}
.shots::-webkit-scrollbar{display:none}
.shot{flex:0 0 auto;width:150px;margin:0}
.shot img{width:100%;display:block;border-radius:12px;border:1px solid var(--line);background:#f2f2f7}
.shot.big{width:auto}
.shot.big img{width:min(86vw,320px)}
.caption{font-size:12px;color:var(--sub);margin:6px 0 10px}
.desc{font-size:15px;line-height:1.65;white-space:pre-wrap}
.long.clamp .desc{display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical;overflow:hidden}
.long .hidden{display:none}
.long.open .hidden{display:block}
button.long,button.more{background:none;border:0;color:var(--blue);font:inherit;font-size:15px;padding:6px 0;cursor:pointer}
.ratings{display:flex;gap:24px;flex-wrap:wrap;align-items:center}
.score{text-align:center}
.score .big{font-size:54px;line-height:1;letter-spacing:-1px}
.score .of{font-size:12px;color:var(--sub);margin-top:4px}
.count{font-size:13px;color:var(--sub)}
.dist{display:grid;gap:6px;min-width:220px;flex:1}
.dist .r{display:grid;grid-template-columns:64px 1fr 40px;align-items:center;gap:8px;font-size:11px;color:var(--sub)}
.dist .bar{height:5px;border-radius:99px;background:#e8e8ed;overflow:hidden}
.dist .bar i{display:block;height:100%;background:#9a9a9f}
.dist .stars{display:flex;gap:2px}
.dist .stars svg{width:9px;height:9px;fill:#9a9a9f}
.review-note{font-size:12.5px;color:var(--sub);margin-top:14px;line-height:1.7}
.review-note a{color:var(--blue);text-decoration:none}
.card{font-size:15px;line-height:1.65;white-space:pre-wrap}
.card .meta{color:var(--sub);font-size:13px;margin-top:10px}
.versions{list-style:none;padding:0;margin:0}
.versions li{border-bottom:1px solid var(--line);padding:12px 0;font-size:14px;line-height:1.6}
.versions li:last-child{border-bottom:0}
.versions .long .desc{font-size:14px}
.versions .meta{color:var(--sub);font-size:12.5px;margin-top:8px;display:flex;justify-content:space-between}
.purpose{margin:14px 0 0;font-size:14px}
.purpose b{display:block;font-size:13px;color:var(--sub);font-weight:600;margin-bottom:4px}
.priv-head{display:flex;gap:10px;align-items:flex-start;font-size:14px;line-height:1.6}
.priv-head .ico{width:22px;height:22px;flex:0 0 auto;border-radius:50%;background:#e8f0ff;color:#0a66ff;
  display:grid;place-items:center;font-weight:700;font-size:12px}
.info{display:grid;gap:0}
.info .r{display:flex;justify-content:space-between;gap:16px;padding:10px 0;border-bottom:1px solid var(--line);font-size:14px}
.info .r:last-child{border-bottom:0}
.info .k{color:var(--sub)}
.info .v{text-align:left}
.dev{display:flex;gap:14px;align-items:center;font-size:16px}
.dev .ico{width:44px;height:44px;border-radius:10px;background:#f1f1f4;display:grid;place-items:center;color:#8e8e93}
.wallet{display:flex;gap:14px;align-items:center;font-size:15px}
.wallet .ico{width:44px;height:44px;border-radius:10px;background:#111;color:#fff;display:grid;place-items:center;font-size:20px}
.cta{display:inline-block;margin-top:12px;padding:10px 22px;border-radius:99px;background:var(--blue);color:#fff;
  text-decoration:none;font-size:14px;font-weight:600}
footer{padding:20px;color:var(--sub);font-size:12px;line-height:1.7;border-top:1px solid var(--line)}
.small{font-size:12.5px;color:var(--sub)}
"""

STAR = ('<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M32 3.5c-1.372 0-2.34.995-2.984 2.984L23.61 23.283l-17.605-.108c-2.07-.027-3.333.618-3.763 1.908-.457 1.344.242 2.58 1.905 3.763l14.356 10.321-5.617 16.718c-.672 1.962-.43 3.333.672 4.166 1.102.86 2.5.565 4.166-.645l14.218-10.455 14.218 10.455c1.666 1.21 3.037 1.505 4.166.645 1.102-.833 1.344-2.204.672-4.166l-5.618-16.718 14.353-10.32c1.666-1.183 2.338-2.42 1.908-3.764-.43-1.29-1.693-1.935-3.763-1.908l-17.605.108L34.984 6.484C34.308 4.496 33.34 3.5 31.944 3.5z"/></svg>')


def arabic_to_ascii(s):
    return "".join(str("٠١٢٣٤٥٦٧٨٩".index(c)) if c in "٠١٢٣٤٥٦٧٨٩" else c for c in s)


def stars(n):
    return '<div class="stars" aria-label="%d نجوم">' % n + STAR * n + '</div>'


def clean(fragment):
    fragment = re.sub(r"<!--\s*HTML_TAG_(START|END)\s*-->", "", fragment)
    fragment = re.sub(r"<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    fragment = fragment.replace("\u00a0", " ").replace("\r", "")
    return "\n".join(ln.strip() for ln in fragment.split("\n")).strip()


def section(html, marker):
    i = html.find(marker)
    if i < 0:
        return ""
    nxt = html.find('<section ', i + len(marker))
    return html[i:] if nxt < 0 else html[i:nxt]


def main():
    html = SRC.read_text(encoding="utf-8", errors="replace")

    title = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
    icon = re.search(r'"image":"(https://[^"]+AppIcon[^"]+)"', html).group(1)
    name = re.search(r'"name":"([^"]+)","description"', html).group(1)
    desc_ar = re.search(r'"description":"(.*?)","image"', html, re.S).group(1)
    desc_ar = desc_ar.encode().decode("unicode_escape").encode("latin-1", "backslashreplace").decode("utf-8", "replace")

    rating = re.search(r'class="stats__main svelte-z92vmb"[^>]*>([^<]+)<', html).group(1).strip()
    count = re.search(r'amp-rating__rating-count-text">([^<]+)<', html).group(1).replace("\u00a0", " ").strip()

    dist_map = {}
    for n, pct in re.findall(r'aria-label="([^"]*?)، (\d+)%"', html):
        label = n.replace("\u200f", "")
        label = (label.replace("نجمة واحدة", "1") if "نجمة واحدة" in label
                 else re.sub(r"(\d+)", r"\1", arabic_to_ascii(label)))
        digits = re.sub(r"\D", "", arabic_to_ascii(label))
        if not digits:
            continue
        dist_map[int(digits[0])] = int(pct)
    rows_5 = [5, 4, 3, 2, 1]

    versions = re.findall(
        r'<span class="svelte-epwvmp">(.*?)</span>.*?<span class="svelte-1t5dyc5">([\d.]+)</span>\s*'
        r'<time datetime="([\d-]+)"[^>]*>([^<]*)</time>',
        html, re.S,
    )

    privacy_names = re.findall(r'category-title svelte-1b6vckz">([^<]+)<', html)
    privacy_types = re.findall(r'<li class="svelte-1b6vckz">([^<]+)</li>', html)
    purposes = re.findall(r"<h4>([^<]+)</h4>", html)

    parts = []
    add = parts.append

    add('<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">')
    add('<meta name="viewport" content="width=device-width, initial-scale=1">')
    add(f'<title>{escape(clean(title))}</title><style>{CSS}</style></head><body><div class="page">')

    # 1024 × 500 + hero
    add('<section class="hero">')
    add(f'<img src="{escape(icon)}" alt="{escape(name)}" referrerpolicy="no-referrer">')
    add(f'<div><h1>{escape(name)}</h1><p class="cat">خدمات مالية</p>'
        '<p class="price">مجاني</p>'
        '<a class="cta" href="https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar" target="_blank" rel="noreferrer">احصل عليه</a></div>')
    add('</section>')

    add('<div class="ribbon">')
    add(f'<div class="badge">{escape(count)}<b>{escape(rating)}</b>{stars(5)}</div>')
    add('<div class="badge">التصنيف العمري<b>٤+</b>سنوات</div>')
    add('<div class="badge">التصدر<b>#5</b>خدمات مالية</div>')
    add('<div class="badge">المطور<b style="font-size:12px">Al Rajhi Banking</b>وشركة استثمار</div>')
    add('<div class="badge">اللغة<b>AR</b>لغة واحدة</div>')
    add('<div class="badge">الحجم<b>254.6</b>م.ب.</div>')
    add('</div>')

    # screenshots
    add('<section><h2>لقطات iPhone</h2><p class="caption">٤ لقطات — النسخة العربية من App Store (المتجر الإنجليزي يعرض ٦).</p><div class="shots">')
    for i in PHONE[:4]:
        add(f'<figure class="shot"><img src="AppStore/assets/iphone/{i}.png" alt="لقطة {i}" loading="lazy"></figure>')
    add('</div></section>')

    add('<section><h2>لقطات iPad</h2><div class="shots">')
    for i in IPAD:
        add(f'<figure class="shot"><img src="AppStore/assets/ipad/{i}.jpg" alt="iPad {i}" loading="lazy"></figure>')
    add('</div></section>')

    # description
    desc_html = escape(desc_ar)
    add('<section class="long clamp"><h2>وصف التطبيق</h2><div class="desc">' + desc_html + '</div>'
        '<button class="more">المزيد</button></section>')

    # ratings
    add('<section><h2>التقييمات والمراجعات</h2><div class="ratings">')
    add(f'<div class="score"><div class="big">{escape(rating)}</div><div class="of">من أصل ٥</div></div>')
    add(f'<div class="count">{escape(count)}</div>')
    add('<div class="dist">')
    for n in rows_5:
        pct = dist_map.get(n, 0)
        add(f'<div class="r"><span>{n} نجوم</span>'
            f'<span class="bar"><i style="width:{pct}%"></i></span><span>{pct}%</span></div>')
    add('</div></div>')
    add(f'<p class="review-note">الصفحة الرسمية تعرض ٤ مراجعات مختارة. نصوصها محفوظة في '
        f'<code>metadata/official.json</code> ولا تُنسخ هنا — '
        f'<a href="https://apps.apple.com/sa/app/1472508112?see-all=reviews&platform=iphone" target="_blank" rel="noreferrer">المراجعات على App Store</a>.</p>')
    add('</section>')

    # what's new
    latest = versions[0] if versions else ("", "", "", "")
    add('<section class="long clamp"><h2>ما الجديد</h2><div class="desc">' + escape(clean(latest[0])) + '</div>'
        f'<div class="meta">الإصدار: {latest[1]} · {latest[2]}</div>'
        '<button class="more">المزيد</button></section>')

    # version history
    add('<section><h2>سجل الإصدارات</h2><ul class="versions">')
    for notes, ver, date, _ago in versions:
        add(f'<li class="long clamp"><div class="desc">{escape(clean(notes))}</div>'
            f'<div class="meta"><span>{ver}</span><time datetime="{date}">{date}</time></div>'
            '<button class="more">المزيد</button></li>')
    add('</ul></section>')

    # privacy
    add('<section><h2>خصوصية التطبيق</h2>')
    add('<div class="priv-head"><span class="ico">i</span><p>أوضح المطور <b>Al Rajhi Banking and Investment Corporation</b> '
        'أن ممارسات خصوصية التطبيق قد تتضمن معالجة البيانات على النحو الموضح أدناه، علمًا أن Apple لم تتحقق من هذه المعلومات. '
        '<a href="https://www.alrajhibank.com.sa/Privacy-Notice" target="_blank" rel="noreferrer">سياسة خصوصية المطور</a>.</p></div>')
    add(f'<div class="purpose"><b>البيانات المرتبطة بك</b>{" · ".join(dict.fromkeys(privacy_types)) or "بيانات تشخيص أخرى"}</div>')
    for purpose in dict.fromkeys(purposes):
        add(f'<div class="purpose"><b>{escape(purpose)}</b>التشخيص — بيانات تشخيص أخرى</div>')
    add('</section>')

    # information
    add('<section><h2>المعلومات</h2><div class="info">')
    rows = [
        ("المزود", "Al Rajhi Banking and Investment Corporation"),
        ("الحجم", "254.6 MB"),
        ("القسم", "Finance"),
        ("التوافق", "يتطلب iOS 15.0 أو أحدث."),
        ("iPhone", "يتطلب iOS 15.0 أو أحدث."),
        ("iPad", "يتطلب iPadOS 15.0 أو أحدث."),
        ("iPod touch", "يتطلب iOS 15.0 أو أحدث."),
        ("Apple Vision", "يتطلب visionOS 1.0 أو أحدث."),
        ("اللغات", "English و Arabic"),
        ("التصنيف العمري", "4+"),
        ("حقوق النشر", "Copyright © 2025 AlRajhi Bank"),
    ]
    for k, v in rows:
        add(f'<div class="r"><span class="k">{escape(k)}</span><span class="v">{escape(v)}</span></div>')
    add('</div><p class="small" style="margin-top:12px"><a href="https://www.alrajhibank.com.sa/Privacy-Notice" target="_blank" rel="noreferrer">سياسة الخصوصية</a></p></section>')

    # developer / wallet
    add('<section><h2>المطور</h2><div class="dev"><span class="ico">◉</span>'
        '<a href="https://apps.apple.com/sa/developer/al-rajhi-banking-and-investment-corporation/id431010080" target="_blank" rel="noreferrer" style="color:var(--blue);text-decoration:none">Al Rajhi Banking and Investment Corporation</a></div></section>')
    add('<section><h2>يدعم</h2><div class="wallet"><span class="ico">▮</span><span><b>Wallet</b><br><span class="small">أسهل طريقة لجمع كل بطاقاتك في مكان واحد.</span></span></div></section>')

    add(f'<footer>{escape(clean(title))} · مصدر البيانات: صفحة App Store الرسمية (sa، العربية) وiTunes Lookup API. '
        'الأيقونة واللقطات ملك لأصحابها، تُعرض هنا للمراجعة فقط.</footer>')
    add('</div>')

    add(SCALE)
    add('</body></html>')

    OUT.write_text("".join(parts), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    print("versions:", len(versions), "first:", versions[0][1] if versions else None)
    print("distribution:", dist_map)
    print("desc chars:", len(desc_ar), "| purposes:", list(dict.fromkeys(purposes)))


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
# build.py - сборка лендинга art-restore
# Запуск: python build.py  (в корне проекта, рядом с папкой images/)
# Результат: index.html + каталог assets/

import re, shutil, warnings
from pathlib import Path
from PIL import Image, ImageFilter

warnings.filterwarnings("ignore")
Image.MAX_IMAGE_PIXELS = 200_000_000

# ============================ НАСТРОЙКИ ============================

SITE_TITLE  = "Бережно восстановим ваши фотографии"
SUBTITLE    = "Реставрация, колоризация и оживление старых фотографий"

SITE_URL        = "https://art-restore.github.io"   # адрес сайта - нужен для превью ссылки в мессенджерах
SITE_DESCRIPTION = SUBTITLE                       # текст под заголовком в превью ссылки
OG_IMAGE        = "images/logo.png"                # картинка превью (можно указать любой файл из images/)        
FOOTER_TITLE = "ART Restore &#169; 2026"

TG_URL   = "https://t.me/artemov2021"          # ссылка на Telegram
MAX_URL  = "https://max.ru/u/f9LHodD0cOKZEKhqrZ2hdiB09oGGAsSAJkc4VdOMiMO9raqRUnZr1kVILHo"       # ссылка на профиль MAX
EMAIL    = "sergart-ai@yandex.ru"          # e-mail

FONT_FILE = "fonts/PlayfairDisplay-Bold.ttf"            # например "fonts/PlayfairDisplay.ttf"

NAV_FONT_SIZE  = 20     # размер шрифта верхнего меню
SLIDER_WIDTH   = 800    # макс. ширина слайдера в разделе "Реставрация"
ALIVE_PREVIEW  = 500    # ширина превью фото/видео в разделе "Оживление"
NEURO_PREVIEW  = 500    # ширина превью вариантов в разделе "Нейрофото"
BEFORE_PREVIEW = 280    # ширина исходника в разделе "Нейрофото"
NEURO_CAP_SIZE = 20     # размер подписи варианта в разделе "Нейрофото"
NEURO_SUB_SIZE = 16     # размер описания варианта в разделе "Нейрофото"
PAGE_MAX_WIDTH = 1680   # макс. ширина контента страницы

SECTION_LEADS = {
    "restore": "Убираем царапины, пятна и заломы, возвращаем естественные цвета. Тяните ползунок, чтобы сравнить.",
    "alive":   "Фотография начинает двигаться и дышать. Нажмите на видео, чтобы посмотреть.",
    "neuro":   "Портреты в образах: тот же человек - другая эпоха и стилистика.",
}

SECTION_TITLES = {
    "restore": "Реставрация и колоризация",
    "alive":   "Оживление фотографий",
    "neuro":   "Нейрофото",
}

# Пункты прейскуранта: (услуга, цена)
PRICES = [
    ("Реставрация и колоризация", "от 80 руб"),
    ("Нейрофото", "от 100 руб"),
    ("Фотосет (5 фото)", "от 450 руб"),
    ("Оживление 5-10 сек", "от 300-600 руб"),
    ("Видео-история из нескольких фото ( +титры,музыка)", "от 400 руб/фото"),
]

# ===================================================================

ROOT     = Path(".")
IMG_DIR  = ROOT / "images"
ASSETS   = ROOT / "assets"

IMG_EXT   = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm"}


def read_text_any(path):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def caption(path):
    if not path or not path.exists():
        return "", ""
    lines = [l.strip() for l in read_text_any(path).splitlines() if l.strip()]
    if not lines:
        return "", ""
    return lines[0], "\n".join(lines[1:])


def pretty_name(folder):
    n = re.sub(r"^(restore|alive|neuro)[-_]+", "", folder, flags=re.I)
    n = re.sub(r"^[\d]+[\s\-_.]+", "", n)
    return n.replace("_", " ").replace("-", " ").strip()


def shrink(img, max_w):
    if img.width > max_w:
        h = round(img.height * max_w / img.width)
        return img.resize((max_w, h), Image.LANCZOS)
    return img.copy()


def save_jpg(img, path, q=82):
    path.parent.mkdir(parents=True, exist_ok=True)
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    img.save(path, "JPEG", quality=q, optimize=True)


def fit_slider_pair(before, after, out_w):
    # Кадр "после" задаёт пропорции; "до" вписывается целиком поверх размытого фона
    W, H = after.width, after.height
    W, H = out_w, round(H * out_w / W)
    after_r = after.resize((W, H), Image.LANCZOS)

    bg = before.copy()
    bw, bh = bg.size
    k = max(W / bw, H / bh)
    bg = bg.resize((round(bw * k), round(bh * k)), Image.LANCZOS)
    l = (bg.width - W) // 2
    t = (bg.height - H) // 2
    bg = bg.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(24))

    b = before.copy()
    b.thumbnail((W, H), Image.LANCZOS)
    canvas = bg.convert("RGB")
    canvas.paste(b.convert("RGB"), ((W - b.width) // 2, (H - b.height) // 2))
    return canvas, after_r


# ------------------------- СКАНИРОВАНИЕ -------------------------

def scan():
    works = {"restore": [], "alive": [], "neuro": []}
    skipped = []
    if not IMG_DIR.exists():
        raise SystemExit("Нет папки images/ рядом со скриптом.")

    for d in sorted(IMG_DIR.iterdir()):
        if not d.is_dir():
            continue
        m = re.match(r"^(restore|alive|neuro)[-_]", d.name, flags=re.I)
        if not m:
            skipped.append(d.name)
            continue
        kind = m.group(1).lower()
        files = list(d.iterdir())

        def pick(stem):
            return next((f for f in files
                         if f.suffix.lower() in IMG_EXT and f.stem.lower() == stem), None)

        title, desc = caption(d / "title.txt")
        if not title:
            title = pretty_name(d.name)

        w = {"dir": d, "title": title, "desc": desc}

        if kind == "restore":
            w["before"] = pick("before")
            w["after"] = pick("after")
            if not w["after"]:
                skipped.append(d.name + " (нет after)")
        elif kind == "alive":
            w["after"] = pick("after")
            vids = sorted(f for f in files
                          if f.suffix.lower() in VIDEO_EXT
                          and f.stem.lower().startswith("video"))
            w["video"] = vids[0] if vids else None
            if not w["after"]:
                skipped.append(d.name + " (нет after)")
        else:
            w["before"] = pick("before")
            w["variants"] = sorted(
                (f for f in files if f.suffix.lower() in IMG_EXT
                 and re.match(r"^after-\d+$", f.stem, flags=re.I)),
                key=lambda f: f.stem.lower())
            if not w["variants"]:
                skipped.append(d.name + " (нет after-NN)")
        works[kind].append(w)

    for s in skipped:
        print("  пропущено:", s)
    return works


# ------------------------- АССЕТЫ -------------------------

def process_assets(works):
    for kind, items in works.items():
        for i, w in enumerate(items, 1):
            base = ASSETS / kind / ("%02d" % i)
            base.mkdir(parents=True, exist_ok=True)

            if kind == "restore" and w.get("before") and w.get("after"):
                b = Image.open(w["before"])
                a = Image.open(w["after"])
                target = min(SLIDER_WIDTH, max(a.width, 400))
                before_c, after_c = fit_slider_pair(b, a, target)
                save_jpg(before_c, base / "before.jpg")
                save_jpg(after_c, base / "after.jpg")
                w["ar"] = "%d/%d" % (after_c.width, after_c.height)

            if kind == "alive" and w.get("after"):
                save_jpg(shrink(Image.open(w["after"]), ALIVE_PREVIEW), base / "photo.jpg")
                if w.get("video"):
                    dst = base / "video.mp4"
                    shutil.copy2(w["video"], dst)
                    if dst.stat().st_size > 100 * 1024 * 1024:
                        print("  ! ВНИМАНИЕ:", w["video"], "больше 100 МБ - GitHub Pages его не отдаст")

            if kind == "neuro":
                w["caps"] = []
                if w.get("before"):
                    save_jpg(shrink(Image.open(w["before"]), 900), base / "before.jpg")
                for j, f in enumerate(w.get("variants", []), 1):
                    save_jpg(shrink(Image.open(f), NEURO_PREVIEW), base / ("v%d.jpg" % j))
                    save_jpg(shrink(Image.open(f), 1400), base / ("full%d.jpg" % j))
                    t, dsc = caption(f.with_suffix(".txt"))
                    if not t:
                        t = ("Вариант %d" % j) if len(w["variants"]) > 1 else w["title"]
                    w["caps"].append((t, dsc))

    logo = IMG_DIR / "logo.png"
    if logo.exists():
        img = Image.open(logo).convert("RGBA")
        if img.height > 120:
            img = img.resize((round(img.width * 100 / img.height), 100), Image.LANCZOS)
        ASSETS.mkdir(exist_ok=True)
        img.save(ASSETS / "logo.png", "PNG")

    if FONT_FILE and (ROOT / FONT_FILE).exists():
        (ASSETS / "fonts").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / FONT_FILE, ASSETS / "fonts" / Path(FONT_FILE).name)


# ------------------------- ПОМОЩНИКИ РАЗМЕТКИ -------------------------

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fig_caption(title, desc):
    cap = '<div class="cap">%s</div>' % esc(title) if title else ""
    sub = '<div class="sub">%s</div>' % esc(desc) if desc else ""
    if not cap and not sub:
        return ""
    return "<figcaption>%s%s</figcaption>" % (cap, sub)


def rel(p):
    return str(p).replace("\\\\", "/")


def slider_card(asset_dir, ar, title, desc):
    return (
        '<figure class="card">'
        '<div class="slider" data-slider style="aspect-ratio:%s;">'
        '<img class="s-before" src="%s" alt="" draggable="false">'
        '<div class="s-after"><img src="%s" alt="" draggable="false"></div>'
        '<div class="s-handle"></div>'
        '<span class="s-lbl before">Было</span><span class="s-lbl after">Стало</span>'
        '</div>%s</figure>'
    ) % (ar, rel(asset_dir / "before.jpg"), rel(asset_dir / "after.jpg"),
         fig_caption(title, desc))

def alive_card(asset_dir, has_video, title, desc):
    if has_video:
        media = ('<video controls preload="metadata" poster="%s">'
                 '<source src="%s" type="video/mp4"></video>') % (
            rel(asset_dir / "photo.jpg"), rel(asset_dir / "video.mp4"))
    else:  # видео нет - показываем фото, пусть будет запасной вариант
        media = ('<img src="%s" alt="" data-full="%s">'
                 % (rel(asset_dir / "photo.jpg"), rel(asset_dir / "photo.jpg")))
    return ('<figure class="card alive">%s%s</figure>') % (media, fig_caption(title, desc))



def neuro_group(asset_dir, w):
    head = ""
    if w.get("before"):
        head = (
            '<div class="neuro-head"><div class="ncard-before">'
            '<div class="mini-cap">Исходник</div>'
            '<img src="%s" alt="" data-full="%s"></div></div>'
        ) % (rel(asset_dir / "before.jpg"), rel(asset_dir / "before.jpg"))
    items = []
    for j, (t, dsc) in enumerate(w["caps"], 1):
        items.append(
            ('<figure class="nitem">'
             '<img src="%s" alt="" data-full="%s">%s</figure>')
            % (rel(asset_dir / ("v%d.jpg" % j)), rel(asset_dir / ("full%d.jpg" % j)),
               fig_caption(t, dsc)))
    return '<div class="work"><h3 class="work-title">%s</h3>%s<div class="ngrid">%s</div></div>' % (
        esc(w["title"]), head, "".join(items))


# ------------------------- СТИЛИ И СКРИПТ -------------------------

# CSS - плоская строка со ЗАГЛАВНЫМИ токенами @@XXX@@. Значения подставляются
# через .replace() ДО записи в файл. Скобки в CSS остаются одинарными.
CSS = """
* { margin:0; padding:0; box-sizing:border-box; }
body { background:#faf6ef; color:#2b2118; font:16px/1.55 -apple-system,'Segoe UI',Roboto,Arial,sans-serif; }
.wrap { max-width:@@PAGE_MAX@@px; margin:0 auto; padding:0 16px; }
@@FONTFACE@@
h1,h2 { font-family:@@TITLE_FONT@@; }
header.hero { padding:48px 0 28px; text-align:center; }
header.hero h1 { font-size:clamp(34px,5vw,56px); letter-spacing:1px; }
header.hero p { color:#6b5d4e; margin-top:10px; font-size:18px; }
nav { position:sticky; top:0; z-index:20; background:rgba(250,246,239,.94); backdrop-filter:blur(6px); border-bottom:1px solid #e8e0d2; }
nav ul { list-style:none; display:flex; flex-wrap:wrap; justify-content:center; gap:6px 15px; padding:12px 0; }
nav a { color:#4a3b2a; text-decoration:none; font-size:@@NAV@@px; font-weight:600; }
nav a:hover { color:#8a5a2b; }
nav li { display:flex; align-items:center; gap:15px; }
nav li + li::before { content:'\\25CF'; color:#c9b795; font-size:11px; line-height:1; }
section.block { background:#fffdf8; border:1px solid #e5dcc9; border-radius:16px; box-shadow:0 2px 10px rgba(60,40,10,.06); padding:30px 26px; margin:50px 0; }
section.block h2 { font-size:clamp(26px,3.2vw,38px); margin-bottom:6px; }
section.block > p.lead { color:#6b5d4e; font-size:clamp(12px,2.4vw,20px); margin-bottom:24px; }
.work { padding:4px 0; }
.work + .work { border-top:1px solid #e8dfcf; margin-top:26px; padding-top:26px; }
.work-title { font-size:22px; margin-bottom:14px; }
hr.sep { border:0; border-top:1px solid #e8dfcf; margin:26px 0; }
.works { display:grid; gap:24px 32px; grid-template-columns:repeat(auto-fit,minmax(min(100%,620px),1fr)); align-items:start; }
.card { width:100%; max-width:@@SLIDER@@px; margin-inline:auto; }
.card.alive { max-width:@@SLIDER@@px; }
.card.alive video, .card.alive img { display:block; width:100%; border-radius:10px; background:#000; }
.card figcaption { margin-top:10px; }
.card .cap { font-weight:700; font-size:18px; }
.card .sub { color:#6b5d4e; font-size:14px; margin-top:2px; white-space:pre-line; }
.slider { position:relative; width:100%; overflow:hidden; border-radius:10px; cursor:ew-resize; user-select:none; -webkit-user-select:none; touch-action:pan-y; --pos:50%; }
.slider img { display:block; width:100%; height:100%; object-fit:cover; -webkit-user-drag:none; pointer-events:none; }
.s-after { position:absolute; inset:0; clip-path:inset(0 0 0 var(--pos)); }
.s-handle { position:absolute; top:0; bottom:0; left:var(--pos); width:2px; margin-left:-1px; background:#fff; box-shadow:0 0 6px rgba(0,0,0,.4); }
.s-handle::after { content:'\\2194'; color:#7a6a50; font-size:16px; display:flex; align-items:center; justify-content:center; position:absolute; top:50%; left:50%; transform:translate(-50%,-50%); width:34px; height:34px; border-radius:50%; background:#fff; box-shadow:0 1px 6px rgba(0,0,0,.35); }
.s-lbl { position:absolute; top:10px; padding:3px 10px; border-radius:12px; background:rgba(0,0,0,.55); color:#fff; font-size:13px; }
.s-lbl.before { left:10px; } .s-lbl.after { right:10px; }
.neuro-head { display:flex; gap:20px; align-items:flex-start; margin-bottom:16px; flex-wrap:wrap; }
.ncard-before { max-width:@@BEFORE@@px; }
.ncard-before img { display:block; width:100%; border-radius:8px; cursor:zoom-in; }
.mini-cap { font-size:13px; color:#6b5d4e; margin-bottom:6px; }
.ngrid { display:grid; gap:18px 22px; grid-template-columns:repeat(auto-fill,minmax(min(100%,@@NEURO@@px),@@NEURO@@px)); }
.nitem { margin:0; }
.nitem img { display:block; width:100%; border-radius:10px; cursor:zoom-in; }
.nitem figcaption { margin-top:8px; }
.nitem .cap { font-weight:600; font-size:@@NEURO_CAP@@px; }
.nitem .sub { color:#6b5d4e; font-size:@@NEURO_SUB@@px; margin-top:2px; white-space:pre-line; }
.prices { list-style:none; margin:0 auto; max-width:640px; }
.prices li { display:flex; justify-content:space-between; gap:16px; padding:10px 4px; border-bottom:1px solid #ece5da; font-size:17px; }
.prices li:last-child { border-bottom:0; }
.prices .price { font-weight:700; color:#8a5a2b; white-space:nowrap; }
.copy-mail { color:#cfc4b2; margin-top:14px; }
.mail { border-bottom:1px dashed #a98a5b; cursor:pointer; }
section.contacts { background:#2b2118; color:#f5efe4; border-color:#2b2118; }
section.contacts h2 { color:#f5efe4; }
section.contacts p { color:#cfc4b2; margin-bottom:18px; }
.c-row { display:flex; gap:24px; align-items:center; justify-content:space-between; flex-wrap:wrap; }
.btns { display:flex; gap:12px; flex-wrap:wrap; }
.btn { display:inline-block; padding:12px 22px; border-radius:10px; background:#8a5a2b; color:#fff; text-decoration:none; font-weight:600; }
.btn:hover { background:#a06a34; }
.logo { height:100px; width:auto; }
#lightbox { position:fixed; inset:0; background:rgba(15,10,5,.9); display:none; align-items:center; justify-content:center; z-index:50; cursor:zoom-out; }
#lightbox.open { display:flex; }
#lightbox img { max-width:94vw; max-height:94vh; border-radius:6px; }
footer { text-align:center; color:#8a7a66; padding:26px 0 34px; font-size:14px; }
@media (max-width:640px) {
  header.hero { padding:34px 0 20px; }
  section.block { padding:22px 16px; }
  .logo { height:100px; }
}
"""

JS = """
document.querySelectorAll('[data-slider]').forEach(function (sl) {
  function move(e) {
    var r = sl.getBoundingClientRect();
    var p = Math.max(0, Math.min(100, (e.clientX - r.left) / r.width * 100));
    sl.style.setProperty('--pos', p + '%');
    e.preventDefault();
  }
  sl.addEventListener('pointerdown', function (e) { sl.setPointerCapture(e.pointerId); move(e); });
  sl.addEventListener('pointermove', function (e) { if (e.buttons) move(e); });
});
var lb = document.getElementById('lightbox');
document.querySelectorAll('img[data-full]').forEach(function (img) {
  img.addEventListener('click', function () {
    lb.querySelector('img').src = img.getAttribute('data-full');
    lb.classList.add('open');
  });
});
lb.addEventListener('click', function () { lb.classList.remove('open'); });
document.addEventListener('keydown', function (e) { if (e.key === 'Escape') lb.classList.remove('open'); });
document.querySelectorAll('.mail[data-copy]').forEach(function (m) {
  m.addEventListener('click', function () {
    var v = m.getAttribute('data-copy');
    function done() {
      var t = m.textContent;
      m.textContent = 'скопировано!';
      setTimeout(function () { m.textContent = t; }, 1200);
    }
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = v; document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); } catch (e) {}
      document.body.removeChild(ta); done();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(v).then(done, fallback);
    } else fallback();
  });
});
"""

# ------------------------- СБОРКА HTML -------------------------

def build_html(works):
    body = []
    nav_items = [
        ("Реставрация и колоризация", "restore"),
        ("Оживление фотографий", "alive"),
        ("Нейрофото", "neuro"),
        ("Цены", "prices"),
        ("Контакты", "contacts"),
    ]
    nav = "".join('<li><a href="#%s">%s</a></li>' % (aid, esc(t)) for t, aid in nav_items)

    body.append('<div class="wrap">')
    body.append('<header class="hero"><h1>%s</h1><p>%s</p></header>'
                % (esc(SITE_TITLE), esc(SUBTITLE)))
    body.append('<nav><ul>%s</ul></nav>' % nav)

    for kind in ("restore", "alive", "neuro"):
        items = works[kind]
        body.append('<section id="%s" class="block">' % kind)
        body.append('<h2>%s</h2>' % esc(SECTION_TITLES[kind]))
        body.append('<p class="lead">%s</p>' % esc(SECTION_LEADS[kind]))

        if kind == "restore":
            body.append('<div class="works">')
            for i, w in enumerate(items, 1):
                if w.get("before") and w.get("after"):
                    body.append(slider_card(ASSETS / kind / ("%02d" % i),
                                            w["ar"], w["title"], w["desc"]))
            body.append('</div>')

        elif kind == "alive":
            body.append('<div class="works">')
            for i, w in enumerate(items, 1):
                if w.get("after"):
                    body.append(alive_card(ASSETS / kind / ("%02d" % i),
                                           bool(w.get("video")), w["title"], w["desc"]))
            body.append('</div>')

        else:
            chunks = []
            for i, w in enumerate(items, 1):
                if w.get("variants"):
                    chunks.append(neuro_group(ASSETS / kind / ("%02d" % i), w))
            body.append('<hr class="sep">'.join(chunks))

        body.append('</section>')

    price_items = "".join(
        '<li><span>%s</span><span class="price">%s</span></li>' % (esc(n), esc(p))
        for n, p in PRICES)
    body.append('<section id="prices" class="block">'
                '<h2>Ориентировочные цены</h2>'
                '<ul class="prices">%s</ul></section>' % price_items)

    logo_html = ('<img class="logo" src="assets/logo.png" alt="">'
                 if (IMG_DIR / "logo.png").exists() else "")
    body.append(
        ('<section id="contacts" class="block contacts">'
         '<div class="c-row"><div>'
         '<h2>Как заказать</h2>'
         '<p>Пришлите фотографию - отвечу с оценкой и сроком. '
         'Оплата после утверждения результата, по QR-коду СБП.</p>'
         '<div class="btns">'
         '<a class="btn" href="%s">Telegram</a>'
         '<a class="btn" href="%s">MAX</a>'
         '<a class="btn" href="mailto:%s">E-mail</a>'
         '</div>'
         '<p class="copy-mail">Почта: <span class="mail" data-copy="%s">%s</span> - нажмите на адрес, чтобы скопировать</p>'
         '</div>%s</div></section>')
        % (TG_URL, MAX_URL, EMAIL, esc(EMAIL), esc(EMAIL), logo_html))

    body.append('<footer>%s</footer>' % FOOTER_TITLE)
    body.append('<div id="lightbox"><img src="" alt=""></div>')
    body.append('</div>')
    return "\n".join(body)


def assemble():
    css = CSS
    js = JS
    if FONT_FILE and (ROOT / FONT_FILE).exists():
        fname = Path(FONT_FILE).name
        fmt = "woff2" if fname.lower().endswith("woff2") else "truetype"
        css = css.replace("@@FONTFACE@@",
                          "@font-face { font-family:'TitleFont'; "
                          "src:url('assets/fonts/%s') format('%s'); font-display:swap; }" % (fname, fmt))
        css = css.replace("@@TITLE_FONT@@", "'TitleFont', Georgia, serif")
    else:
        css = css.replace("@@FONTFACE@@", "")
        css = css.replace("@@TITLE_FONT@@", "Georgia, 'Times New Roman', serif")

    css = css.replace("@@PAGE_MAX@@", str(PAGE_MAX_WIDTH))
    css = css.replace("@@NAV@@", str(NAV_FONT_SIZE))
    css = css.replace("@@SLIDER@@", str(SLIDER_WIDTH))
    css = css.replace("@@ALIVEx2@@", str(ALIVE_PREVIEW * 2 + 28))
    css = css.replace("@@ALIVE@@", str(ALIVE_PREVIEW))
    css = css.replace("@@NEURO@@", str(NEURO_PREVIEW))
    css = css.replace("@@BEFORE@@", str(BEFORE_PREVIEW))
    css = css.replace("@@NEURO_CAP@@", str(NEURO_CAP_SIZE))
    css = css.replace("@@NEURO_SUB@@", str(NEURO_SUB_SIZE))

    og = ""
    if SITE_URL:
        base = SITE_URL.rstrip("/")
        og = ('<meta name="description" content="%s">\n'
              '<meta property="og:type" content="website">\n'
              '<meta property="og:site_name" content="ART Restore">\n'
              '<meta property="og:url" content="%s/">\n'
              '<meta property="og:title" content="%s">\n'
              '<meta property="og:description" content="%s">\n') % (
            esc(SITE_DESCRIPTION), esc(base), esc(SITE_TITLE), esc(SITE_DESCRIPTION))
        ogimg = Path(OG_IMAGE) if OG_IMAGE else None
        if ogimg and ogimg.exists():
            og += '<meta property="og:image" content="%s/assets/%s">\n' % (esc(base), ogimg.name)
            og += '<meta property="og:image:alt" content="%s">\n' % esc(SITE_TITLE)
    html = ('<!DOCTYPE html>\n<html lang="ru">\n<head>\n'
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<title>%s</title>\n%s<style>%s</style>\n</head>\n<body>\n%s\n<script>%s</script>\n'
            '</body>\n</html>\n') % (esc(SITE_TITLE), og, css, build_html(works), js)

    left = re.findall(r"@@[A-Z_x2]+@@", css + html)
    for tok in left:
        print("  ! не подставлен токен:", tok)
    (ROOT / "index.html").write_text(html, encoding="utf-8")

if __name__ == "__main__":
    works = scan()
    for kind in ("restore", "alive", "neuro"):
        print("%s: %d работ" % (kind, len(works[kind])))
    process_assets(works)
    assemble()
    print("Готово: index.html собран. Откройте его локально для проверки, затем:")
    print("  git add -A && git commit -m update && git push")

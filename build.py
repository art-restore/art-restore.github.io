# -*- coding: utf-8 -*-
"""
Генератор лендинга art-restore: restore / alive / neuro -> index.html + assets/
Запуск: python build.py   (зависимость: pillow)
"""
import html
import re
import shutil
import sys
from pathlib import Path

try:
    from PIL import Image, ImageFilter
except ImportError:
    sys.exit("Нужен Pillow:  pip install pillow")

# ============================== НАСТРОЙКИ ==============================
SITE_TITLE   = "Старые фотографии снова как живые"
SUBTITLE     = ("Реставрация, колоризация и оживление старых фотографий. "
                "Бережно, с сохранением лиц и характеров.")
SITE_URL     = ""          # можно оставить пустым

TELEGRAM     = "https://t.me/ВАШ_НИК"          # "" чтобы скрыть кнопку
MAX_URL      = "https://max.ru/u/XXXX"         # "" чтобы скрыть кнопку
EMAIL        = "you@example.ru"                # "" чтобы скрыть кнопку

# Своий шрифт для заголовков: положите файл (ttf/otf/woff/woff2) в папку fonts/
# и укажите имя, например "fonts/Prata-Regular.ttf". Пустая строка "" — без своего шрифта.
FONT_FILE    = "fonts/PlayfairDisplay-Bold.ttf"

# Размеры (ширина в пикселях)
NAV_FONT_SIZE   = 18    # шрифт верхнего меню
SLIDER_WIDTH    = 800   # ширина слайдеров «до/после» (было 640)
ALIVE_PREVIEW   = 500   # превью фото и видео в разделе «Оживление»
NEURO_PREVIEW   = 420   # превью нейрофото (клик — полный размер)
BEFORE_PREVIEW  = 280   # «исходник» в разделе «Нейрофото»
# =======================================================================

ROOT    = Path(__file__).resolve().parent
IMG_DIR = ROOT / "images"
ASSETS  = ROOT / "assets"
OUT     = ROOT / "index.html"

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VID_EXT = {".mp4", ".webm", ".mov", ".m4v"}

SECTIONS = [
    ("restore", "Реставрация и колоризация",
     "Убираю царапины, пятна и заломы, возвращаю естественные цвета. "
     "Тяните ползунок, чтобы сравнить."),
    ("alive", "Оживление фотографий",
     "Фото начинает двигаться: взгляд, улыбка, дыхание. Нажмите ▶ на видео."),
    ("neuro", "Нейрофото",
     "Портрет в новом образе — по вашим фотографиям. Кликните, чтобы открыть в полном размере."),
]

NAV_LABELS = {
    "restore": "Реставрация и колоризация",
    "alive": "Оживление фотографий",
    "neuro": "Нейрофото",
    "contacts": "Контакты",
}


# ---------------------------- утилиты ----------------------------------

def read_text_any(p: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            return p.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return ""


def read_caption(p: Path):
    lines = [l.strip() for l in read_text_any(p).splitlines() if l.strip()]
    if not lines:
        return "", ""
    return lines[0], "\n".join(lines[1:])


def natural_key(p: Path):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.name.lower())]


def pretty_title(folder: str) -> str:
    name = re.sub(r"^(restore|alive|neuro)[-_]", "", folder, flags=re.I)
    name = name.replace("-", " ").replace("_", " ").strip()
    return (name[:1].upper() + name[1:]) if name else "Работа"


def shrink(img: Image.Image, max_w: int) -> Image.Image:
    if img.width > max_w:
        return img.resize((max_w, round(img.height * max_w / img.width)), Image.LANCZOS)
    return img


def save_jpg(img: Image.Image, path: Path, q=85):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=q, optimize=True)


def cover(img, w, h):
    s = max(w / img.width, h / img.height)
    im = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))


def fit_inside(img, w, h):
    s = min(w / img.width, h / img.height)
    if s >= 1:
        return img.copy()
    return img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)


def letterbox(before: Image.Image, w, h):
    """Вписать before в холст w×h, пустоты залить размытым увеличением фото."""
    bg = cover(before, w, h).filter(ImageFilter.GaussianBlur(28))
    fg = fit_inside(before, w, h)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return bg


# ---------------------------- сканирование ------------------------------

def scan():
    works = []
    if not IMG_DIR.is_dir():
        sys.exit("Не найдена папка images/ — создайте её рядом со скриптом.")
    for d in sorted(IMG_DIR.iterdir()):
        if not d.is_dir():
            continue
        kind = None
        for k in ("restore", "alive", "neuro"):
            if d.name.lower().startswith(k + "-"):
                kind = k
                break
        if kind is None:
            print(f"  пропущено {d.name}/ — нет префикса restore- / alive- / neuro-")
            continue
        files = [f for f in d.iterdir() if f.is_file()]

        def pick(prefix):
            c = [f for f in files
                 if f.stem.lower() == prefix and f.suffix.lower() in IMG_EXT]
            return c[0] if c else None

        before = pick("before")
        afters = sorted([f for f in files
                         if (f.stem.lower().startswith("after") or
                             f.stem.lower().startswith("color")) and
                            f.suffix.lower() in IMG_EXT], key=natural_key)
        videos = sorted([f for f in files
                         if f.stem.lower().startswith("video") and
                            f.suffix.lower() in VID_EXT], key=natural_key)
        if not afters and not videos:
            print(f"  пропущено {d.name}/ — нет after.* или video*.*")
            continue

        title_file = d / "title.txt"
        title, desc = read_caption(title_file) if title_file.exists() else ("", "")
        title = title or pretty_title(d.name)

        caps = {}
        for f in afters:
            cap = f.with_suffix(".txt")
            if cap.exists():
                caps[f.name] = read_caption(cap)

        works.append(dict(kind=kind, dir=d, title=title, desc=desc,
                          before=before, afters=afters, videos=videos, caps=caps))
    return works


# ---------------------------- подготовка ассетов ------------------------

def prepare_assets(works):
    if ASSETS.exists():
        shutil.rmtree(ASSETS)
    ASSETS.mkdir()

    # шрифт
    font_rel = ""
    if FONT_FILE:
        src = ROOT / FONT_FILE
        if src.is_file():
            dst = ASSETS / "fonts" / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            fmt = {".ttf": "truetype", ".otf": "opentype",
                   ".woff": "woff", ".woff2": "woff2"}[src.suffix.lower()]
            font_rel = f"assets/fonts/{src.name}"
            print(f"  шрифт: {src.name} ({fmt})")
        else:
            print(f"  ВНИМАНИЕ: файл шрифта {FONT_FILE} не найден — заголовки пойдут системным шрифтом")
    return font_rel


def process_images(works):
    for w in works:
        out_dir = ASSETS / w["dir"].name
        out_dir.mkdir(parents=True, exist_ok=True)
        full_dir = out_dir / "full"
        w["asset_dir"] = out_dir

        # ---- restore: слайдер 800px
        if w["kind"] == "restore":
            after_src = Image.open(w["afters"][0])
            after = shrink(after_src, SLIDER_WIDTH)
            save_jpg(after, out_dir / "after.jpg")
            w["ar"] = (after.width, after.height)
            if w["before"]:
                b = Image.open(w["before"])
                save_jpg(letterbox(b, after.width, after.height), out_dir / "before.jpg")

        # ---- alive: превью 500 + полная версия
        elif w["kind"] == "alive":
            if w["afters"]:
                src = Image.open(w["afters"][0])
                save_jpg(shrink(src, ALIVE_PREVIEW), out_dir / "after.jpg")
                save_jpg(shrink(src, 1400), full_dir / "after.jpg")
            for i, v in enumerate(w["videos"], 1):
                size = v.stat().st_size
                if size > 100 * 1024 * 1024:
                    print(f"  ВНИМАНИЕ: {v} больше 100 МБ ({size // 1048576} МБ) — GitHub может не принять")
                shutil.copy2(v, out_dir / f"video{i}{v.suffix.lower()}")

        # ---- neuro: превью + полные версии
        elif w["kind"] == "neuro":
            if w["before"]:
                b = Image.open(w["before"])
                save_jpg(shrink(b, BEFORE_PREVIEW), out_dir / "before.jpg")
                save_jpg(shrink(b, 1400), full_dir / "before.jpg")
            for i, f in enumerate(w["afters"], 1):
                key = f"after-{i:02d}"
                src = Image.open(f)
                save_jpg(shrink(src, NEURO_PREVIEW), out_dir / f"{key}.jpg")
                save_jpg(shrink(src, 1400), full_dir / f"{key}.jpg")


# ---------------------------- HTML -------------------------------------

CSS = """
:root{--bg:#faf7f2;--card:#fff;--ink:#2f2a24;--muted:#8a8177;--line:#e8e1d6;
      --accent:#9a7b4f;--head:__HEADFONT__}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
     font:16px/1.6 -apple-system,'Segoe UI',Roboto,Arial,sans-serif}
a{color:var(--accent)}
h1,h2{font-family:var(--head);font-weight:700;line-height:1.22}
nav{position:sticky;top:0;z-index:20;background:rgba(250,247,242,.94);
    backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
nav .links{display:flex;justify-content:center;flex-wrap:wrap;gap:6px 30px;padding:14px 16px}
nav a{text-decoration:none;color:var(--ink);font-size:__NAVFONT__px;font-weight:600;white-space:nowrap}
nav a:hover{color:var(--accent)}
.hero{max-width:960px;margin:0 auto;padding:62px 20px 40px;text-align:center}
.hero h1{font-size:clamp(34px,5.5vw,58px);margin:0 0 14px}
.hero p{color:var(--muted);font-size:clamp(17px,2.2vw,21px);margin:0 auto;max-width:660px}
main{max-width:1720px;margin:0 auto;padding:8px 16px 20px}
.section{background:var(--card);border:1px solid var(--line);border-radius:18px;
         padding:34px 30px 26px;margin:0 0 36px;box-shadow:0 1px 4px rgba(60,50,30,.05)}
.section>h2{margin:0 0 6px;font-size:clamp(26px,3.4vw,38px)}
.lead{color:var(--muted);margin:0 0 4px}
.work h3{margin:14px 0 2px;font-size:19px}
.cap{color:var(--muted);margin:0 0 6px;font-size:15px;white-space:pre-line}
/* ---------- restore ---------- */
.works2{margin-top:16px}
.works2>.work{width:100%;max-width:__SLIDERW__px;margin:0 auto;padding-top:26px}
.works2>.work:first-child{padding-top:0}
.cmp{position:relative;width:100%;overflow:hidden;border-radius:12px;cursor:ew-resize;
     touch-action:none;user-select:none;-webkit-user-select:none;background:#ddd;
     box-shadow:0 2px 10px rgba(0,0,0,.09)}
.cmp .top{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.cmp .bw{position:absolute;top:0;left:0;bottom:0;overflow:hidden}
.cmp .bw img{height:100%;width:auto;max-width:none;display:block}
.cmp .bar{position:absolute;top:0;bottom:0;width:3px;background:#fff;left:50%;
          box-shadow:0 0 6px rgba(0,0,0,.4);pointer-events:none}
.cmp .knob{position:absolute;top:50%;left:50%;width:34px;height:34px;margin:-17px 0 0 -17px;
           border-radius:50%;background:#fff;box-shadow:0 1px 6px rgba(0,0,0,.35);pointer-events:none}
.cmp .lbl{position:absolute;top:10px;background:rgba(20,16,10,.5);color:#fff;font-size:12px;
          padding:3px 10px;border-radius:999px;pointer-events:none;letter-spacing:.4px}
.cmp .lbl.l{left:10px}.cmp .lbl.r{right:10px}
/* ---------- общие блоки работ ---------- */
.works1>.work{padding-top:26px}
.works1>.work:first-child{padding-top:0}
/* ---------- alive ---------- */
.alive-pic{margin:12px 0 10px;max-width:__ALIVEW__px}
.alive-pic img{width:100%;border-radius:10px;display:block;cursor:zoom-in;
               box-shadow:0 1px 6px rgba(0,0,0,.08)}
.vids{display:flex;flex-wrap:wrap;gap:18px;margin:8px 0 4px}
.vids figure{margin:0;flex:1 1 260px;max-width:__ALIVEW__px}
.vids video{width:100%;border-radius:10px;display:block;background:#000}
.vids figcaption{margin-top:6px;color:var(--muted);font-size:14px}
/* ---------- neuro ---------- */
.src-row{margin:14px 0 4px}
.src{width:__BEFOREW__px;max-width:100%;margin:0}
.src img{width:100%;border-radius:10px;display:block;cursor:zoom-in;
         box-shadow:0 1px 6px rgba(0,0,0,.08)}
.src figcaption{margin-top:6px;color:var(--muted);font-size:14px}
.neuro-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));
            gap:20px;margin-top:14px}
.neuro-grid figure{margin:0;width:100%;max-width:__NEUROW__px}
.neuro-grid img{width:100%;border-radius:10px;display:block;cursor:zoom-in;
                box-shadow:0 1px 6px rgba(0,0,0,.08)}
.neuro-grid figcaption{margin-top:8px;font-weight:600;font-size:15px}
.neuro-grid .cap{margin-top:2px}
/* ---------- контакты ---------- */
.contacts-row{display:flex;gap:14px;flex-wrap:wrap;margin-top:18px}
.btn{display:inline-block;padding:12px 24px;border-radius:999px;background:var(--ink);
     color:#fff;text-decoration:none;font-weight:600}
.btn:hover{background:var(--accent)}
.btn.alt{background:transparent;color:var(--ink);border:1px solid var(--ink)}
.btn.alt:hover{background:var(--ink);color:#fff}
/* ---------- lightbox ---------- */
#lb{position:fixed;inset:0;background:rgba(15,12,8,.9);display:none;align-items:center;
    justify-content:center;z-index:50;cursor:zoom-out}
#lb img{max-width:94vw;max-height:94vh;border-radius:6px}
footer{color:var(--muted);text-align:center;padding:26px;font-size:14px}
@media(min-width:861px){
  .works2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:34px}
  .works2>.work:nth-child(n+3){border-top:1px solid var(--line)}
}
@media(max-width:860px){
  .works2{display:block}
  .works2>.work:nth-child(n+2){border-top:1px solid var(--line)}
}
.works1>.work+.work{border-top:1px solid var(--line)}
@media(max-width:640px){.section{padding:24px 16px 18px;border-radius:14px}}
"""

JS = """
document.querySelectorAll('.cmp').forEach(function(c){
  var bw=c.querySelector('.bw'),bar=c.querySelector('.bar'),knob=c.querySelector('.knob');
  function set(x){var r=c.getBoundingClientRect();
    x=Math.max(0,Math.min(x,r.width));
    bw.style.width=x+'px';bar.style.left=x+'px';if(knob)knob.style.left=x+'px';}
  function move(e){var r=c.getBoundingClientRect();set(e.clientX-r.left);}
  c.addEventListener('pointerdown',function(e){
    c.setPointerCapture(e.pointerId);move(e);
    c.addEventListener('pointermove',move);
    c.addEventListener('pointerup',function(){c.removeEventListener('pointermove',move);},{once:true});
  });
});
var lb=document.getElementById('lb'),lbi=document.getElementById('lbi');
document.querySelectorAll('[data-full]').forEach(function(el){
  el.addEventListener('click',function(){lb.style.display='flex';lbi.src=el.getAttribute('data-full');});
});
lb.addEventListener('click',function(){lb.style.display='none';lbi.src='';});
document.addEventListener('keydown',function(e){if(e.key==='Escape')lb.style.display='none';});
"""


def esc(s):
    return html.escape(s or "")


def cmp_block(w):
    a, b = w["ar"]
    src_a = f"assets/{w['dir'].name}/after.jpg"
    src_b = f"assets/{w['dir'].name}/before.jpg" if w["before"] else src_a
    return (f'<div class="cmp" style="aspect-ratio:{a}/{b}">'
            f'<img class="top" src="{src_a}" alt="">'
            f'<div class="bw"><img src="{src_b}" alt=""></div>'
            f'<div class="bar"></div><div class="knob"></div>'
            f'<span class="lbl l">Было</span><span class="lbl r">Стало</span></div>')


def fig(img, full, caption, desc="", cls=""):
    c = f'<figcaption>{esc(caption)}'
    if desc:
        c += f'<div class="cap">{esc(desc)}</div>'
    c += "</figcaption>"
    return (f'<figure class="{cls}"><img src="{img}" data-full="{full}" alt="" loading="lazy">{c}</figure>')


def work_html(w, idx):
    name = w["dir"].name
    t, d = w["title"], w["desc"]
    head = f"<h3>{esc(t)}</h3>" + (f'<p class="cap">{esc(d)}</p>' if d else "")
    if w["kind"] == "restore":
        return f'<div class="work">{cmp_block(w)}{head}</div>'
    if w["kind"] == "alive":
        parts = []
        if w["afters"]:
            parts.append(f'<figure class="alive-pic"><img src="assets/{name}/after.jpg" '
                         f'data-full="assets/{name}/full/after.jpg" alt="" loading="lazy"></figure>')
        if w["videos"]:
            vs = []
            for i, v in enumerate(w["videos"], 1):
                vs.append(f'<figure><video controls preload="metadata" playsinline '
                          f'src="assets/{name}/video{i}{v.suffix.lower()}"></video>'
                          f'<figcaption>Вариант {i}</figcaption></figure>')
            parts.append(f'<div class="vids">{"".join(vs)}</div>')
        return f'<div class="work">{"".join(parts)}{head}</div>'
    # neuro
    parts = [head]
    if w["before"]:
        parts.append(f'<div class="src-row"><figure class="src">'
                     f'<img src="assets/{name}/before.jpg" '
                     f'data-full="assets/{name}/full/before.jpg" alt="" loading="lazy">'
                     f'<figcaption>Исходник</figcaption></figure></div>')
    items = []
    for i, f in enumerate(w["afters"], 1):
        key = f"after-{i:02d}"
        cap = w["caps"].get(f.name)
        if cap:
            capt, cdesc = cap
        elif len(w["afters"]) > 1:
            capt, cdesc = f"Вариант {i}", ""
        else:
            capt, cdesc = "", ""
        items.append(fig(f"assets/{name}/{key}.jpg", f"assets/{name}/full/{key}.jpg", capt, cdesc))
    parts.append(f'<div class="neuro-grid">{"".join(items)}</div>')
    return f'<div class="work">{"".join(parts)}</div>'


def build_html(works, font_rel):
    counts = {}
    for w in works:
        counts[w["kind"]] = counts.get(w["kind"], 0) + 1

    nav = "".join(
        f'<a href="#{sid}">{esc(NAV_LABELS[sid])}</a>'
        for sid in ("restore", "alive", "neuro", "contacts")
        if sid != "contacts" and counts.get(sid) or sid == "contacts"
    )

    body_sections = []
    for sid, stitle, lead in SECTIONS:
        items = [w for w in works if w["kind"] == sid]
        if not items:
            continue
        cards = "".join(work_html(w, i) for i, w in enumerate(items))
        cls = "works2" if sid == "restore" else "works1"
        body_sections.append(
            f'<section id="{sid}" class="section"><h2>{esc(stitle)}</h2>'
            f'<p class="lead">{esc(lead)}</p><div class="{cls}">{cards}</div></section>')

    buttons = []
    if TELEGRAM:
        buttons.append(f'<a class="btn" href="{esc(TELEGRAM)}">Написать в Telegram</a>')
    if MAX_URL:
        buttons.append(f'<a class="btn" href="{esc(MAX_URL)}">Написать в MAX</a>')
    if EMAIL:
        buttons.append(f'<a class="btn alt" href="mailto:{esc(EMAIL)}">{esc(EMAIL)}</a>')
    contacts = (f'<section id="contacts" class="section"><h2>Контакты</h2>'
                f'<p class="lead">Пришлите фото — оценю бесплатно и без обязательств.</p>'
                f'<div class="contacts-row">{"".join(buttons)}</div></section>'
                if buttons else "")

    if font_rel:
        fmt = {".ttf": "truetype", ".otf": "opentype",
               ".woff": "woff", ".woff2": "woff2"}[Path(font_rel).suffix.lower()]
        fontface = (f"@font-face{{font-family:'HeadFont';"
                    f"src:url('{font_rel}') format('{fmt}');font-display:swap;}}")
        headfont = "'HeadFont','Playfair Display',Georgia,'Times New Roman',serif"
    else:
        fontface = ""
        headfont = "Georgia,'Times New Roman',serif"

    css = (CSS.replace("__HEADFONT__", headfont)
              .replace("__FONTFACE__", fontface)
              .replace("__NAVFONT__", str(NAV_FONT_SIZE))
              .replace("__SLIDERW__", str(SLIDER_WIDTH))
              .replace("__ALIVEW__", str(ALIVE_PREVIEW))
              .replace("__NEUROW__", str(NEURO_PREVIEW))
              .replace("__BEFOREW__", str(BEFORE_PREVIEW)))
    if fontface:
        css = fontface + css

    page = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(SITE_TITLE)}</title>
<meta name="description" content="{esc(SUBTITLE)}">
<style>{css}</style>
</head>
<body>
<nav><div class="links">{nav}</div></nav>
<header class="hero"><h1>{esc(SITE_TITLE)}</h1><p>{esc(SUBTITLE)}</p></header>
<main>
{chr(10).join(body_sections)}
{contacts}
</main>
<footer>© {SITE_TITLE}</footer>
<div id="lb"><img id="lbi" alt=""></div>
<script>{JS}</script>
</body>
</html>"""
    OUT.write_text(page, encoding="utf-8")
    return page


def main():
    works = scan()
    if not works:
        sys.exit("В images/ не найдено ни одной работы.")
    print(f"Найдено работ: {len(works)}")
    for w in works:
        print(f"  [{w['kind']}] {w['dir'].name}: before={'+' if w['before'] else '-'} "
              f"after={len(w['afters'])} video={len(w['videos'])}")
    font_rel = prepare_assets(works)
    process_images(works)
    build_html(works, font_rel)
    print(f"\nГотово: {OUT} и {ASSETS}/")
    print("Проверьте index.html локально, затем: git add -A && git commit -m update && git push")


if __name__ == "__main__":
    main()

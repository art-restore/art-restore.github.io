#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build.py — генератор лендинга art-restore.github.io

Каталог images/ со структурой:

  restore-имя/   before.jpg + after.jpg             -> слайдер «до/после» (+ video1..2 при желании)
  alive-имя/     after.jpg + video1.mp4 [video2.mp4]-> фото + видео
  neuro-имя/     before.jpg (необязателен) + after-01.jpg, after-02.jpg ...
                 подписи вариантов: after-01.txt (1-я строка — подпись, остальное — описание)
                 заголовок и описание карточки: title.txt в папке

Запуск: python build.py   (результат: index.html + assets/)
"""

import html
import re
import shutil
from pathlib import Path

from PIL import Image, ImageFilter

# ============================ НАСТРОЙКИ ============================
SITE_TITLE    = "Art-Restore — реставрация и оживление фотографий"
SITE_SUBTITLE = "Реставрация • колоризация • оживление • нейрофото"

CONTACTS = [
    ("Telegram", "https://t.me/USERNAME"),
    ("MAX",      "https://max.ru/USERNAME"),
    ("E-mail",   "mailto:you@example.com"),
]

IMAGES_DIR = Path("images")
ASSETS_DIR = Path("assets")
OUTPUT     = Path("index.html")

MAX_WIDTH        = 1400   # ширина картинок на странице
MAX_WIDTH_BEFORE = 900    # исходники (before) в разделе neuro — мельче
JPEG_QUALITY     = 82
VIDEO_MAX_MB     = 100    # лимит одного файла на GitHub

SECTIONS = [
    ("restore", "Реставрация и колоризация",
     "Убираю царапины, заломы и следы времени, возвращаю естественные цвета."),
    ("alive",   "Оживление фотографий",
     "Статичный кадр превращается в живое видео: лёгкая мимика, взгляд, дыхание."),
    ("neuro",   "Нейрофото",
     "Портрет в неожиданных образах и стилях."),
]
# ===================================================================

IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VID_EXTS = {".mp4", ".mov", ".m4v", ".webm"}


def read_caption(txt_path):
    """(заголовок, описание) из txt: 1-я строка — заголовок, остальное — описание."""
    if not txt_path.exists():
        return "", ""
    lines = [l.strip() for l in txt_path.read_text(encoding="utf-8").splitlines()]
    if not lines or not lines[0]:
        return "", ""
    return lines[0], " ".join(l for l in lines[1:] if l).strip()


def find_by_stem(folder, stem):
    for p in sorted(folder.iterdir()):
        if p.is_file() and p.stem.lower() == stem and p.suffix.lower() in IMG_EXTS:
            return p
    return None


def find_afters(folder):
    found = []
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix.lower() not in IMG_EXTS:
            continue
        m = re.match(r"^(?:after|color)(?:-(\d+))?$", p.stem.lower())
        if m:
            idx = int(m.group(1)) if m.group(1) else 0
            found.append((idx, p))
    found.sort(key=lambda t: (t[0], t[1].name))
    return [p for _, p in found]


def find_videos(folder):
    found = []
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix.lower() not in VID_EXTS:
            continue
        m = re.match(r"^video(\d*)$", p.stem.lower())
        if m:
            idx = int(m.group(1)) if m.group(1) else 0
            found.append((idx, p))
    found.sort(key=lambda t: (t[0], t[1].name))
    return [p for _, p in found]


def load(path):
    return Image.open(path).convert("RGB")


def save_jpg(img, dst, max_w=MAX_WIDTH):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if img.width > max_w:
        img = img.resize((max_w, round(img.height * max_w / img.width)), Image.LANCZOS)
    img.save(dst, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return img.size


def pad_to_aspect(before, target_w, target_h):
    """Вписать before в кадр пропорций «после»; поля — размытое увеличение самой фото."""
    tb = target_w / target_h
    w, h = before.size
    if abs(w / h - tb) < 0.02:
        return before
    s_cover = max(target_w / w, target_h / h)
    bg = before.resize((round(w * s_cover), round(h * s_cover)), Image.LANCZOS)
    bx, by = (bg.width - target_w) // 2, (bg.height - target_h) // 2
    bg = bg.crop((bx, by, bx + target_w, by + target_h)).filter(ImageFilter.GaussianBlur(22))
    s_fit = min(target_w / w, target_h / h)
    fg = before.resize((round(w * s_fit), round(h * s_fit)), Image.LANCZOS)
    bg.paste(fg, ((target_w - fg.width) // 2, (target_h - fg.height) // 2))
    return bg


def scan():
    works = {key: [] for key, _, _ in SECTIONS}
    skipped = []
    for folder in sorted(IMAGES_DIR.iterdir()):
        if not folder.is_dir():
            continue
        name = folder.name
        low = name.lower()
        if low.startswith("restore-"):
            key = "restore"
        elif low.startswith("alive-"):
            key = "alive"
        elif low.startswith("neuro-"):
            key = "neuro"
        else:
            skipped.append(name)
            continue
        display = name.split("-", 1)[1] if "-" in name else name
        title, desc = read_caption(folder / "title.txt")
        afters = find_afters(folder)
        work = {
            "slug":    re.sub(r"[^\w-]", "_", name),
            "title":   title or display,
            "desc":    desc,
            "before":  find_by_stem(folder, "before"),
            "afters":  afters,
            "videos":  find_videos(folder),
            "texts":   {},
        }
        for i, ap in enumerate(afters):
            cap, d = read_caption(ap.with_suffix(".txt"))
            if cap:
                work["texts"][ap.stem.lower()] = (cap, d)
            elif len(afters) > 1:
                work["texts"][ap.stem.lower()] = ("Вариант %d" % (i + 1), "")
        works[key].append(work)
    return works, skipped


def process_images(works):
    for key in works:
        for work in works[key]:
            adir = ASSETS_DIR / work["slug"]
            adir.mkdir(parents=True, exist_ok=True)
            work["assets"] = {}
            sizes = []
            for i, ap in enumerate(work["afters"]):
                img = load(ap)
                sz = save_jpg(img, adir / ("after-%02d.jpg" % (i + 1)))
                sizes.append(sz)
                work["assets"]["after-%d" % (i + 1)] = "assets/%s/after-%02d.jpg" % (work["slug"], i + 1)
            work["after_sizes"] = sizes
            if work["before"]:
                img = load(work["before"])
                if key == "restore" and work["afters"]:
                    tw, th = sizes[0]
                    img = pad_to_aspect(img, tw, th)
                work["assets"]["before"] = "assets/%s/before.jpg" % work["slug"]
                work["before_size"] = save_jpg(img, adir / "before.jpg", max_w=MAX_WIDTH_BEFORE)
            work["video_files"] = []
            for i, vp in enumerate(work["videos"]):
                dst = adir / ("video%d%s" % (i + 1, vp.suffix.lower()))
                shutil.copy2(vp, dst)
                mb = dst.stat().st_size / 1024 / 1024
                if mb > VIDEO_MAX_MB:
                    print("  ! ВНИМАНИЕ: %s весит %.0f МБ — GitHub не примет файл >100 МБ" % (dst, mb))
                work["video_files"].append(dst.name)


esc = html.escape


def card_head(work):
    out = "<h3>%s</h3>" % esc(work["title"])
    if work["desc"]:
        out += '<p class="desc">%s</p>' % esc(work["desc"])
    return out


def videos_html(work):
    if not work["video_files"]:
        return []
    blocks = []
    many = len(work["video_files"]) > 1
    for i, vf in enumerate(work["video_files"]):
        src = "assets/%s/%s" % (work["slug"], vf)
        cap = "Вариант %d" % (i + 1) if many else ""
        cap_html = '<div class="vcap">%s</div>' % esc(cap) if cap else ""
        blocks.append(
            f'<div><video src="{src}" controls preload="metadata"></video>{cap_html}</div>'
        )
    return ['<div class="videos">' + "".join(blocks) + "</div>"]


def render_restore(work):
    parts = [card_head(work)]
    src_a = work["assets"].get("after-1")
    src_b = work["assets"].get("before")
    if src_a and src_b:
        w, h = work["after_sizes"][0]
        parts.append(
            f'<div class="ba" style="aspect-ratio:{w}/{h}">'
            f'<img class="base" src="{src_a}" alt="после">'
            f'<div class="ba-before"><img src="{src_b}" alt="до"></div>'
            f'<div class="ba-handle"><div class="ba-knob">&#8596;</div></div>'
            '<span class="ba-tag ba-tag-l">Было</span>'
            '<span class="ba-tag ba-tag-r">Стало</span>'
            "</div>"
        )
        for i in range(1, len(work["afters"])):
            src = work["assets"]["after-%d" % (i + 1)]
            parts.append(f'<figure class="extra"><img class="zoom" data-full="{src}" src="{src}" alt=""></figure>')
    elif src_a or src_b:
        src = src_a or src_b
        parts.append(f'<img class="zoom" data-full="{src}" src="{src}" alt="">')
    else:
        print("  ! В папке «%s» нет ни before, ни after — карточка пропущена" % work["title"])
        return ""
    parts += videos_html(work)
    return '<article class="card">' + "".join(parts) + "</article>"


def render_alive(work):
    parts = [card_head(work)]
    src = work["assets"].get("after-1")
    if src:
        parts.append(f'<img class="zoom" data-full="{src}" src="{src}" alt="">')
    parts += videos_html(work)
    return '<article class="card">' + "".join(parts) + "</article>"


def render_neuro(work):
    parts = [card_head(work)]
    src_b = work["assets"].get("before")
    if src_b:
        parts.append(
            '<div class="neuro-top"><figure class="neuro-before">'
            f'<img class="zoom" data-full="{src_b}" src="{src_b}" alt="исходник">'
            "<figcaption>Исходник</figcaption></figure></div>"
        )
    figs = []
    for i, ap in enumerate(work["afters"]):
        src = work["assets"]["after-%d" % (i + 1)]
        cap, d = work["texts"].get(ap.stem.lower(), ("", ""))
        cap_html = esc(cap)
        if d:
            cap_html += f' <span class="subdesc">{esc(d)}</span>'
        figs.append(
            f'<figure><img class="zoom" data-full="{src}" src="{src}" alt="">'
            f"<figcaption>{cap_html}</figcaption></figure>"
        )
    if figs:
        parts.append('<div class="neuro-grid">' + "".join(figs) + "</div>")
    elif not src_b:
        print("  ! В папке «%s» нет ни before, ни after — карточка пропущена" % work["title"])
        return ""
    parts += videos_html(work)
    return '<article class="card">' + "".join(parts) + "</article>"


RENDERERS = {"restore": render_restore, "alive": render_alive, "neuro": render_neuro}

CSS = """
:root{--bg:#f6f4f0;--ink:#2b2a28;--muted:#6f6a63;--accent:#8a5a44;--card:#fff}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;background:var(--bg);color:var(--ink);line-height:1.55}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px}
header.hero{padding:56px 0 32px;text-align:center}
h1{font-size:clamp(26px,5vw,42px);letter-spacing:.4px}
.sub{color:var(--muted);margin-top:10px}
nav{position:sticky;top:0;background:rgba(246,244,240,.93);backdrop-filter:blur(6px);border-bottom:1px solid #e6e1da;z-index:50}
nav .wrap{display:flex;gap:22px;padding:12px 20px;overflow-x:auto}
nav a{color:var(--ink);text-decoration:none;font-size:15px;white-space:nowrap}
nav a:hover{color:var(--accent)}
section{padding:44px 0 10px}
section h2{font-size:clamp(22px,3.5vw,30px);margin-bottom:6px}
section .lead{color:var(--muted);margin-bottom:24px}
.card{background:var(--card);border:1px solid #e8e3dc;border-radius:14px;padding:20px;margin-bottom:26px;box-shadow:0 1px 3px rgba(0,0,0,.04)}
.card h3{font-size:19px;margin-bottom:4px}
.card .desc{color:var(--muted);font-size:15px;margin-bottom:14px}
img{display:block;max-width:100%;height:auto}
.card > img,.extra img,.neuro-before img,.neuro-grid img{border-radius:10px;border:1px solid #e8e3dc}
.extra{margin-top:14px}
.zoom{cursor:zoom-in}
.empty{color:var(--muted);font-style:italic}
.ba{position:relative;overflow:hidden;border-radius:10px;touch-action:none;user-select:none;max-width:640px;margin:0 auto;cursor:ew-resize}
.ba img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;pointer-events:none}
.ba-before{position:absolute;inset:0;clip-path:inset(0 50% 0 0)}
.ba-handle{position:absolute;top:0;bottom:0;left:50%;width:2px;background:#fff;box-shadow:0 0 4px rgba(0,0,0,.5);pointer-events:none}
.ba-knob{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:34px;height:34px;border-radius:50%;background:#fff;box-shadow:0 1px 6px rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;color:#555;font-size:14px}
.ba-tag{position:absolute;top:10px;font-size:12px;background:rgba(0,0,0,.45);color:#fff;padding:3px 9px;border-radius:20px;letter-spacing:.5px;pointer-events:none}
.ba-tag-l{left:10px}.ba-tag-r{right:10px}
.videos{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:14px}
.videos video{width:100%;border-radius:10px;background:#000}
.vcap{font-size:13px;color:var(--muted);margin-top:4px}
.neuro-top{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap}
.neuro-before{width:280px;flex:0 0 auto}
.neuro-before figcaption,.neuro-grid figcaption{font-size:13px;color:var(--muted);margin-top:6px;text-align:center}
.neuro-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;margin-top:16px}
.neuro-grid figure{margin:0}
.neuro-grid img{width:100%}
.subdesc{display:block;font-size:12px;color:#948d84}
.btns{display:flex;gap:12px;flex-wrap:wrap;margin-top:14px}
.btn{display:inline-block;padding:11px 22px;border-radius:30px;background:var(--accent);color:#fff;text-decoration:none;font-size:15px}
.btn:hover{filter:brightness(1.08)}
footer{padding:26px 0;color:var(--muted);font-size:13px;text-align:center}
.lightbox{position:fixed;inset:0;background:rgba(20,18,16,.92);display:none;align-items:center;justify-content:center;z-index:100;cursor:zoom-out}
.lightbox.open{display:flex}
.lightbox img{max-width:94vw;max-height:94vh;border-radius:6px}
"""

JS = """
(function(){
  var lb = document.getElementById('lightbox');
  var lbImg = document.getElementById('lb-img');
  document.querySelectorAll('.zoom').forEach(function(img){
    img.addEventListener('click', function(){
      lbImg.src = img.getAttribute('data-full');
      lb.classList.add('open');
    });
  });
  lb.addEventListener('click', function(){ lb.classList.remove('open'); });
  document.addEventListener('keydown', function(e){ if(e.key === 'Escape') lb.classList.remove('open'); });

  document.querySelectorAll('.ba').forEach(function(root){
    var before = root.querySelector('.ba-before');
    var handle = root.querySelector('.ba-handle');
    var dragging = false;
    function setPct(pct){
      pct = Math.max(0, Math.min(100, pct));
      before.style.clipPath = 'inset(0 ' + (100 - pct) + '% 0 0)';
      handle.style.left = pct + '%';
    }
    function fromEvent(e){
      var r = root.getBoundingClientRect();
      setPct((e.clientX - r.left) / r.width * 100);
    }
    root.addEventListener('pointerdown', function(e){ dragging = true; root.setPointerCapture(e.pointerId); fromEvent(e); });
    root.addEventListener('pointermove', function(e){ if(dragging) fromEvent(e); });
    root.addEventListener('pointerup', function(){ dragging = false; });
    root.addEventListener('pointercancel', function(){ dragging = false; });
  });
})();
"""


def build():
    if not IMAGES_DIR.is_dir():
        print("Каталог images/ не найден — создайте его рядом с build.py и разложите папки работ.")
        return
    works, skipped = scan()
    if skipped:
        print("Пропущены папки без префикса restore-/alive-/neuro-: " + ", ".join(skipped))
    process_images(works)

    sections = []
    for key, title, lead in SECTIONS:
        cards = [c for c in (RENDERERS[key](w) for w in works[key]) if c]
        if not cards:
            cards = ['<p class="empty">Работы скоро появятся.</p>']
        sections.append(
            f'<section id="{key}"><h2>{esc(title)}</h2>'
            f'<p class="lead">{esc(lead)}</p>' + "".join(cards) + "</section>"
        )

    nav = "".join(f'<a href="#{k}">{esc(t)}</a>' for k, t, _ in SECTIONS)
    nav += '<a href="#contacts">Контакты</a>'

    btns = "".join(f'<a class="btn" href="{esc(u)}">{esc(n)}</a>' for n, u in CONTACTS)

    page = (
        '<!DOCTYPE html>\n<html lang="ru">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(SITE_TITLE)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n"
        f'<header class="hero"><div class="wrap"><h1>{esc(SITE_TITLE)}</h1>'
        f'<p class="sub">{esc(SITE_SUBTITLE)}</p></div></header>\n'
        f'<nav><div class="wrap">{nav}</div></nav>\n'
        + "".join(sections)
        + '<section id="contacts"><h2>Связаться со мной</h2>'
          '<p class="lead">Пришлите фотографию в мессенджер — обсудим задачу, я назову цену и срок.</p>'
          f'<div class="btns">{btns}</div></section>\n'
        + f'<footer><div class="wrap">{esc(SITE_TITLE)} © 2026</div></footer>\n'
        + '<div class="lightbox" id="lightbox"><img id="lb-img" alt=""></div>\n'
        + f"<script>{JS}</script>\n</body>\n</html>\n"
    )

    OUTPUT.write_text(page, encoding="utf-8")

    total = sum(len(w) for w in works.values())
    print("Готово: %s собран, работ — %d." % (OUTPUT.name, total))
    for key, title, _ in SECTIONS:
        print("  %-8s %d" % (key, len(works[key])))
    print("Подсказка: если не хотите хранить оригиналы на GitHub — добавьте в .gitignore строку images/")


if __name__ == "__main__":
    build()

#!/usr/bin/env python3
"""Автоматична перевірка статичного сайту «Новий простір».

Використовує лише стандартну бібліотеку Python.
Код завершення: 0 — усе гаразд, 1 — знайдено помилки.
"""
import json
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
DATA_JSON = ROOT / "assets" / "data" / "data.json"

REQUIRED_OG = ("og:title", "og:description", "og:image")
# Теги/атрибути, що підключають локальні файли
LINK_ATTRS = {"src", "href"}


class PageParser(HTMLParser):
    """Збирає з HTML усе, що потрібно для перевірок."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.in_title = False
        self.meta = []          # список словників атрибутів <meta>
        self.h1_count = 0
        self.images = []        # (рядок, атрибути)
        self.ids = []           # (id, рядок)
        self.refs = []          # (тег, атрибут, значення, рядок)

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        line = self.getpos()[0]
        if tag == "title":
            self.in_title = True
        elif tag == "meta":
            self.meta.append(a)
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "img":
            self.images.append((line, a))
        if "id" in a:
            self.ids.append((a["id"], line))
        for attr in LINK_ATTRS:
            if attr in a:
                self.refs.append((tag, attr, a[attr], line))

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def is_local(url):
    """True, якщо посилання вказує на локальний файл проєкту."""
    url = url.strip()
    if not url or url.startswith(("#", "data:", "mailto:", "tel:", "javascript:", "//")):
        return False
    return not urlparse(url).scheme


def check_html(errors):
    if not INDEX.is_file():
        errors.append("index.html не знайдено")
        return
    parser = PageParser()
    parser.feed(INDEX.read_text(encoding="utf-8"))

    # 1. title
    if not parser.title.strip():
        errors.append("<title> відсутній або порожній")

    # 2. meta description та Open Graph
    def meta_content(key, value):
        for m in parser.meta:
            if m.get(key, "").lower() == value:
                return m.get("content", "").strip()
        return None

    if not meta_content("name", "description"):
        errors.append('<meta name="description"> відсутній або порожній')
    for og in REQUIRED_OG:
        if not meta_content("property", og):
            errors.append(f'<meta property="{og}"> відсутній або порожній')

    # 3. рівно один <h1>
    if parser.h1_count != 1:
        errors.append(f"У index.html має бути рівно один <h1>, знайдено: {parser.h1_count}")

    # 4. alt у всіх <img>
    # Декоративні зображення (aria-hidden="true" або role="presentation")
    # за стандартами доступності мають порожній alt — для них це дозволено.
    for line, a in parser.images:
        decorative = a.get("aria-hidden", "").lower() == "true" or a.get("role", "").lower() in ("presentation", "none")
        if "alt" not in a:
            errors.append(f"Рядок {line}: <img> без атрибута alt ({a.get('src', '?')})")
        elif not a["alt"].strip() and not decorative:
            errors.append(f"Рядок {line}: <img> з порожнім alt ({a.get('src', '?')})")

    # 5. дублікати id
    counts = Counter(i for i, _ in parser.ids)
    for ident, n in counts.items():
        if n > 1:
            lines = ", ".join(str(l) for i, l in parser.ids if i == ident)
            errors.append(f'Дублікат id="{ident}" ({n} разів, рядки: {lines})')

    # 6. існування локальних файлів
    for tag, attr, value, line in parser.refs:
        if not is_local(value):
            continue
        path = unquote(urlparse(value.strip()).path)
        target = (ROOT / path.lstrip("/")).resolve() if path.startswith("/") else (INDEX.parent / path).resolve()
        if not path:
            continue
        if not target.exists():
            errors.append(f'Рядок {line}: <{tag} {attr}="{value}"> — файл не знайдено')


def check_json(errors):
    if not DATA_JSON.is_file():
        errors.append("assets/data/data.json не знайдено")
        return
    try:
        data = json.loads(DATA_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"assets/data/data.json — некоректний JSON: {exc}")
        return
    if not isinstance(data, list) or not data:
        errors.append("assets/data/data.json має містити непорожній масив відгуків")


def main():
    errors = []
    check_html(errors)
    check_json(errors)
    if errors:
        print(f"Перевірку не пройдено. Знайдено помилок: {len(errors)}")
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
        return 1
    print("Перевірку успішно пройдено: HTML, метатеги, зображення, посилання та data.json у нормі.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

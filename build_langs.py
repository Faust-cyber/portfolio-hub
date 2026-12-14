import datetime
import json
from pathlib import Path
from bs4 import BeautifulSoup

DOMAIN = "https://ruslan-dev.is-a.dev/"
TARGET_LANGS = ("uk", "pl")
ALL_LANGS = ("en", "uk", "pl")

TITLE_KEYS = ("meta_title", "page_title", "title")
DESC_KEYS = ("meta_description", "description")
OG_TITLE_KEYS = ("og_title", "meta_title", "page_title", "title")

RELATIVE_EXACT = {"styles.css", "app.js", "llms.txt"}
RELATIVE_PREFIXES = ("demos/",)


def get_first_value(lang_dict: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = lang_dict.get(key)
        if value:
            return value
    return None


def lang_url(base_url: str, lang: str) -> str:
    return f"{base_url}/" if lang == "en" else f"{base_url}/{lang}/"


def rewrite_relative_path(value: str) -> str:
    if value in RELATIVE_EXACT or value.startswith(RELATIVE_PREFIXES):
        return f"../{value}"
    return value


def build_lang_page(
    template_html: str,
    lang: str,
    lang_dict: dict[str, str],
    base_url: str,
) -> str:
    soup = BeautifulSoup(template_html, "html.parser")

    # 2. <html lang="uk|pl" data-fixed-lang="uk|pl">
    html_tag = soup.find("html")
    if html_tag is not None:
        html_tag["lang"] = lang
        html_tag["data-fixed-lang"] = lang

    # 1. Замінюємо innerHTML для елементів з data-i18n
    for el in soup.find_all(attrs={"data-i18n": True}):
        key = el.get("data-i18n")
        if key in lang_dict:
            el.clear()
            fragment = BeautifulSoup(lang_dict[key], "html.parser")
            for child in list(fragment.contents):
                el.append(child)

    # 3. Оновлюємо meta, title, canonical, og:url та hreflang у <head>
    head = soup.find("head")
    page_url = lang_url(base_url, lang)

    if head is not None:
        title_text = get_first_value(lang_dict, TITLE_KEYS)
        if title_text and head.title:
            head.title.string = title_text

        desc_text = get_first_value(lang_dict, DESC_KEYS)
        meta_desc = head.find("meta", attrs={"name": "description"})
        if desc_text and meta_desc is not None:
            meta_desc["content"] = desc_text

        og_title_text = get_first_value(lang_dict, OG_TITLE_KEYS)
        meta_og_title = head.find("meta", attrs={"property": "og:title"})
        if og_title_text and meta_og_title is not None:
            meta_og_title["content"] = og_title_text

        meta_og_url = head.find("meta", attrs={"property": "og:url"})
        if meta_og_url is not None:
            meta_og_url["content"] = page_url

        canonical = head.find("link", attrs={"rel": "canonical"})
        if canonical is not None:
            canonical["href"] = page_url
        else:
            canonical = soup.new_tag("link", rel="canonical", href=page_url)
            head.append(canonical)

        # Видаляємо попередні hreflang, якщо були, і додаємо актуальні
        for existing in head.find_all("link", attrs={"rel": "alternate", "hreflang": True}):
            existing.decompose()

        insert_after = canonical
        for hreflang, target in (
            ("en", "en"),
            ("uk", "uk"),
            ("pl", "pl"),
            ("x-default", "en"),
        ):
            alt_link = soup.new_tag(
                "link",
                rel="alternate",
                hreflang=hreflang,
                href=lang_url(base_url, target),
            )
            insert_after.insert_after(alt_link)
            insert_after.insert_after("\n  ")
            insert_after = alt_link

    # 4. Виправляємо відносні шляхи для сторінок у підпапках (/uk/, /pl/)
    for tag in soup.find_all(href=True):
        tag["href"] = rewrite_relative_path(tag["href"])

    for tag in soup.find_all(src=True):
        tag["src"] = rewrite_relative_path(tag["src"])

    return str(soup)


def generate_sitemap(base_url: str) -> str:
    today = datetime.date.today().isoformat()
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for lang in ALL_LANGS:
        lines.extend(
            [
                "  <url>",
                f"    <loc>{lang_url(base_url, lang)}</loc>",
                f"    <lastmod>{today}</lastmod>",
                "  </url>",
            ]
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    base_url = DOMAIN.rstrip("/")

    template_html = (base_dir / "index.html").read_text(encoding="utf-8")
    translations = json.loads((base_dir / "translations.json").read_text(encoding="utf-8"))

    for lang in TARGET_LANGS:
        out_dir = base_dir / lang
        out_dir.mkdir(parents=True, exist_ok=True)
        html_out = build_lang_page(
            template_html=template_html,
            lang=lang,
            lang_dict=translations.get(lang, {}),
            base_url=base_url,
        )
        (out_dir / "index.html").write_text(html_out, encoding="utf-8")
        print(f"Generated: {lang}/index.html")

    sitemap_xml = generate_sitemap(base_url)
    (base_dir / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")
    print("Generated: sitemap.xml")


if __name__ == "__main__":
    main()

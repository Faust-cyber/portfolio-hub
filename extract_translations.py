import json
import re
from pathlib import Path


LANGS = ("en", "uk", "pl")
LINE_RE = re.compile(r'^\s*([A-Za-z0-9_]+)\s*:\s*(["\'])(.*)\2\s*,?\s*$')


def extract_brace_block(text: str, open_brace_idx: int) -> str:
    """Return content inside {...} starting at open_brace_idx, ignoring braces in strings."""
    depth = 0
    quote = None
    escaped = False

    for i in range(open_brace_idx, len(text)):
        ch = text[i]
        if escaped:
            escaped = False
            continue
        if quote is not None:
            if ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ('"', "'", "`"):
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx + 1 : i]

    raise ValueError("Unclosed brace block while parsing app.js")


def parse_js_string(quoted_value: str) -> str:
    """Parse a JS double- or single-quoted string literal using json.loads."""
    if quoted_value.startswith('"'):
        return json.loads(quoted_value)

    # Normalize single-quoted JS string literal into a valid JSON double-quoted string.
    inner = quoted_value[1:-1]
    out = ['"']
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" and i + 1 < len(inner):
            nxt = inner[i + 1]
            if nxt == "'":
                out.append("'")
            elif nxt == '"':
                out.append('\\"')
            else:
                out.append("\\" + nxt)
            i += 2
            continue
        if ch == '"':
            out.append('\\"')
        else:
            out.append(ch)
        i += 1
    out.append('"')
    return json.loads("".join(out))


def extract_translations(source_text: str) -> dict[str, dict[str, str]]:
    match = re.search(r"\bTRANSLATIONS\s*=\s*\{", source_text)
    if not match:
        raise ValueError("TRANSLATIONS object not found in app.js")

    translations_body = extract_brace_block(source_text, match.end() - 1)
    result: dict[str, dict[str, str]] = {}

    for lang in LANGS:
        lang_match = re.search(rf"(?m)^\s*{lang}\s*:\s*\{{", translations_body)
        if not lang_match:
            result[lang] = {}
            continue

        lang_body = extract_brace_block(translations_body, lang_match.end() - 1)
        lang_dict: dict[str, str] = {}

        for line in lang_body.splitlines():
            line_match = LINE_RE.match(line)
            if not line_match:
                continue
            key, quote, raw_inner = line_match.groups()
            quoted_literal = f"{quote}{raw_inner}{quote}"
            lang_dict[key] = parse_js_string(quoted_literal)

        result[lang] = lang_dict

    return result


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    app_js_path = base_dir / "app.js"
    output_path = base_dir / "translations.json"

    source_text = app_js_path.read_text(encoding="utf-8")
    translations = extract_translations(source_text)

    output_path.write_text(
        json.dumps(translations, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("Key counts:")
    for lang in LANGS:
        print(f"  {lang}: {len(translations[lang])}")

    all_keys: list[str] = []
    seen: set[str] = set()
    for lang in LANGS:
        for key in translations[lang]:
            if key not in seen:
                seen.add(key)
                all_keys.append(key)

    print("\nMissing keys:")
    any_missing = False
    for lang in LANGS:
        missing = [k for k in all_keys if k not in translations[lang]]
        if missing:
            any_missing = True
            print(f"  {lang}: {', '.join(missing)}")
    if not any_missing:
        print("  None (all languages have identical keys).")


if __name__ == "__main__":
    main()

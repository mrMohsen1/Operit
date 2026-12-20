#!/usr/bin/env python3
"""Report Persian Android resource coverage and validate locale wiring."""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "app/src/main/res"
EN_FILE = RES / "values-en/strings.xml"
FA_DIR = RES / "values-fa"
LOCALE_CONFIG = RES / "xml/locales_config.xml"
LOCALE_UTILS = ROOT / "app/src/main/java/com/ai/assistance/operit/util/LocaleUtils.kt"
MANIFEST = ROOT / "localization/fa-translated-android-keys.txt"
ANDROID_NAME = "{http://schemas.android.com/apk/res/android}name"
PLACEHOLDER = re.compile(r"(?<!%)%(?!%)(?:\d+\$)?[-+# 0,(<]*\d*(?:\.\d+)?[a-zA-Z]|\{[A-Za-z0-9_]+\}")


def resource_map(path: Path) -> dict[str, tuple[str, str]]:
    root = ET.parse(path).getroot()
    result: dict[str, tuple[str, str]] = {}
    for element in root:
        if element.tag not in {"string", "plurals", "string-array", "integer-array"}:
            continue
        name = element.get("name")
        if not name:
            continue
        value = "".join(element.itertext())
        result[name] = (element.tag, value)
    return result


def main() -> int:
    errors: list[str] = []
    notes: list[str] = []

    if not EN_FILE.is_file():
        print(f"ERROR: English source does not exist: {EN_FILE}")
        return 2
    if not FA_DIR.is_dir():
        print(f"ERROR: Persian resource directory does not exist: {FA_DIR}")
        return 2

    try:
        english = resource_map(EN_FILE)
    except (ET.ParseError, OSError) as exc:
        print(f"ERROR: could not parse English resources: {exc}")
        return 2

    persian: dict[str, tuple[str, str]] = {}
    duplicates: list[str] = []
    parsed_files = 0
    for path in sorted(FA_DIR.glob("*.xml")):
        try:
            current = resource_map(path)
            parsed_files += 1
        except (ET.ParseError, OSError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")
            continue
        for key, value in current.items():
            if key in persian:
                duplicates.append(key)
            persian[key] = value

    if duplicates:
        errors.append("Duplicate Persian resource keys: " + ", ".join(sorted(set(duplicates))))

    unknown = sorted(set(persian) - set(english))
    if unknown:
        errors.append("Persian keys absent from English source: " + ", ".join(unknown[:40]))

    missing = sorted(set(english) - set(persian))
    if "logcat_mediastore_save_failed" in set(english) or "logcat_mediastore_save_failed" in set(persian):
        notes.append(f"DEBUG logcat membership: english={'logcat_mediastore_save_failed' in english}, persian={'logcat_mediastore_save_failed' in persian}")
    placeholder_mismatches: list[str] = []
    type_mismatches: list[str] = []
    for key in sorted(set(english) & set(persian)):
        en_type, en_value = english[key]
        fa_type, fa_value = persian[key]
        if en_type != fa_type:
            type_mismatches.append(key)
            continue
        if Counter(PLACEHOLDER.findall(en_value)) != Counter(PLACEHOLDER.findall(fa_value)):
            placeholder_mismatches.append(key)

    if type_mismatches:
        errors.append("Resource type mismatches: " + ", ".join(type_mismatches))
    if placeholder_mismatches:
        errors.append("Placeholder mismatches: " + ", ".join(placeholder_mismatches[:80]))

    try:
        locale_root = ET.parse(LOCALE_CONFIG).getroot()
        registered = {node.get(ANDROID_NAME) for node in locale_root}
        if "fa" not in registered:
            errors.append("Persian locale 'fa' is not registered in locales_config.xml")
    except (ET.ParseError, OSError) as exc:
        errors.append(f"Could not parse locale config: {exc}")

    try:
        locale_source = LOCALE_UTILS.read_text(encoding="utf-8")
        if 'const val PERSIAN = "fa"' not in locale_source:
            errors.append("LocaleUtils does not declare the Persian language code")
        if 'Language(LanguageCodes.PERSIAN, "Persian", "فارسی")' not in locale_source:
            errors.append("LocaleUtils does not expose Persian in the language picker")
        if "LanguageCodes.PERSIAN" not in locale_source or "LanguageCodes.ENGLISH" not in locale_source:
            errors.append("LocaleUtils fallback configuration for Persian requires review")
    except OSError as exc:
        errors.append(f"Could not read LocaleUtils: {exc}")

    if MANIFEST.is_file():
        manifest_keys = {
            line.strip()
            for line in MANIFEST.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        actual_keys = set(persian)
        if manifest_keys != actual_keys:
            errors.append(
                "Translation key manifest differs from resource files "
                f"(manifest={len(manifest_keys)}, resources={len(actual_keys)})"
            )
    else:
        errors.append("Persian translation key manifest is missing")

    total = len(english)
    translated = len(set(english) & set(persian))
    percent = (translated / total * 100.0) if total else 100.0

    print("Persian Android localization report")
    print(f"English source keys: {total}")
    print(f"Persian translated keys: {translated}")
    print(f"Remaining keys (English fallback): {len(missing)}")
    print(f"Coverage: {percent:.2f}%")
    print(f"Persian XML files checked: {parsed_files}")
    print(f"Placeholder mismatches: {len(placeholder_mismatches)}")
    print(f"Duplicate keys: {len(set(duplicates))}")

    if missing:
        notes.append("Untranslated keys use Android locale fallback (English where available).")
        notes.append("Missing English keys: " + ", ".join(missing))
        notes.append("Missing keys repr: " + repr(missing))
        notes.append("Missing key codepoints: " + repr([[hex(ord(ch)) for ch in key] for key in missing]))
    if unknown:
        notes.append("Unknown Persian keys: " + ", ".join(unknown))
    for note in notes:
        print(f"NOTE: {note}")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print("Persian localization integrity checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

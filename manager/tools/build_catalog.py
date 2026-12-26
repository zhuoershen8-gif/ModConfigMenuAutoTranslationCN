from __future__ import annotations

"""Build the manager's compact catalog from the verified runtime inventory.

The game snapshot is used only at development time. The generated
``data/catalog.json`` is bundled with the desktop manager, while the editable
user dictionary stays a plain TSV shared with the BepInEx plugin.
"""

import argparse
import base64
import json
import re
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
MANAGER = HERE.parent
ROOT = MANAGER.parent.parent
HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
ORDER = {"section": 0, "name": 1, "description": 2, "option": 3}


def unesc(s: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            c = s[i + 1]
            if c == "t":
                out.append("\t")
                i += 2
                continue
            if c == "r":
                out.append("\r")
                i += 2
                continue
            if c == "n":
                out.append("\n")
                i += 2
                continue
            if c == "\\":
                out.append("\\")
                i += 2
                continue
            if c == "u" and s.startswith("\\u001e", i):
                out.append("\x1e")
                i += 6
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def b64(s: str) -> str:
    return base64.b64decode(s, validate=True).decode("utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--inventory", type=Path, default=None,
        help="运行时导出的 runtime_inventory.tsv（开发机快照，不随源码仓库分发）",
    )
    ap.add_argument("--translations", type=Path, default=ROOT / "plugin" / "translations.tsv")
    ap.add_argument("--output", type=Path, default=MANAGER / "data" / "catalog.json")
    args = ap.parse_args()
    if args.inventory is None:
        ap.error("请用 --inventory 指定运行时导出的 runtime_inventory.tsv")

    translations: dict[tuple[str, str], str] = {}
    for line in args.translations.read_text(encoding="utf-8").splitlines():
        kind, source, target = line.split("\t")
        translations[(kind, b64(source))] = b64(target)
    if len(translations) != 1215:
        raise SystemExit(f"unexpected translation count: {len(translations)}")

    rows: list[dict] = []
    for line in args.inventory.read_text(encoding="utf-8-sig").splitlines()[1:]:
        parts = list(map(unesc, line.split("\t")))
        if len(parts) != 7:
            raise SystemExit(f"bad inventory row: {len(parts)} fields")
        guid, plugin, typ, category, name, description, options = parts
        rows.append(
            {
                "guid": guid,
                "plugin": plugin,
                "category": category,
                "name": name,
                "description": description,
                "options": [x for x in options.split("\x1e") if x],
            }
        )

    # A text is in scope only when it actually needs English -> Chinese work.
    # Preserving the runtime's already-Chinese strings is intentional: the
    # manager shows those modules as "原生中文", not as missing translations.
    def translatable(text: str) -> bool:
        return bool(text) and not HAN.search(text)

    module_fields: dict[str, list[tuple[str, str]]] = defaultdict(list)
    module_names: dict[str, str] = {}
    module_rows: dict[str, int] = defaultdict(int)
    for row in rows:
        guid = row["guid"]
        module_names[guid] = row["plugin"]
        module_rows[guid] += 1
        values: list[tuple[str, str]] = [
            ("section", row["category"]),
            ("name", row["name"]),
            ("description", row["description"]),
        ] + [("option", x) for x in row["options"]]
        for kind, source in values:
            if translatable(source) and (kind, source) not in module_fields[guid]:
                module_fields[guid].append((kind, source))

    all_keys = set(translations)
    seen_module_keys: set[tuple[str, str]] = set()
    for values in module_fields.values():
        seen_module_keys.update(values)
    if seen_module_keys != all_keys:
        missing = sorted(all_keys - seen_module_keys)[:10]
        extra = sorted(seen_module_keys - all_keys)[:10]
        raise SystemExit(f"translation/inventory mismatch missing={missing!r} extra={extra!r}")

    palette = [
        "#0f8f78", "#127b9a", "#2e6fb2", "#5566b8", "#6f58a8",
        "#b55673", "#c16a4d", "#b2862f", "#578d45", "#2f958e",
        "#3c78a8", "#925aa3", "#b35f44", "#537b65",
    ]
    modules = []
    order = sorted(module_names, key=lambda g: (-len(module_fields[g]), -module_rows[g], module_names[g].lower()))
    for i, guid in enumerate(order):
        fields = sorted(module_fields[guid], key=lambda x: (ORDER[x[0]], x[1]))
        modules.append(
            {
                "guid": guid,
                "name": module_names[guid],
                "accent": palette[i % len(palette)],
                "config_rows": module_rows[guid],
                "candidate_keys": [list(x) for x in fields],
            }
        )

    entries = []
    for (kind, source), target in sorted(
        translations.items(),
        key=lambda item: (
            next(i for i, m in enumerate(modules) if [item[0][0], item[0][1]] in m["candidate_keys"]),
            ORDER[item[0][0]],
            item[0][1],
        ),
    ):
        owners = [m["guid"] for m in modules if [kind, source] in m["candidate_keys"]]
        entries.append({"kind": kind, "source": source, "translation": target, "modules": owners})

    result = {
        "format": 1,
        "product": "Xymphony的BepInEx汉化",
        "plugin_version": "1.0.261225.2",
        "module_count": len(modules),
        "entry_count": len(entries),
        "modules": modules,
        "entries": entries,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"modules": len(modules), "entries": len(entries), "bytes": args.output.stat().st_size}, ensure_ascii=False))


if __name__ == "__main__":
    main()

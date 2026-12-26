from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRANSLATIONS = HERE / "translations"
RUNTIME = HERE / "runtime_analysis.json"
REPORT = HERE / "translation_qa.json"
# In the authoring tree the inputs live under .tools/bbex-full and the built
# table goes to build/. In this source repository the files are adjacent.
if HERE.name == "bbex-full":
    OUT = HERE.parent.parent / "build" / "bbex-config-zh-full" / "translations.tsv"
else:
    OUT = HERE / "translations.tsv"
HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")

DESC_FILES = [f"descriptions-{i}.json" for i in range(1, 4)]
NAME_FILES = [f"names-{i}.json" for i in range(1, 5)]
DRAFT_FILE = TRANSLATIONS / "draft-options.json"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> int:
    runtime = read_json(RUNTIME)
    unique = runtime["unique"]
    options = runtime["options"]
    rows = runtime["rows"]

    desc: dict[str, str] = {}
    for i in range(1, 4):
        p = TRANSLATIONS / f"draft-descriptions-{i}.json"
        obj = read_json(p)
        if not isinstance(obj, dict):
            raise SystemExit(f"{p}: not a JSON object")
        for k, v in obj.items():
            if k in desc:
                raise SystemExit(f"duplicate description key in drafts: {k!r}")
            desc[k] = v
        print(f"{p.name}: {len(obj)}")

    names: dict[str, str] = {}
    for i in range(1, 5):
        p = TRANSLATIONS / f"draft-names-{i}.json"
        obj = read_json(p)
        if not isinstance(obj, dict):
            raise SystemExit(f"{p}: not a JSON object")
        for k, v in obj.items():
            if k in names:
                raise SystemExit(f"duplicate name/section key in drafts: {k!r}")
            names[k] = v
        print(f"{p.name}: {len(obj)}")

    options_map = read_json(DRAFT_FILE)
    if not isinstance(options_map, dict):
        raise SystemExit("options: not a JSON object")
    print(f"options: {len(options_map)}")

    # Inputs must equal the runtime inventory exactly.
    desc_expected = {t for t, meta in unique.items() if "description" in meta["kinds"]}
    name_expected = {t for t, meta in unique.items() if "description" not in meta["kinds"]}
    option_expected = set(options)
    errors = []
    if set(desc) != desc_expected:
        errors.append(("description keys mismatch", sorted(desc_expected - set(desc))[:5], sorted(set(desc) - desc_expected)[:5]))
    if set(names) != name_expected:
        errors.append(("name/section keys mismatch", sorted(name_expected - set(names))[:5], sorted(set(names) - name_expected)[:5]))
    if set(options_map) != option_expected:
        errors.append(("option keys mismatch", sorted(option_expected - set(options_map))[:5], sorted(set(options_map) - option_expected)[:5]))
    for block_name, block in (("descriptions", desc), ("names", names), ("options", options_map)):
        empty = [k for k, v in block.items() if not isinstance(v, str) or not v]
        if empty:
            errors.append((f"{block_name}: empty values", empty[:5], []))
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1

    # Build full display dictionaries. A text can technically be both a name and a description.
    # In that case the description batch is authoritative and the same display translation is used for both roles.
    records: list[tuple[str, str, str]] = []
    seen_records: set[tuple[str, str]] = set()
    for text, meta in unique.items():
        if HAN.search(text):
            continue
        tr = desc.get(text)
        if tr is None:
            tr = names.get(text)
        if tr is None:
            raise SystemExit(f"missing translation for runtime text: {text!r}")
        for kind in meta["kinds"]:
            if (kind, text) in seen_records:
                continue
            seen_records.add((kind, text))
            records.append((kind, text, tr))
    for text in options:
        if HAN.search(text):
            continue
        if ("option", text) in seen_records:
            continue
        seen_records.add(("option", text))
        records.append(("option", text, options_map[text]))

    # Coverage against every non-Chinese runtime field.
    runtime_counts = {
        "category": sum(1 for r in rows if r["category"] and not HAN.search(r["category"])),
        "name": sum(1 for r in rows if r["name"] and not HAN.search(r["name"])),
        "description": sum(1 for r in rows if r["description"] and not HAN.search(r["description"])),
        "option": sum(1 for r in rows for o in r["options"] if o and not HAN.search(o)),
    }
    by_kind = defaultdict(dict)
    for kind, src, dst in records:
        by_kind[kind][src] = dst
    covered = {"section": 0, "name": 0, "description": 0, "option": 0}
    for r in rows:
        for fld, kind in (("category", "section"), ("name", "name"), ("description", "description")):
            if r[fld] and not HAN.search(r[fld]) and r[fld] in by_kind[kind]:
                covered[kind] += 1
        for o in r["options"]:
            if o and not HAN.search(o) and o in by_kind["option"]:
                covered["option"] += 1
    print("runtime non-Chinese counts:", runtime_counts)
    print("covered counts:", covered)
    if sum(covered.values()) != sum(runtime_counts.values()):
        raise SystemExit("coverage mismatch")

    # QA: placeholder / newline / leading-trailing whitespace preservation and suspicious lengths.
    placeholder_re = re.compile(r"\{[A-Za-z0-9_+.\-]+\}|%[0-9]+\$?[sdif]|%[sdif]|</?[^>]+>|`[^`]+`")
    flagged = []
    for kind, src, dst in records:
        if kind in ("name", "description") and not HAN.search(dst):
            flagged.append({"type": "unchanged_proper_name", "kind": kind, "source": src[:160], "translation": dst})
        if kind == "option" and src == dst:
            flagged.append({"type": "option_kept", "kind": kind, "source": src[:160], "translation": dst})
        if src.startswith(" ") != dst.startswith(" ") or src.endswith(" ") != dst.endswith(" "):
            flagged.append({"type": "edge_whitespace", "kind": kind, "source": src[:160], "translation": dst})
        if src.count("\n") != dst.count("\n"):
            flagged.append({"type": "newline_count", "kind": kind, "source": src[:160], "translation": dst})
        sp = sorted(placeholder_re.findall(src))
        dp = sorted(placeholder_re.findall(dst))
        if sp != dp:
            flagged.append({"type": "placeholder", "kind": kind, "source": sp, "translation": dp, "text": src[:160]})
        if kind == "description":
            ratio = len(dst) / max(1, len(src))
            if ratio < 0.16 or ratio > 1.3:
                flagged.append({"type": "length_ratio", "kind": kind, "ratio": round(ratio, 2), "source": src[:160], "translation": dst[:200]})
        if kind in ("name", "section") and len(dst) > 72:
            flagged.append({"type": "long_label", "kind": kind, "length": len(dst), "source": src[:160], "translation": dst})

    # Shared short labels / conflicts (mirrors the C# fallback).
    shared: dict[str, str] = {}
    conflicts: set[str] = set()
    for kind in ("option", "name", "section"):
        for src, dst in by_kind[kind].items():
            if src == dst or not HAN.search(dst):
                continue
            if src in conflicts:
                continue
            if src in shared and shared[src] != dst:
                del shared[src]
                conflicts.add(src)
            else:
                shared[src] = dst

    OUT.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for kind, src, dst in sorted(records, key=lambda x: (["section", "name", "description", "option"].index(x[0]), x[1])):
        lines.append("\t".join((kind, base64.b64encode(src.encode("utf-8")).decode("ascii"), base64.b64encode(dst.encode("utf-8")).decode("ascii"))))
    OUT.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))

    summary = {
        "bundle": OUT.name,
        "bundle_sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
        "record_counts": {k: len(v) for k, v in by_kind.items()},
        "record_total": len(records),
        "runtime_non_chinese_rows": runtime_counts,
        "covered_rows": covered,
        "unmatched_rows": {
            "category": runtime_counts["category"] - covered["section"],
            "name": runtime_counts["name"] - covered["name"],
            "description": runtime_counts["description"] - covered["description"],
            "option": runtime_counts["option"] - covered["option"],
        },
        "shared_label_count": len(shared),
        "shared_conflict_count": len(conflicts),
        "shared_conflicts": sorted(conflicts),
        "flag_counts": dict(sorted((k, sum(1 for x in flagged if x["type"] == k)) for k in {x["type"] for x in flagged})),
        "flags": flagged,
    }
    REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("flags", "shared_conflicts", "bundle")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

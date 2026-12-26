from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .workspace import KIND_NAMES, KINDS, user_escape, user_unescape


TRANSFER_HEADER = ["类型", "英文原文", "中文译文", "来源", "所属模组GUID"]
SOURCE_LABELS = {"base": "内置审校", "user": "用户覆盖", "auto": "自动待复核", "pending": "未翻译"}
IMPORT_MODE_LABELS = {
    "safe": "仅补全未翻译 / 自动待复核（推荐）",
    "reviewed": "可覆盖内置审校，但保留我的用户覆盖",
    "all": "全部采用导入译文（包括覆盖我的用户覆盖）",
}
IMPORT_MODES = tuple(IMPORT_MODE_LABELS)
_ALLOWED_ORIGINS = {
    "safe": {"pending", "auto"},
    "reviewed": {"pending", "auto", "base"},
    "all": {"pending", "auto", "base", "user"},
}
_KIND_BY_LABEL = {KIND_NAMES[k]: k for k in KINDS}
_HEADER_ALIASES = {
    "kind": {"kind", "类型", "词条类型"},
    "source": {"source", "英文原文", "原文"},
    "translation": {"translation", "中文译文", "译文"},
}
_COLOR_TAGS = re.compile(
    r"</?(?:color|size|b|i|u|s|material|quad)(?:\s*=[^>]*)?>", re.IGNORECASE
)
_BRACE_TOKENS = re.compile(r"\{[^{}\r\n]+\}")
_PRINTF_TOKENS = re.compile(r"%(?:\d+\$)?[-+#0]*\d*(?:\.\d+)?[diouxXeEfFgGcsp]")


@dataclass
class ImportPreview:
    path: str
    rows: list[dict]

    @property
    def total_rows(self) -> int:
        return len(self.rows)

    def summary(self, include_warnings: bool = False) -> dict[str, int]:
        out = {"new": 0, "update": 0, "same": 0, "conflict": 0, "invalid": 0, "warnings": 0, "importable": 0}
        for row in self.rows:
            status = row["status"]
            if status in out:
                out[status] += 1
            if row["warning"]:
                out["warnings"] += 1
            if status in ("new", "update") and (include_warnings or not row["warning"]):
                out["importable"] += 1
        return out

    def updates(self, include_warnings: bool = False) -> dict[tuple[str, str], str]:
        out: dict[tuple[str, str], str] = {}
        for row in self.rows:
            if row["status"] not in ("new", "update"):
                continue
            if row["warning"] and not include_warnings:
                continue
            out[(row["kind"], row["source"])] = row["target"]
        return out


def placeholder_tokens(text: str) -> Counter[tuple[str, str]]:
    """Extract formatting tokens that a translation normally must preserve."""
    tokens: Counter[tuple[str, str]] = Counter()
    for match in _COLOR_TAGS.finditer(text):
        tokens[("tag", match.group(0).lower())] += 1
    for match in _BRACE_TOKENS.finditer(text):
        tokens[("token", match.group(0))] += 1
    for match in _PRINTF_TOKENS.finditer(text):
        tokens[("token", match.group(0))] += 1
    return tokens


def placeholder_warnings(source: str, target: str) -> str:
    src = placeholder_tokens(source)
    dst = placeholder_tokens(target)
    if src == dst:
        return ""
    missing = list((src - dst).elements())
    extra = list((dst - src).elements())
    parts: list[str] = []
    if missing:
        parts.append("译文缺少 " + "、".join(v for _, v in missing[:5]))
    if extra:
        parts.append("译文多出 " + "、".join(v for _, v in extra[:5]))
    return "占位符/颜色标签不一致：" + "；".join(parts)


def export_translation_file(path: Path, entries: list[dict]) -> int:
    """Write an Excel-friendly UTF-8 TSV that Round-trips through the importer."""
    path = Path(path)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(TRANSFER_HEADER)
        for entry in entries:
            writer.writerow(
                [
                    KIND_NAMES.get(entry["kind"], entry["kind"]),
                    user_escape(entry["source"]),
                    user_escape(entry["translation"] or ""),
                    SOURCE_LABELS.get(entry["origin"], entry["origin"]),
                    ",".join(entry.get("modules") or []),
                ]
            )
    return len(entries)


def _read_records(path: Path) -> list[list[str]]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("文件不是 UTF-8 编码；请另存为 UTF-8 后再导入") from exc
    lines = text.splitlines(keepends=True)
    start = 0
    while start < len(lines):
        stripped = lines[start].lstrip("\ufeff").strip()
        if not stripped or stripped.startswith("#"):
            start += 1
        else:
            break
    data = "".join(lines[start:])
    if not data.strip():
        raise ValueError("文件中没有可导入的内容")
    records: list[list[str]] = []
    try:
        reader = csv.reader(io.StringIO(data, newline=""), delimiter="\t", quotechar='"')
        for row in reader:
            if not row or not any(cell.strip() for cell in row):
                continue
            if len(row) == 1 and row[0].lstrip("\ufeff").lstrip().startswith("#"):
                continue
            records.append(row)
    except csv.Error as exc:
        raise ValueError(f"无法解析 TSV：{exc}") from exc
    return records


def _header_map(row: list[str]) -> dict[str, int] | None:
    normalized = [cell.strip().lower() for cell in row]
    result: dict[str, int] = {}
    for field, aliases in _HEADER_ALIASES.items():
        for index, cell in enumerate(normalized):
            if cell in {alias.lower() for alias in aliases}:
                result[field] = index
                break
    if len(result) == 3:
        return result
    return None


def _classify(origin: str, current: str | None, target: str, mode: str) -> tuple[str, str]:
    if current == target:
        return "same", "与当前译文一致，无需导入"
    if origin in _ALLOWED_ORIGINS[mode]:
        return ("new" if origin == "pending" else "update"), "将写入用户词库"
    if origin == "user":
        return "conflict", "已有用户覆盖；当前方式保留你的现有译文"
    if origin == "base":
        return "conflict", "已有内置审校；当前方式保留内置译文"
    return "conflict", "当前方式不覆盖此来源"


def preview_import(path: Path, current_map: dict[tuple[str, str], dict], mode: str = "safe") -> ImportPreview:
    """Parse a transfer/native user TSV and classify every row for review."""
    if mode not in IMPORT_MODES:
        raise ValueError("未知导入方式")
    path = Path(path)
    records = _read_records(path)
    if not records:
        raise ValueError("文件中没有可导入的内容")
    header = _header_map(records[0])
    data = records[1:] if header is not None else records
    if header is None and not (len(records[0]) == 3 and _parse_kind(records[0][0]) in KINDS):
        raise ValueError("无法识别文件格式：请导入管理器导出的 TSV，或 3 列用户词库")
    indices = header or {"kind": 0, "source": 1, "translation": 2}
    rows: list[dict] = []
    for offset, record in enumerate(data, start=2 if header is not None else 1):
        row = {
            "line": offset,
            "kind": "",
            "source": "",
            "target": "",
            "current": None,
            "origin": "",
            "status": "invalid",
            "warning": "",
            "detail": "",
        }
        rows.append(row)
        try:
            kind_raw = record[indices["kind"]].strip()
            source_raw = record[indices["source"]]
            target_raw = record[indices["translation"]]
        except IndexError:
            row["detail"] = "列数不足：必须包含类型、英文原文和中文译文"
            continue
        kind = _parse_kind(kind_raw)
        source = user_unescape(source_raw)
        target = user_unescape(target_raw).replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        row["kind"], row["source"], row["target"] = kind or kind_raw, source, target
        if kind not in KINDS:
            row["detail"] = "类型无效：仅允许 分组 / 名称 / 说明 / 选项"
            continue
        if not source:
            row["detail"] = "英文原文为空"
            continue
        if not target.strip():
            row["detail"] = "中文译文为空"
            continue
        current = current_map.get((kind, source))
        if current is None:
            row["detail"] = "词条不在当前词库中（原文或类型不匹配）"
            continue
        row["current"] = current["translation"]
        row["origin"] = current["origin"]
        status, detail = _classify(current["origin"], current["translation"], target, mode)
        row["status"], row["detail"] = status, detail
        warning = placeholder_warnings(source, target)
        row["warning"] = warning

    # Only the last occurrence of a key participates in an import.
    last_index: dict[tuple[str, str], int] = {}
    for index, row in enumerate(rows):
        if row["status"] != "invalid":
            last_index[(row["kind"], row["source"])] = index
    occurrence_count = Counter((row["kind"], row["source"]) for row in rows if row["status"] != "invalid")
    for index, row in enumerate(rows):
        if row["status"] == "invalid":
            continue
        key = (row["kind"], row["source"])
        if last_index[key] != index:
            row["status"] = "invalid"
            row["detail"] = "文件内重复词条：已由后面同一原文的行覆盖"
            row["warning"] = ""
        elif occurrence_count[key] > 1:
            row["warning"] = (row["warning"] + "；" if row["warning"] else "") + "文件内重复词条：仅采用最后一行"
    return ImportPreview(path=str(path), rows=rows)


def _parse_kind(value: str) -> str:
    cleaned = value.strip()
    lowered = cleaned.lower()
    if lowered in KINDS:
        return lowered
    return _KIND_BY_LABEL.get(cleaned, "")

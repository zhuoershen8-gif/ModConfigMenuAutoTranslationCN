"""Offline English -> Simplified Chinese helper for BetterBepInEx ConfigZh.

The process is deliberately tiny and one-shot: the game plugin starts it with
BelowNormal priority after a config rebuild, it translates only unknown rows,
merges them into translations.auto.tsv atomically, writes status.json, and exits.
No network code is present.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def atomic_write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(data, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def write_status(path: Path | None, **fields) -> None:
    if path is None:
        return
    fields.setdefault("updated", now_iso())
    atomic_write(path, json.dumps(fields, ensure_ascii=False, indent=2) + "\n")


def b64(value: str) -> str:
    return base64.b64decode(value, validate=True).decode("utf-8")


def load_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8-sig").splitlines()


COMMON = {
    "enabled": "已启用", "disabled": "已禁用", "enable": "启用", "disable": "禁用",
    "on": "开启", "off": "关闭", "yes": "是", "no": "否", "auto": "自动",
    "manual": "手动", "default": "默认", "true": "是", "false": "否", "none": "无",
    "custom": "自定义", "random": "随机", "always": "始终", "never": "从不",
    "toggle": "切换", "hold": "按住", "press": "按下", "immediate": "立即",
    "low": "低", "medium": "中", "high": "高", "maximum": "最大", "minimum": "最小",
    "normal": "正常", "easy": "简单", "hard": "困难", "expert": "专家",
    "light": "亮色", "dark": "暗色", "size": "大小", "width": "宽度",
    "height": "高度", "opacity": "不透明度", "color": "颜色", "colour": "颜色",
    "language": "语言", "font": "字体", "scale": "缩放", "delay": "延迟",
    "duration": "持续时间", "distance": "距离", "speed": "速度",
}

# Common statistical-MT errors seen on this small Opus model.  These are applied
# only to free text after placeholder-protected terms have been restored.
REPAIRS = [
    ("交易商", "商人"), ("贸易商", "商人"), ("貿易商", "商人"),
    ("盔甲", "护甲"), ("裝甲", "护甲"), ("装甲", "护甲"),
    ("后座力", "后坐力"), ("後座力", "后坐力"), ("反冲力", "后坐力"),
    ("弹夹", "弹匣"), ("彈夾", "弹匣"), ("雜誌", "弹匣"),
    ("突袭", "战局"), ("突襲", "战局"),
    ("老板", "首领"), ("老闆", "首领"),
    ("拾荒者", "Scav"), ("人体工程学", "人体工学"), ("人體工程學", "人体工学"),
    ("人体工效学", "人体工学"), ("提取点", "撤离点"), ("提取點", "撤离点"),
    ("疏散点", "撤离点"), ("藏身之处", "藏身处"), ("藏身之處", "藏身处"),
    ("隱藏處", "藏身处"), ("隐藏处", "藏身处"), ("庇护所", "藏身处"),
]


def is_identity(text: str) -> bool:
    """Conservatively keep non-language/technical option values untouched."""
    s = text.strip()
    if not s or not re.search(r"[A-Za-z]", s):
        return True
    if len(s) <= 1:
        return True
    if re.search(r"[\u3400-\u9fff]", s):
        return True
    if s.lower() in COMMON:
        return False
    if re.fullmatch(r"(?i)(?:https?://|www\.)\S+", s):
        return True
    # Version/range/percent values, paths, key chords, printf-style formats.
    if re.fullmatch(r"[0-9eExXa-fA-F.+\-~%/_ ]+", s):
        return True
    if re.search(r"[\\/]", s) and not re.search(r"\s", s):
        return True
    if re.search(r"\b(?:Ctrl|Shift|Alt|F\d{1,2}|Num\d|Mouse\d)\b", s, re.I) and re.fullmatch(r"[A-Za-z0-9 +\-_/.,;:]+", s):
        return True
    if re.fullmatch(r"[%{<][A-Za-z0-9_.:$\- ]+[%}>]", s):
        return True
    # Code identifiers / acronyms / mixed letter+number tokens are not prose.
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:+%\-]*", s):
        if re.search(r"\d", s) or "_" in s or "." in s or ":" in s:
            return True
        if s.isupper() and len(s) >= 2:
            return True
        # BodyArmorColor-style identifiers, but not ordinary Titlecase words.
        if re.search(r"[a-z][A-Z]", s):
            return True
    return False


class Glossary:
    def __init__(self, path: Path):
        self.by_kind: dict[str, list[tuple[re.Pattern, str, int]]] = {}
        grouped: dict[str, list[tuple[str, str, int]]] = {}
        for line in load_lines(path):
            if not line.strip() or line.startswith("#"):
                continue
            if line.split("\t")[:3] == ["english", "chinese", "kinds"]:
                continue
            p = line.split("\t")
            if len(p) < 3:
                continue
            en, zh, kinds = p[0].strip(), p[1], p[2]
            if not en or not zh:
                continue
            ks = [k.strip().lower() for k in kinds.split(",")] if kinds.strip() != "*" else ["*"]
            # Long phrases first, on every kind list (including the wildcard).
            for k in ks:
                grouped.setdefault(k, []).append((en, zh, len(en)))
        for kind, entries in grouped.items():
            entries.sort(key=lambda x: -len(x[0]))
            self.by_kind[kind] = [
                (re.compile(r"(?<![A-Za-z])" + re.escape(en).replace(r"\ ", r"\s+") + r"(?![A-Za-z])", re.IGNORECASE), zh, i)
                for i, (en, zh, _) in enumerate(entries)
            ]
        self.total = sum(1 for line in load_lines(path) if line.strip() and not line.startswith("#"))

    def protect(self, text: str, kind: str, base: int) -> tuple[str, list[tuple[int, str]]]:
        return self._replace_with_values(text, kind, base)

    def _replace_with_values(self, text: str, kind: str, base: int) -> tuple[str, list[tuple[int, str]]]:
        entries = self.by_kind.get(kind, []) + self.by_kind.get("*", [])
        out: list[str] = []
        pos = last = used = 0
        vals: list[tuple[int, str]] = []
        while pos < len(text):
            best = None
            for rx, zh, _ in entries:
                m = rx.match(text, pos)
                if m and (best is None or m.end() > best[1].end()):
                    best = (rx, m, zh)
            if best is not None and best[1].end() > pos:
                _, m, zh = best
                out.append(text[last:m.start()])
                idx = base + used
                out.append("{" + str(idx) + "}")
                vals.append((idx, zh))
                used += 1
                last = m.end()
                pos = m.end()
            else:
                pos += 1
        out.append(text[last:])
        return "".join(out), vals


class Engine:
    def __init__(self, model_dir: Path, glossary_path: Path, threads: int, beam: int):
        import ctranslate2
        import sentencepiece as spm
        self.ct = ctranslate2.Translator(
            str(model_dir), device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=max(1, threads),
        )
        self.src = spm.SentencePieceProcessor(model_file=str(model_dir / "source.spm"))
        self.tgt = spm.SentencePieceProcessor(model_file=str(model_dir / "target.spm"))
        self.glossary = Glossary(glossary_path)
        self.beam = beam
        self.placeholder_failures = 0
        self.fallbacks = 0
        self.repairs = 0
        self.terms_protected = 0

    def translate_many(self, texts: list[str]) -> list[str]:
        if not texts:
            return []
        # The model was trained with this target-language tag.
        all_tokens = [
            [">>cmn_Hans<<"] + self.src.encode(t, out_type=str) + ["</s>"]
            for t in texts
        ]
        results: list[str] = []
        for start in range(0, len(all_tokens), 16):
            chunk = all_tokens[start:start + 16]
            try:
                got = self.ct.translate_batch(
                    chunk, beam_size=self.beam, max_batch_size=16,
                    max_input_length=440, max_decoding_length=512,
                )
            except TypeError:
                got = self.ct.translate_batch(chunk, beam_size=self.beam, max_batch_size=16)
            for item in got:
                results.append(self.tgt.decode_pieces(item.hypotheses[0]).strip())
        return results

    def repair(self, text: str) -> str:
        for bad, good in REPAIRS:
            if bad in text:
                text = text.replace(bad, good)
                self.repairs += 1
        # Clean artefacts commonly produced by the SentencePiece target around CJK.
        text = re.sub(r"[ \t]+([，。！？；：、）】》])", r"\1", text)
        text = re.sub(r"([（【《])[ \t]+", r"\1", text)
        text = re.sub(r"(?<=[\u3400-\u9fff])[ \t]+(?=[\u3400-\u9fff])", "", text)
        # The small model sometimes emits ASCII punctuation surrounded by
        # spaces inside Chinese prose ("弹匣 , 并").  Once a term has been
        # restored its Chinese neighbour is a reliable signal: use full-width
        # punctuation there, while leaving ordinary Latin text and numbers
        # alone.
        cjk_end = r"(?<=[\u3400-\u9fff”’）】》])"
        for ascii_mark, cjk_mark in ((",", "，"), (";", "；"), (":", "："),
                                     ("!", "！"), ("?", "？")):
            text = re.sub(cjk_end + r"[ \t]*" + re.escape(ascii_mark) + r"[ \t]*",
                          cjk_mark, text)
        text = re.sub(cjk_end + r"[ \t]*\.[ \t]*(?=[\u3400-\u9fff”’）】》]|$)",
                      "。", text)
        return text.strip()

    @staticmethod
    def protect_format(text: str, base: int) -> tuple[str, list[tuple[int, str]]]:
        """Hide original config placeholders as the same numeric sentinels."""
        pattern = re.compile(
            r"\{\s*(?:[A-Za-z_]\w*:\w+|\w+)(?:,\s*-?\d+)?(?::[^{}]+)?\s*\}"
            r"|%[-+0# ]*\d*(?:\.\d+)?[sdif]|%\(\w+\)[sdif]"
            r"|\[[A-Za-z_][\w .:-]{0,24}\]"
        )
        vals: list[tuple[int, str]] = []
        parts: list[str] = []
        pos = 0
        for m in pattern.finditer(text):
            # Bracketed prose such as [Optional] is not a format placeholder.
            token_text = m.group(0)
            if token_text.startswith("[") and not re.fullmatch(r"\[[A-Za-z_]\w*(?::[A-Za-z0-9_-]+)?\]", token_text):
                continue
            idx = base + len(vals)
            vals.append((idx, token_text))
            parts.append(text[pos:m.start()])
            parts.append("{" + str(idx) + "}")
            pos = m.end()
        parts.append(text[pos:])
        return "".join(parts), vals

    def restore(self, text: str, vals: list[tuple[int, str]]) -> tuple[str, bool]:
        mapping = dict(vals)
        found: set[int] = set()
        # Normalise the usual tiny-model punctuation damage around a sentinel:
        # {700} / [700} / {700] / (700) / full-width braces / "700".
        text = text.replace("｛", "{").replace("｝", "}").replace("【", "[").replace("】", "]")
        text = re.sub(r"[\[\(\{]\s*(\d{3})\s*[\)\]\}]?", r"{\1}", text)

        def sub(m):
            i = int(m.group(1))
            if i not in mapping:
                return m.group(0)
            if i in found:
                return ""
            found.add(i)
            return mapping[i]

        out = re.sub(r"\{\s*(\d{3})\s*\}", sub, text)
        # Some short outputs lose just the braces; accept a unique bare id.
        for i in sorted(set(mapping) - found):
            pat = re.compile(r"(?<!\d)" + str(i) + r"(?!\d)")
            m = pat.search(out)
            if m:
                found.add(i)
                out = out[:m.start()] + mapping[i] + out[m.end():]
        ok = found == set(mapping)
        # Remove stray braces left over from known sentinels.
        if ok:
            for i in mapping:
                out = out.replace("{" + str(i) + "}", "").replace(str(i), mapping[i])
        return out, ok

    def translate_one(self, source: str, kind: str) -> tuple[str, str]:
        """Returns (translation, mode). mode: ok/fallback/identity."""
        stripped = source.strip()
        if is_identity(source):
            return source, "identity"
        if stripped.lower() in COMMON:
            return COMMON[stripped.lower()], "ok"
        lead = source[:len(source) - len(source.lstrip())]
        trail = source[len(source.rstrip()):]
        base = 700
        # Leave the source's own {0}/{term0}/%s placeholders in place: in the
        # real-corpus test the model copied those best when not token-substituted
        # (substituting {0}% caused \ and punctuation loops).
        protected, vals = self.glossary.protect(stripped, kind, base)
        if vals:
            self.terms_protected += len(vals)
            raw = self.translate_many([protected])[0]
            restored, ok = self.restore(raw, vals)
            if ok:
                return lead + self.repair(restored) + trail, "ok"
            self.placeholder_failures += 1
            # Fallback: translate the original wording, then apply common error
            # repairs. This deliberately favours a complete sentence over a
            # broken sentence with corrupted placeholders.
            self.fallbacks += 1
            raw = self.translate_many([stripped])[0]
            if not raw or not re.search(r"[\u3400-\u9fff]", raw):
                return source, "fallback-kept"
            return lead + self.repair(raw) + trail, "fallback"
        # No glossary term or format placeholder: an ordinary single pass.
        raw = self.translate_many([stripped])[0]
        if not raw or not re.search(r"[\u3400-\u9fff]", raw):
            return source, "fallback-kept"
        return lead + self.repair(raw) + trail, "ok"


def read_request(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in load_lines(path):
        line = line.strip("\r\n")
        if not line or line.startswith("#"):
            continue
        p = line.split("\t")
        if len(p) != 2:
            raise ValueError("request row is not 2 columns")
        kind, source = b64(p[0]), b64(p[1])
        kind = kind.strip().lower()
        if kind not in {"name", "section", "description", "option"} or not source.strip():
            continue
        if (kind, source) not in seen:
            seen.add((kind, source))
            rows.append((kind, source))
    return rows


def read_cache(path: Path) -> dict[tuple[str, str], str]:
    cache: dict[tuple[str, str], str] = {}
    for line in load_lines(path):
        if not line or line.startswith("#"):
            continue
        p = line.split("\t")
        if len(p) != 3:
            continue
        try:
            k = b64(p[0]).strip().lower()
            if k not in {"name", "section", "description", "option"}:
                continue
            cache[(k, b64(p[1]))] = b64(p[2])
        except Exception:
            continue
    return cache


def write_cache(path: Path, cache: dict[tuple[str, str], str]) -> None:
    lines = [
        "\t".join(base64.b64encode(part.encode("utf-8")).decode("ascii") for part in (k, s, t))
        for (k, s), t in sorted(cache.items())
    ]
    atomic_write(path, "\n".join(lines) + ("\n" if lines else ""))


def resolve_assets(args: argparse.Namespace) -> tuple[Path, Path]:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else base.parent
    if args.model:
        model = Path(args.model)
    else:
        model = base / "model"
        if not (model / "model.bin").is_file():
            model = exe_dir / "models" / "opus-mt-en-zh-ct2-int8"
        if not (model / "model.bin").is_file():
            model = base.parent / "models" / "opus-mt-en-zh-ct2-int8"
    if args.glossary:
        gloss = Path(args.glossary)
    else:
        gloss = base / "glossary.tsv"
        if not gloss.is_file():
            gloss = exe_dir / "translator_assets" / "glossary.tsv"
        if not gloss.is_file():
            gloss = base.parent / "translator_assets" / "glossary.tsv"
    return model, gloss


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline ConfigZh translator")
    ap.add_argument("--request", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--status", required=True)
    ap.add_argument("--model")
    ap.add_argument("--glossary")
    ap.add_argument("--threads", type=int, default=max(1, min(8, (os.cpu_count() or 4) // 2)))
    ap.add_argument("--beam", type=int, default=4)
    args = ap.parse_args(argv)
    request_path, cache_path, status_path = Path(args.request), Path(args.cache), Path(args.status)
    started = time.time()
    try:
        rows = read_request(request_path)
        cache = read_cache(cache_path)
        pending = [(k, s) for k, s in rows if (k, s) not in cache]
        write_status(status_path, state="running", total=len(rows), pending=len(pending), pid=os.getpid())
        if pending:
            model, gloss = resolve_assets(args)
            if not (model / "model.bin").is_file():
                raise FileNotFoundError(f"model not found: {model}")
            if not gloss.is_file():
                raise FileNotFoundError(f"glossary not found: {gloss}")
            engine = Engine(model, gloss, args.threads, args.beam)
            changed = 0
            kept = 0
            mode_counts: dict[str, int] = {}
            for kind, source in pending:
                translation, mode = engine.translate_one(source, kind)
                mode_counts[mode] = mode_counts.get(mode, 0) + 1
                if translation == source:
                    kept += 1
                else:
                    changed += 1
                cache[(kind, source)] = translation
                # Persist incremental progress; if the game exits mid-way the
                # next run can skip translations already completed.
                if (changed + kept) % 5 == 0:
                    write_cache(cache_path, cache)
            write_cache(cache_path, cache)
            write_status(
                status_path, state="done", total=len(rows), pending_initial=len(pending),
                translated=changed, retained=kept, modes=mode_counts,
                terms_protected=engine.terms_protected, placeholder_failures=engine.placeholder_failures,
                raw_fallbacks=engine.fallbacks, post_repairs=engine.repairs,
                elapsed_ms=int((time.time() - started) * 1000),
            )
        else:
            write_status(status_path, state="done", total=len(rows), pending_initial=0,
                         translated=0, retained=0, elapsed_ms=int((time.time() - started) * 1000))
        return 0
    except Exception as ex:
        write_status(status_path, state="failed", error=str(ex),
                     detail=traceback.format_exc()[-3000:], elapsed_ms=int((time.time() - started) * 1000))
        print(traceback.format_exc(), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

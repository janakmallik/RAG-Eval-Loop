#!/usr/bin/env python3
"""Chunk FastAPI docs (2 versions) + discussions into corpus/chunks.jsonl."""

import hashlib
import json
import os
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

import tiktoken

ENC = tiktoken.get_encoding("cl100k_base")
TARGET = 400
OVERLAP = 40
HARD_MAX = 1200
CHUNKING_VERSION = "v1"

ROOT = Path(__file__).resolve().parents[1]
DOC_DIRS = {
    "0.115.0": ROOT / "corpus/fastapi-docs-0.115.0/docs",
    "0.165.0": ROOT / "corpus/fastapi-docs-0.165.0/docs",
}
DISCUSSIONS = ROOT / "corpus/discussions.jsonl"
OUT = ROOT / "corpus/chunks.jsonl"
CFG_OUT = ROOT / "corpus/chunking_config.json"
TMP_OUT = ROOT / "corpus/.chunks.jsonl.tmp"


def ntok(s):
    return len(ENC.encode(s, disallowed_special=()))


def slug(s, maxlen=40):
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s[:maxlen] or "x"


def stable_id(prefix, key, maxlen=8):
    h = hashlib.sha1(key.encode()).hexdigest()[:maxlen]
    return f"{prefix}_{h}"


# ---------- Markdown parsing ----------
FENCE_OPEN = re.compile(r"^(\s*)(```+|~~~+)\s*(\S*)\s*$")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def is_fence_close(line, fence):
    stripped = line.strip()
    return stripped.startswith(fence)


def strip_frontmatter(text):
    """Remove YAML frontmatter delimited by --- ... --- at file start."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            after = text.find("\n", end + 4)
            if after != -1:
                return text[after + 1 :]
    return text


def parse_markdown_blocks(text):
    """Yield (heading_path_list, atomic_block) where block is either
    a fenced code block (untouched) or a plain text paragraph."""
    lines = text.split("\n")
    stack = []
    buf = []
    in_fence = False
    fence_marker = ""
    for ln in lines:
        if not in_fence:
            m = FENCE_OPEN.match(ln)
            if m:
                if buf:
                    yield (list(stack), "\n".join(buf).strip())
                    buf = []
                in_fence = True
                fence_marker = m.group(2)[:3]
                buf = [ln]
                continue
            h = HEADING.match(ln)
            if h:
                if buf:
                    yield (list(stack), "\n".join(buf).strip())
                    buf = []
                level = len(h.group(1))
                title = h.group(2).strip()
                stack = [x for x in stack if x[0] < level]
                stack.append((level, title))
                continue
        else:
            buf.append(ln)
            if is_fence_close(ln, fence_marker):
                yield (list(stack), "\n".join(buf).strip())
                buf = []
                in_fence = False
                fence_marker = ""
    if buf:
        yield (list(stack), "\n".join(buf).strip())
    # If we ended inside an unclosed fence, flush anyway
    if in_fence and buf:
        yield (list(stack), "\n".join(buf).strip())


def path_str(stack):
    return " > ".join(t for _, t in stack) if stack else ""


def pack_blocks(blocks):
    """Pack atomic blocks into chunks; never split a fenced code block."""
    chunks = []
    cur_parts, cur_headings, cur_tok = [], [], 0
    for heading_stack, block in blocks:
        if not block.strip():
            continue
        bt = ntok(block)
        is_code = block.lstrip().startswith(("```", "~~~"))
        hpath = path_str(heading_stack)

        if is_code:
            # Atomic — never split. Flush current if adding would exceed target.
            if cur_parts and cur_tok + bt > TARGET:
                chunks.append((cur_headings[:1], "\n\n".join(cur_parts)))
                cur_parts, cur_headings, cur_tok = [], [], 0
            cur_parts.append(block)
            cur_headings.append(hpath)
            cur_tok += bt
            # Code block alone can exceed target — that's fine, it's atomic.
            continue

        if bt > TARGET:
            # Plain text too big — split by paragraph/sentence/line
            if cur_parts:
                chunks.append((cur_headings, "\n\n".join(cur_parts)))
                cur_parts, cur_headings, cur_tok = [], [], 0
            for sub in split_text(block, TARGET, OVERLAP):
                chunks.append(([hpath], sub))
            continue

        if cur_parts and cur_tok + bt > TARGET:
            chunks.append((cur_headings, "\n\n".join(cur_parts)))
            tail = tail_tokens(cur_parts, OVERLAP)
            cur_parts = [tail] if tail else []
            cur_headings = [hpath] if tail else []
            cur_tok = ntok(tail) if tail else 0

        cur_parts.append(block)
        cur_headings.append(hpath)
        cur_tok += bt

    if cur_parts:
        chunks.append((cur_headings, "\n\n".join(cur_parts)))
    return chunks


def split_text(text, target, overlap):
    """Fallback splitter: paragraph -> sentence -> line -> token."""
    for splitter in [split_by_paragraph, split_by_sentence, split_by_line]:
        pieces = splitter(text, target, overlap)
        if all(ntok(p) <= target * 1.2 for p in pieces) or splitter == split_by_line:
            return pieces
    # Last resort: hard token split
    toks = ENC.encode(text, disallowed_special=())
    out = []
    step = target - overlap
    for i in range(0, len(toks), step):
        out.append(ENC.decode(toks[i : i + target]))
    return out


def split_by_paragraph(text, target, overlap):
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    return _greedy(paras, "\n\n", target, overlap)


def split_by_sentence(text, target, overlap):
    sents = re.split(r"(?<=[.!?])\s+", text)
    return _greedy(sents, " ", target, overlap)


def split_by_line(text, target, overlap):
    lines = text.split("\n")
    return _greedy(lines, "\n", target, overlap)


def _greedy(parts, sep, target, overlap):
    out, buf, tok = [], [], 0
    for p in parts:
        pt = ntok(p)
        if tok + pt > target and buf:
            out.append(sep.join(buf))
            tail = tail_tokens(buf, overlap)
            buf = [tail] if tail else []
            tok = ntok(tail) if tail else 0
        buf.append(p)
        tok += pt
    if buf:
        out.append(sep.join(buf))
    return out


def tail_tokens(parts, n):
    if not parts:
        return ""
    # Skip trailing code blocks when computing overlap
    safe = [p for p in parts if not p.lstrip().startswith(("```", "~~~"))]
    if not safe:
        return (
            ""  # all code, no safe overlap — better to have no overlap than broken code
        )
    joined = "\n\n".join(safe)
    toks = ENC.encode(joined, disallowed_special=())
    if len(toks) <= n:
        return joined
    return ENC.decode(toks[-n:])


# ---------- Emit ----------
stats = Counter()
token_lengths = []
doc_chunk_count = Counter()
disc_chunk_count = Counter()
malformed = []


def emit(
    doc_id, source_type, version, heading, source_path, text, chunk_index, extra=None
):
    stripped = text.strip()
    if not stripped:
        stats["empty"] += 1
        return
    # Prepend heading context for searchability
    prefixed = f"{heading}\n\n{stripped}" if heading else stripped
    tc = ntok(prefixed)
    if tc > HARD_MAX:
        stats["oversized"] += 1
    if not heading:
        stats["no_heading"] += 1
    chunk_id = f"{doc_id}_{chunk_index:04d}"
    record = {
        "chunk_id": chunk_id,
        "document_id": doc_id,
        "source_type": source_type,
        "version": version,
        "heading": heading,
        "source_path": source_path,
        "chunk_index": chunk_index,
        "token_count": tc,
        "text": prefixed,
    }
    if extra:
        record.update(extra)
    out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
    stats["total"] += 1
    token_lengths.append(tc)
    if source_type == "doc":
        doc_chunk_count[version] += 1
    else:
        disc_chunk_count["discussions"] += 1


# ---------- Pre-validation ----------
for v, d in DOC_DIRS.items():
    if not d.exists():
        sys.exit(f"Missing docs dir for {v}: {d}")
if not DISCUSSIONS.exists():
    sys.exit(f"Missing discussions: {DISCUSSIONS}")

# Write to temp, rename on success
with open(TMP_OUT, "w") as out_f:
    # Docs
    for version, docdir in DOC_DIRS.items():
        for md in sorted(docdir.rglob("*.md")):
            rel = md.relative_to(docdir)
            readable = slug(rel.with_suffix("").as_posix())
            hashed = stable_id("", rel.as_posix())
            doc_id = f"fastapi_{version.replace('.', '')}_{readable}_{hashed}"
            text = md.read_text(encoding="utf-8", errors="replace")
            text = strip_frontmatter(text)
            blocks = list(parse_markdown_blocks(text))
            if not blocks:
                # Fallback: naive split by blank lines (loses heading hierarchy)
                blocks = [
                    ([], p)
                    for p in re.split(r"\n\s*\n", text)
                    if p.strip() and len(p.strip()) > 20
                ]
                if blocks:
                    stats["fallback_used"] += 1
                else:
                    stats["parse_empty"] += 1
                    print(f"WARN: no blocks from {version}/{rel}", file=sys.stderr)
            chunks = pack_blocks(blocks)
            for i, (heading_stack, body) in enumerate(chunks):
                heading = " > ".join(dict.fromkeys([h for h in heading_stack if h]))
                emit(doc_id, "doc", version, heading, str(rel), body, i)

    # Discussions
    seen_numbers = set()
    for line_no, line in enumerate(open(DISCUSSIONS), start=1):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            malformed.append((line_no, "invalid JSON"))
            continue
        num = d.get("number")
        title = d.get("title", "").strip()
        body = d.get("answer", "").strip()
        if not num or not title or not body:
            malformed.append((line_no, f"missing fields: number={num}"))
            continue
        if num in seen_numbers:
            malformed.append((line_no, f"duplicate number {num}"))
            continue
        seen_numbers.add(num)
        doc_id = f"discussion_{num}"
        full = f"# {title}\n\n{body}"
        extra = {
            "discussion_number": num,
            "discussion_url": d.get("url"),
            "created_at": d.get("created_at"),
        }
        if ntok(full) <= TARGET:
            emit(
                doc_id,
                "discussion",
                "discussions",
                title,
                f"discussions.jsonl#{num}",
                full,
                0,
                extra,
            )
        else:
            for i, sub in enumerate(split_text(full, TARGET, OVERLAP)):
                emit(
                    doc_id,
                    "discussion",
                    "discussions",
                    title,
                    f"discussions.jsonl#{num}",
                    sub,
                    i,
                    extra,
                )

# Atomic rename
os.replace(TMP_OUT, OUT)

# Config
json.dump(
    {
        "tokenizer": "cl100k_base",
        "target_tokens": TARGET,
        "overlap_tokens": OVERLAP,
        "hard_max_tokens": HARD_MAX,
        "chunking_version": CHUNKING_VERSION,
    },
    open(CFG_OUT, "w"),
    indent=2,
)

# ---------- Stats ----------
print(f"total chunks: {stats['total']}")
print(f"  doc chunks by version: {dict(doc_chunk_count)}")
print(f"  discussion chunks: {dict(disc_chunk_count)}")
print(f"  empty chunks: {stats['empty']}")
print(f"  oversized (> {HARD_MAX}): {stats['oversized']}")
print(f"  chunks without heading: {stats['no_heading']}")
print(f"  malformed discussion records: {len(malformed)}")
print(f"  doc files producing zero blocks: {stats['parse_empty']}")
for ln, reason in malformed[:10]:
    print(f"    line {ln}: {reason}")
if token_lengths:
    print(
        f"token stats: mean={statistics.mean(token_lengths):.1f} "
        f"median={statistics.median(token_lengths):.1f} "
        f"min={min(token_lengths)} max={max(token_lengths)} "
        f"p90={statistics.quantiles(token_lengths, n=10)[8]:.0f} "
        f"p95={statistics.quantiles(token_lengths, n=20)[18]:.0f}"
    )
print(f"output: {OUT}")
print(f"config: {CFG_OUT}")

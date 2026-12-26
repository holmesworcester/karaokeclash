"""Merge multiple separate .oke arrangements into one valid, editable .oke text."""
import re

import oke


_CHART_RE = re.compile(r'^(\w+)\s*=\s*chart\s+"([a-z0-9-]+)"$')
_IMPORT_RE = re.compile(r'^import\s+([\w-]+)\s+from\s+"([^"]+)"$')
_LIST_RE = re.compile(r'^list\s+(\w+)$')
_CHOICE_RE = re.compile(r'^\?\s+(\w+)\s*=\s*(\w+)$')
_SOUND_RE = re.compile(r'^sound\s+([\w-]+)$')
_LEAD_RE = re.compile(r'^A\s+leads\b')
_MIC_RE = re.compile(r'^([BCD](?:\s*\+\s*[BCD])*)\s+(?:loops?|sings?)\b')
_CHOICE_USE_RE = re.compile(r'\$([A-Za-z_]\w*)')


def _comment_block(header, block):
    lines = [f"// {header}"]
    for line in block.splitlines():
        lines.append(line if line.lstrip().startswith("//") else f"// {line}")
    return "\n".join(lines)


def _split_blocks(text):
    """Split .oke text into top-level statements, keeping indented continuations and attached comments together."""
    blocks = []
    cur = []
    has_code = False
    for raw in (text or "").splitlines():
        stripped = raw.strip()
        if not stripped:
            if cur:
                blocks.append("\n".join(cur))
                cur = []
                has_code = False
            continue
        if oke.is_metadata_line(raw):
            continue
        indented = raw.startswith((" ", "\t"))
        is_comment = stripped.startswith("//")
        if not indented and not is_comment and has_code:
            blocks.append("\n".join(cur))
            cur = [raw]
            has_code = True
            continue
        cur.append(raw)
        if not is_comment:
            has_code = True
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def _first_code_line(block):
    for line in block.splitlines():
        s = line.strip()
        if s and not s.startswith("//"):
            return s
    return ""


def merge_oke_texts(entries):
    """Combine 2+ (title, text) arrangements into one parseable .oke text.

    Keeps the first arrangement's `A leads` and any non-overlapping B/C/D parts
    active, deduplicates shared declarations and tags, and preserves colliding
    leads or mic parts as commented blocks so nothing is silently lost.
    """
    tags = []
    seen_tags = set()
    decls = {}       # (kind, name) -> exact block text
    decl_blocks = []
    list_decls = []    # (list_name, label, block)
    choice_decls = []  # (choice_name, list_name, label, block)
    part_blocks = []
    claimed_mics = set()
    used_choices = set()
    primary_lead = None
    alt_blocks = []

    for title, text in entries:
        label = (title or "Arrangement").strip()
        try:
            meta = oke.metadata(text or "")
        except ValueError:
            meta = {"tags": []}
        for tag in meta.get("tags", ()):
            key = tag.casefold()
            if key not in seen_tags:
                seen_tags.add(key)
                tags.append(tag)

        for block in _split_blocks(text):
            code = _first_code_line(block)
            if not code:
                continue

            if m := _CHART_RE.fullmatch(code):
                key = ("chart", m[1])
                if key not in decls:
                    decls[key] = block
                    decl_blocks.append(block)
                elif decls[key] != block:
                    alt_blocks.append(_comment_block(f"From {label} (alternate chart {m[1]}):", block))
                continue

            if m := _IMPORT_RE.fullmatch(code):
                kind = "sound" if m[2].endswith(".sound") else "import"
                key = (kind, m[1])
                if key not in decls:
                    decls[key] = block
                    decl_blocks.append(block)
                elif decls[key] != block:
                    alt_blocks.append(_comment_block(f"From {label} (alternate import {m[1]}):", block))
                continue

            if m := _SOUND_RE.fullmatch(code):
                key = ("sound", m[1])
                if key not in decls:
                    decls[key] = block
                    decl_blocks.append(block)
                elif decls[key] != block:
                    alt_blocks.append(_comment_block(f"From {label} (alternate sound {m[1]}):", block))
                continue

            if m := _LIST_RE.fullmatch(code):
                key = ("list", m[1])
                if key not in decls:
                    decls[key] = block
                    list_decls.append((m[1], label, block))
                elif decls[key] != block:
                    alt_blocks.append(_comment_block(f"From {label} (alternate list {m[1]}):", block))
                continue

            if m := _CHOICE_RE.fullmatch(code):
                key = ("choice", m[1])
                if key not in decls:
                    decls[key] = block
                    choice_decls.append((m[1], m[2], label, block))
                elif decls[key] != block:
                    alt_blocks.append(_comment_block(f"From {label} (alternate choice {m[1]}):", block))
                continue

            if _LEAD_RE.match(code):
                if primary_lead is None:
                    primary_lead = block
                elif primary_lead != block:
                    alt_blocks.append(_comment_block(f"From {label} (alternate lead):", block))
                continue

            if m := _MIC_RE.match(code):
                mics = set(re.findall(r"[BCD]", m[1]))
                choices_here = set(_CHOICE_USE_RE.findall(code))
                choice_conflict = bool(choices_here and used_choices and choices_here != used_choices)
                if not (mics & claimed_mics) and not choice_conflict:
                    claimed_mics |= mics
                    used_choices |= choices_here
                    part_blocks.append(block)
                else:
                    names = " + ".join(sorted(mics))
                    alt_blocks.append(_comment_block(f"From {label} (alternate {names}):", block))
                continue

            part_blocks.append(block)

    # Keep only declared chant choices actually referenced by an active part (at most one),
    # and only the chant list(s) bound by active choices so oke.parse() always succeeds.
    active_choice = None
    active_lists = set()
    kept_choices = []
    for name, list_name, label, block in choice_decls:
        if name in used_choices and active_choice is None:
            active_choice = name
            active_lists.add(list_name)
            kept_choices.append(block)
        else:
            alt_blocks.append(_comment_block(f"From {label} (unused choice {name}):", block))
    for list_name, label, block in list_decls:
        if list_name in active_lists:
            decl_blocks.append(block)
        else:
            alt_blocks.append(_comment_block(f"From {label} (unused list {list_name}):", block))
    decl_blocks.extend(kept_choices)

    out = []
    if tags:
        out.append("tags = " + ", ".join(tags))
    out.extend(decl_blocks)
    out.extend(part_blocks)
    if primary_lead:
        out.append(primary_lead)
    out.extend(alt_blocks)
    return ("\n\n".join(out) + "\n") if out else ""

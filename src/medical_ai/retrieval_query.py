from __future__ import annotations

import re

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9+\-/.]*")
STOP = {
    "what", "which", "who", "why", "how", "when", "where", "is", "are", "was", "were", "do", "does", "did",
    "the", "a", "an", "of", "for", "in", "on", "with", "about", "whether", "evidence", "show", "shows", "showing",
    "find", "list", "identify", "there", "any", "please", "tell", "me", "clinical", "trial", "trials", "study", "studies",
    # Sentence glue only. Negation and qualifiers (not, no, without, or) are kept.
    "and",
}

# Hard ceiling on connector requests derived from one question.
MAX_RETRIEVAL_PARTS = 3

_INTERROGATIVE = r"(?:what|which|how|why|when|where|who|is|are|does|do|can)\b"
_TOPIC_PREFIX = re.compile(rf"^\s*(?!{_INTERROGATIVE})([^,:;?]{{2,80}}?)\s*[,:;]\s+(?={_INTERROGATIVE})", re.I)
_PART_BREAK = re.compile(rf"(?:\s*[?;]\s+|,?\s+and\s+)(?={_INTERROGATIVE})", re.I)
# Do not guess whether a residual clause modifies one part or the whole question.
_QUALIFIER = re.compile(r"[,.;?!]\s+\S|\b(?:only|excluding|exclude|without|except|restrict(?:ed)? to)\b", re.I)


def normalize_search_query(question: str) -> str:
    tokens = [m.group(0).rstrip(".") for m in TOKEN.finditer(question)]
    kept = [t for t in tokens if t and t.lower() not in STOP]
    # Fall back to original rather than silently producing an empty query.
    return " ".join(kept) if kept else question.strip()


def decompose_retrieval_questions(question: str) -> tuple[list[str], bool]:
    """Split an explicitly multi-part question into focused retrieval requests.

    Purely textual and bounded. Each part keeps the stated leading topic; without
    one the question stays whole. Returns the parts and whether the ceiling dropped any.
    Callers must apply every safety gate to the original and to each part.
    """
    topic_match = _TOPIC_PREFIX.match(question)
    topic = topic_match.group(1).strip() if topic_match else None
    body = question[topic_match.end():] if topic_match else question
    raw_parts = _PART_BREAK.split(body)
    if any(_QUALIFIER.search(part) for part in raw_parts):
        return [question], False
    parts = [part.strip(" ?.;,") for part in raw_parts]
    parts = list(dict.fromkeys(part for part in parts if part))
    if len(parts) < 2:
        return [question], False
    if topic is None:
        return [question], False
    parts = [f"{topic}: {part}" for part in parts]
    return parts[:MAX_RETRIEVAL_PARTS], len(parts) > MAX_RETRIEVAL_PARTS

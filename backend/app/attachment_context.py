import re

from sqlalchemy.orm import Session

from app.models import ChatAttachment

MAX_CONTEXT_CHARS = 24000
MAX_STORED_CHARS = 120000


def relevant_excerpt(text: str, question: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    words = re.findall(r"[A-Za-z0-9_+#.]{2,}|[\u4e00-\u9fff]+", question.casefold())
    terms = set()
    for word in words:
        if re.fullmatch(r"[\u4e00-\u9fff]+", word):
            terms.update(word[i:i + 2] for i in range(len(word) - 1))
        else:
            terms.add(word)
    chunks = [(i, text[i:i + 4000]) for i in range(0, len(text), 3700)]
    ranked = sorted(chunks, key=lambda item: (-sum(term in item[1].casefold() for term in terms), item[0]))
    chosen = sorted(ranked[:max(1, limit // 4000)], key=lambda item: item[0])
    return "\n\n[片段间隔]\n\n".join(chunk for _, chunk in chosen)[:limit]


def build_attachment_context(db: Session, conversation_id: int, question: str, current_id: int | None = None) -> str | None:
    rows = db.query(ChatAttachment).filter(ChatAttachment.conversation_id == conversation_id).order_by(ChatAttachment.id.desc()).limit(50).all()
    if not rows:
        return None
    named = [row for row in rows if row.filename.casefold() in question.casefold()]
    current = [row for row in rows if row.id == current_id]
    ordered = []
    for row in [*current, *named, *rows]:
        if row.id not in {item.id for item in ordered}:
            ordered.append(row)
    parts = []
    remaining = MAX_CONTEXT_CHARS
    for row in ordered[:3]:
        if remaining <= 0:
            break
        limit = min(remaining, 16000 if row.id == current_id else 8000)
        excerpt = relevant_excerpt(row.extracted_text, question, limit)
        parts.append(f"文件：{row.filename}\n{excerpt}")
        remaining -= len(excerpt)
    return "\n\n".join(parts) or None

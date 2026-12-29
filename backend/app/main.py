from pathlib import Path
import logging

from docx import Document
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.agent import PROFILE_FIELDS, analyze_resume, extract_profile_suggestion, reply_to_job_seeker
from app.attachment_context import MAX_STORED_CHARS, build_attachment_context
from app.config import settings
from app.database import Base, engine, get_db
from app.models import ChatAttachment, Conversation, JobProfile, Message, ResumeAnalysis, ToolExecution, User
from app.schemas import AuthRequest, ChatRequest, ChatResponse, ProfileDecision, ProfileRequest
from app.security import hash_password, issue_token, read_token, verify_password

app = FastAPI(title=settings.app_name, version="0.1.0")
logger = logging.getLogger("resume_agent.api")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": settings.app_name}


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录", headers={"WWW-Authenticate": "Bearer"})
    user_id = read_token(authorization[7:])
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录", headers={"WWW-Authenticate": "Bearer"})
    return user


@app.post("/api/auth/register")
def register(payload: AuthRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="请输入有效邮箱地址")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="该邮箱已注册，请直接登录")
    user = User(email=email, display_name=payload.display_name.strip() or "求职者", password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"access_token": issue_token(user.id), "token_type": "bearer", "user": {"id": user.id, "email": user.email, "display_name": user.display_name}}


@app.post("/api/auth/login")
def login(payload: AuthRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    return {"access_token": issue_token(user.id), "token_type": "bearer", "user": {"id": user.id, "email": user.email, "display_name": user.display_name}}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "display_name": user.display_name}


@app.get("/api/profile")
def get_profile(db: Session = Depends(get_db), user: User = Depends(current_user)):
    profile = db.get(JobProfile, user.id)
    return {"data": profile.data if profile else {}, "exists": profile is not None}


@app.put("/api/profile")
def save_profile(payload: ProfileRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    profile = db.get(JobProfile, user.id)
    if profile is None:
        profile = JobProfile(user_id=user.id, data=payload.data)
        db.add(profile)
    else:
        profile.data = payload.data
    db.commit()
    return {"data": profile.data}


@app.get("/api/conversations")
def list_conversations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.id.desc()).limit(50).all()
    return [{"id": row.id, "title": row.title, "created_at": row.created_at} for row in rows]


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="对话不存在")
    attachments = db.query(ChatAttachment).filter(ChatAttachment.conversation_id == conversation.id).all()
    by_message = {a.message_id: {"id": a.id, "filename": a.filename} for a in attachments}
    return {"id": conversation.id, "title": conversation.title, "messages": [{"role": m.role, "content": m.content, "trace": m.trace or [], "attachment": by_message.get(m.id), "profile_suggestion": ({**m.profile_suggestion, "message_id": m.id} if m.profile_suggestion else None)} for m in conversation.messages]}


@app.get("/api/conversations/{conversation_id}/attachments")
def list_attachments(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="对话不存在")
    rows = db.query(ChatAttachment).filter(ChatAttachment.conversation_id == conversation_id).order_by(ChatAttachment.id.desc()).all()
    return [{"id": row.id, "filename": row.filename, "created_at": row.created_at} for row in rows]


@app.delete("/api/attachments/{attachment_id}")
def delete_attachment(attachment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    attachment = db.get(ChatAttachment, attachment_id)
    conversation = db.get(Conversation, attachment.conversation_id) if attachment else None
    if attachment is None or conversation is None or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="附件不存在")
    db.delete(attachment)
    db.commit()
    return {"deleted": True}


@app.get("/api/messages/{message_id}/tool-executions")
def list_tool_executions(message_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.get(Message, message_id)
    if item is None or item.conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="消息不存在")
    rows = db.query(ToolExecution).filter(ToolExecution.message_id == message_id).order_by(ToolExecution.step).all()
    return [{"step": row.step, "tool": row.tool_name, "status": row.status, "duration_ms": row.duration_ms, "input": row.input_summary, "observation": row.output_summary, "created_at": row.created_at} for row in rows]


def save_tool_executions(db: Session, message_id: int, trace: list[dict[str, str]]) -> None:
    for index, step in enumerate(trace, start=1):
        db.add(ToolExecution(message_id=message_id, step=index, tool_name=step["tool"], status=step["status"], duration_ms=int(step["duration_ms"]), input_summary=step["input"], output_summary=step["observation"]))


def save_failed_execution(db: Session, conversation_id: int, trace: list[dict[str, str]]) -> None:
    if not trace:
        return
    item = Message(conversation_id=conversation_id, role="assistant", content="本轮回复生成失败，已保留工具执行记录。请重新发送问题。", trace=trace)
    db.add(item)
    db.flush()
    save_tool_executions(db, item.id, trace)
    db.commit()


@app.post("/api/messages/{message_id}/profile-suggestion")
def decide_profile_suggestion(message_id: int, payload: ProfileDecision, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.get(Message, message_id)
    if item is None or item.role != "assistant" or item.conversation.user_id != user.id or not item.profile_suggestion:
        raise HTTPException(status_code=404, detail="画像建议不存在")
    suggestion = item.profile_suggestion
    if suggestion.get("status") != "pending":
        raise HTTPException(status_code=409, detail="该画像建议已处理")
    if payload.action not in {"confirm", "dismiss"}:
        raise HTTPException(status_code=422, detail="未知操作")
    profile = db.get(JobProfile, user.id)
    if payload.action == "confirm":
        allowed = set(suggestion.get("changes", {})) & PROFILE_FIELDS
        changes = {key: value.strip()[:1000] for key, value in payload.data.items() if key in allowed and value.strip()}
        if not changes:
            raise HTTPException(status_code=422, detail="请选择要保存的画像信息")
        if profile is None:
            profile = JobProfile(user_id=user.id, data=changes)
            db.add(profile)
        else:
            profile.data = {**profile.data, **changes}
        item.profile_suggestion = {"status": "confirmed", "changes": changes}
    else:
        item.profile_suggestion = {**suggestion, "status": "dismissed"}
    db.commit()
    return {"profile": profile.data if profile else {}, "profile_suggestion": {**item.profile_suggestion, "message_id": item.id}}


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="对话不存在")
    db.delete(conversation)
    db.commit()
    return {"deleted": True}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    message: str = Form(..., min_length=1, max_length=8000),
    conversation_id: int | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    attachment_text = None
    attachment_name = None
    if file is not None:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".pdf", ".docx", ".txt", ".md"}:
            raise HTTPException(status_code=415, detail="聊天附件目前支持 PDF、DOCX、TXT 和 MD 文件。")
        content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if len(content) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"附件不能超过 {settings.max_upload_mb} MB。")
        try:
            if suffix in {".txt", ".md"}:
                attachment_text = content.decode("utf-8-sig")
            else:
                attachment_text = extract_text(Path(file.filename or "attachment"), content)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"无法读取附件：{exc}") from exc
        if not attachment_text.strip():
            raise HTTPException(status_code=422, detail="附件中没有提取到可读取的文本。")
        attachment_name = Path(file.filename or "附件").name
    conversation = db.get(Conversation, conversation_id) if conversation_id else None
    if conversation is not None and conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="对话不存在")
    if conversation is None:
        conversation = Conversation(user_id=user.id, title=(message or attachment_name or "附件对话")[:60])
        db.add(conversation)
        db.flush()
    history = [{"role": item.role, "content": item.content} for item in conversation.messages[-12:]]
    saved_profile = db.get(JobProfile, user.id)
    profile_data = saved_profile.data if saved_profile else {}
    stored_message = message.strip()
    user_message = Message(conversation_id=conversation.id, role="user", content=stored_message)
    db.add(user_message)
    db.flush()
    attachment = None
    if attachment_text and attachment_name:
        attachment = ChatAttachment(conversation_id=conversation.id, message_id=user_message.id, filename=attachment_name[:255], extracted_text=attachment_text[:MAX_STORED_CHARS])
        db.add(attachment)
        db.flush()
    attachment_context = build_attachment_context(db, conversation.id, message, attachment.id if attachment else None)
    executed: list[dict[str, str]] = []
    try:
        reply, trace = reply_to_job_seeker(message.strip() or "请结合我上传的附件和求职情况，帮我看看。", profile_data, history, attachment_context, executed.append)
    except RuntimeError as exc:
        logger.exception("求职 Agent 配置错误")
        save_failed_execution(db, conversation.id, executed)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("求职 Agent 请求失败")
        save_failed_execution(db, conversation.id, executed)
        raise HTTPException(status_code=502, detail=f"模型调用失败：{exc}") from exc
    changes = {}
    try:
        changes = extract_profile_suggestion(message.strip(), profile_data, history)
    except Exception:
        logger.warning("画像候选提取失败，本轮对话继续返回", exc_info=True)
    suggestion = {"status": "pending", "changes": changes} if changes else None
    assistant_message = Message(conversation_id=conversation.id, role="assistant", content=reply, trace=trace, profile_suggestion=suggestion)
    db.add(assistant_message)
    db.flush()
    save_tool_executions(db, assistant_message.id, trace)
    db.commit()
    db.refresh(assistant_message)
    return ChatResponse(conversation_id=conversation.id, reply=reply, trace=trace, message_id=assistant_message.id, profile_suggestion=({**suggestion, "message_id": assistant_message.id} if suggestion else None), attachment=({"id": attachment.id, "filename": attachment.filename} if attachment else None))


def extract_text(path: Path, content: bytes) -> str:
    if path.suffix.lower() == ".pdf":
        import io
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)
    if path.suffix.lower() == ".docx":
        import io
        doc = Document(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            paragraphs.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        return "\n".join(paragraphs)
    raise HTTPException(status_code=415, detail="目前仅支持 PDF 和 DOCX 文件。")


@app.post("/api/resumes/analyze")
async def upload_resume(
    file: UploadFile = File(...),
    target_role: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=415, detail="目前仅支持 PDF 和 DOCX 文件。")
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"文件不能超过 {settings.max_upload_mb} MB。")
    try:
        resume_text = extract_text(Path(file.filename or "resume"), content).strip()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"无法解析该文件：{exc}") from exc
    if not resume_text:
        raise HTTPException(status_code=422, detail="没有从文件中提取到文本，请确认文件内容可复制或尝试 DOCX。")
    try:
        result = analyze_resume(resume_text, target_role)
    except RuntimeError as exc:
        logger.exception("简历分析配置错误")
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("简历分析请求失败")
        raise HTTPException(status_code=502, detail=f"模型调用失败：{exc}") from exc
    record = ResumeAnalysis(user_id=user.id, filename=Path(file.filename or "resume").name, extracted_text=resume_text, target_role=target_role, result=result)
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"analysis_id": record.id, "filename": record.filename, "result": result}


@app.get("/api/resumes")
def list_resume_analyses(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(ResumeAnalysis).filter(ResumeAnalysis.user_id == user.id).order_by(ResumeAnalysis.id.desc()).limit(50).all()
    return [{"analysis_id": row.id, "filename": row.filename, "target_role": row.target_role, "result": row.result, "created_at": row.created_at} for row in rows]

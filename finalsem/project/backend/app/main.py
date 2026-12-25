"""FastAPI application: login, chats, messages and generated files."""
import logging
import mimetypes
import re
import shutil
import uuid
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from . import auth, window_watch
from .config import Settings, load_settings
from .db import Chat, Document, Message, User, make_session_factory, utcnow
from .documents import (ALLOWED_EXTENSIONS, LIMITS_TEXT, MAX_FILE_BYTES, DocumentError, document_context,
                        extension_of, read_document)
from .extract import strip_visual
from .llm.base import LLMAdapter, LLMError
from .llm.factory import build_adapter
from .modes import Format, Mode, request_hint
from .pipeline import make_visual

log = logging.getLogger("app")
bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=200)


class NewMessage(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    mode: Mode = "auto"  # what to make: auto, image, chart, animation, video
    format: Format = "free"  # platform shape: free, vertical, square, landscape
    document_id: int | None = None  # a document uploaded to this chat, used as source material for this request


class RenameChat(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def message_out(m: Message) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "text": strip_visual(m.content) if m.role == "assistant" else m.content,
        "visual_type": m.visual_type,
        "file_url": f"/files/{m.file_path}" if m.file_path else None,
        "created_at": m.created_at.isoformat(),
    }


def chat_out(c: Chat) -> dict:
    return {"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()}


def create_app(settings: Settings | None = None, llm: LLMAdapter | None = None) -> FastAPI:
    settings = settings or load_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(settings.data_dir / "app.log", encoding="utf-8")])
    if not settings.jwt_secret:
        raise RuntimeError("JWT_SECRET is not set. Copy .env.example to .env and set a long random value.")
    Session = make_session_factory(settings.db_url)
    app = FastAPI(title="Prompt-to-Visual Chat App")
    state = {"llm": llm}

    def get_llm() -> LLMAdapter:
        if state["llm"] is None:
            state["llm"] = build_adapter(settings)  # raises LLMError with a readable message
        return state["llm"]

    def get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(get_db)) -> User:
        user_id = auth.read_token(creds.credentials, settings.jwt_secret) if creds else None
        user = db.get(User, user_id) if user_id else None
        if not user:
            raise HTTPException(401, "Please log in again.")
        return user

    def own_chat(chat_id: int, user: User, db) -> Chat:
        chat = db.get(Chat, chat_id)
        if not chat or chat.user_id != user.id:
            raise HTTPException(404, "Chat not found.")
        return chat

    # ---- auth ----
    @app.post("/auth/register", status_code=201)
    def register(body: Credentials, db=Depends(get_db)):
        email = body.email.strip().lower()
        if not auth.EMAIL_RE.match(email):
            raise HTTPException(422, "Enter a valid email address.")
        if len(body.password) < 8:
            raise HTTPException(422, "The password must have at least 8 characters.")
        user = User(email=email, password_hash=auth.hash_password(body.password))
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "An account with this email already exists.")
        return {"id": user.id, "email": user.email}

    @app.post("/auth/login")
    def login(body: Credentials, db=Depends(get_db)):
        user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
        if not user or not auth.verify_password(body.password, user.password_hash):
            raise HTTPException(401, "The email or password is wrong.")
        return {"token": auth.make_token(user.id, settings.jwt_secret, settings.jwt_hours), "email": user.email}

    @app.get("/auth/me")
    def me(user: User = Depends(current_user)):
        return {"id": user.id, "email": user.email}

    # ---- chats ----
    @app.get("/chats")
    def list_chats(user: User = Depends(current_user), db=Depends(get_db)):
        rows = db.scalars(select(Chat).where(Chat.user_id == user.id).order_by(Chat.updated_at.desc(), Chat.id.desc()))
        return [chat_out(c) for c in rows]

    @app.post("/chats", status_code=201)
    def create_chat(user: User = Depends(current_user), db=Depends(get_db)):
        chat = Chat(user_id=user.id)
        db.add(chat)
        db.commit()
        return chat_out(chat)

    @app.get("/chats/{chat_id}/messages")
    def chat_messages(chat_id: int, user: User = Depends(current_user), db=Depends(get_db)):
        return [message_out(m) for m in own_chat(chat_id, user, db).messages]

    @app.patch("/chats/{chat_id}")
    def rename_chat(chat_id: int, body: RenameChat, user: User = Depends(current_user), db=Depends(get_db)):
        chat = own_chat(chat_id, user, db)
        chat.title = body.title.strip()[:120] or chat.title
        db.commit()
        return chat_out(chat)

    @app.delete("/chats/{chat_id}", status_code=204)
    def delete_chat(chat_id: int, user: User = Depends(current_user), db=Depends(get_db)):
        chat = own_chat(chat_id, user, db)
        for m in chat.messages:
            if m.file_path:
                (settings.files_dir / m.file_path).unlink(missing_ok=True)
        for d in chat.documents:
            (settings.files_dir / d.stored_path).unlink(missing_ok=True)
        db.delete(chat)
        db.commit()

    MAX_DOCUMENTS_PER_CHAT = 10

    @app.post("/chats/{chat_id}/documents", status_code=201)
    async def upload_document(chat_id: int, request: Request, name: str = "", user: User = Depends(current_user),
                              db=Depends(get_db)):
        """The raw file is the request body and its name is the ?name= value (no extra upload library needed)."""
        chat = own_chat(chat_id, user, db)
        clean = re.sub(r"[\x00-\x1f\"<>|*?:]", "", name.replace("\\", "/").split("/")[-1]).strip()[:100]
        if extension_of(clean) not in ALLOWED_EXTENSIONS:
            raise HTTPException(415, "Only PDF and DOCX files are accepted.")
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_FILE_BYTES:
            raise HTTPException(413, f"The file is too large. The limit is {MAX_FILE_BYTES // (1024 * 1024)} MB.")
        data = bytearray()
        async for part in request.stream():
            data += part
            if len(data) > MAX_FILE_BYTES:
                raise HTTPException(413, f"The file is too large. The limit is {MAX_FILE_BYTES // (1024 * 1024)} MB.")
        if db.scalar(select(func.count(Document.id)).where(Document.chat_id == chat.id)) >= MAX_DOCUMENTS_PER_CHAT:
            raise HTTPException(429, f"This chat already has {MAX_DOCUMENTS_PER_CHAT} documents. Start a new chat.")
        try:
            info = read_document(clean, bytes(data))
        except DocumentError as exc:
            raise HTTPException(422, str(exc))
        stored = f"{user.id}/documents/{uuid.uuid4().hex}{extension_of(clean)}"
        path = settings.files_dir / stored
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(data))
        doc = Document(chat_id=chat.id, filename=clean, stored_path=stored, text=info["text"], truncated=info["truncated"])
        db.add(doc)
        db.commit()
        return {"id": doc.id, "name": doc.filename, "characters": len(doc.text), "truncated": doc.truncated,
                "pages": info["pages"], "limits": LIMITS_TEXT}

    @app.post("/chats/{chat_id}/messages")
    def send_message(chat_id: int, body: NewMessage, user: User = Depends(current_user), db=Depends(get_db)):
        chat = own_chat(chat_id, user, db)
        since = utcnow() - timedelta(hours=1)
        used = db.scalar(
            select(func.count(Message.id)).join(Chat).where(Chat.user_id == user.id, Message.role == "user", Message.created_at >= since)
        )
        if used >= settings.prompts_per_hour:
            raise HTTPException(429, f"Limit reached: {settings.prompts_per_hour} prompts per hour. Try again later.")

        content = body.content.strip()
        if not content:
            raise HTTPException(422, "Type a prompt first.")
        doc = None
        if body.document_id is not None:
            doc = db.get(Document, body.document_id)
            if not doc or doc.chat_id != chat.id:
                raise HTTPException(404, "Document not found. Upload it again.")
        is_first = db.scalar(select(func.count(Message.id)).where(Message.chat_id == chat.id)) == 0
        user_msg = Message(chat_id=chat.id, role="user", content=content + (f"\n\n[Document attached: {doc.filename}]" if doc else ""))
        db.add(user_msg)
        if is_first:
            chat.title = content[:40]
        chat.updated_at = utcnow()
        db.commit()  # the user's message is saved even if generation fails

        rows = db.scalars(select(Message).where(Message.chat_id == chat.id).order_by(Message.id))  # fresh query, includes the new prompt
        history = [{"role": m.role, "content": m.content} for m in rows]
        hint = request_hint(body.mode, body.format)
        if doc:  # the document text is used for this request only; the chat keeps just the note that it was attached
            history[-1]["content"] += "\n\n" + document_context(doc.filename, doc.text, doc.truncated)
        if hint:  # the choices apply to this request only; the stored message stays as the user typed it
            history[-1]["content"] += "\n\n" + hint
        try:
            result = make_visual(get_llm(), history, settings, settings.files_dir / str(user.id))
            if result.error:
                text = f"I could not draw that after {result.attempts} tries. The last problem was: {result.error}"
                reply = Message(chat_id=chat.id, role="assistant", content=text)
            else:
                reply = Message(chat_id=chat.id, role="assistant", content=result.reply,
                                visual_type=result.visual_type, file_path=result.file_name)
        except LLMError as exc:
            reply = Message(chat_id=chat.id, role="assistant", content=f"Sorry, I could not get an answer. {exc}")
        except Exception:  # never let bad model output or a bug crash the request
            log.exception("unexpected failure while making a visual")
            reply = Message(chat_id=chat.id, role="assistant", content="Something went wrong while drawing. Please try again.")
        db.add(reply)
        chat.updated_at = utcnow()
        db.commit()
        return {"user": message_out(user_msg), "assistant": message_out(reply), "chat": chat_out(chat)}

    # ---- files (owner only) ----
    @app.get("/files/{user_dir}/{name}")
    def get_file(user_dir: str, name: str, user: User = Depends(current_user)):
        if user_dir != str(user.id) or "/" in name or "\\" in name or name.startswith("."):
            raise HTTPException(404, "File not found.")
        path = settings.files_dir / user_dir / name
        if not path.is_file():
            raise HTTPException(404, "File not found.")
        media = mimetypes.guess_type(name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=media, headers={"Content-Disposition": f'inline; filename="{name}"',
                                                             "X-Content-Type-Options": "nosniff"})

    @app.get("/health")
    def health():
        return {"ok": True, "provider": settings.llm_provider}

    if settings.frontend_dist.is_dir():
        index_file = settings.frontend_dist / "index.html"

        @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
        def home():
            # never cache the home page, so a restart can not show an old copy of the app
            return FileResponse(index_file, media_type="text/html", headers={"Cache-Control": "no-store"})

        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="web")
    window_watch.start_if_enabled()  # ends the server when its run.bat window is closed (only if run.bat asked for it)
    return app


def app_factory() -> FastAPI:  # uvicorn app.main:app_factory --factory
    return create_app()

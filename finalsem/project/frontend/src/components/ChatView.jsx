import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import VisualView from "./VisualView";
import { LANGUAGES, NOT_SUPPORTED, joinSpeech, speechErrorMessage, speechSupport } from "../lib/speech";

export const MAX_DOCUMENT_MB = 5;
const DOCUMENT_TYPES = [".pdf", ".docx"];

export default function ChatView({ chatId, onNew, onChanged }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [mode, setMode] = useState("auto");
  const [format, setFormat] = useState("free");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef(null);
  const [doc, setDoc] = useState(null); // the attached document: { id, name, characters, truncated }
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef(null);
  const Recognition = speechSupport();
  const [listening, setListening] = useState(false);
  const [lang, setLang] = useState("en-US");
  const [voiceNote, setVoiceNote] = useState("");
  const recognition = useRef(null);
  const spokenBase = useRef("");

  useEffect(() => {
    if (!chatId) return;
    let cancelled = false;
    api
      .messages(chatId)
      .then((list) => !cancelled && setMessages(list))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [chatId]);

  useEffect(() => {
    setDoc(null); // a document belongs to one chat
    setVoiceNote("");
    return () => recognition.current?.abort?.();
  }, [chatId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  function toggleVoice() {
    setVoiceNote("");
    if (!Recognition) {
      setVoiceNote(NOT_SUPPORTED);
      return;
    }
    if (listening) {
      recognition.current?.stop();
      return;
    }
    const rec = new Recognition();
    rec.lang = lang;
    rec.continuous = false;
    rec.interimResults = true;
    spokenBase.current = text;
    rec.onresult = (event) => {
      let spoken = "";
      for (let i = 0; i < event.results.length; i++) spoken += event.results[i][0].transcript;
      setText(joinSpeech(spokenBase.current, spoken).slice(0, 4000)); // the user can edit it before sending
    };
    rec.onerror = (event) => setVoiceNote(speechErrorMessage(event.error));
    rec.onend = () => setListening(false);
    recognition.current = rec;
    try {
      rec.start();
      setListening(true);
    } catch {
      setVoiceNote(speechErrorMessage("other"));
    }
  }

  async function attach(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setError("");
    const lower = file.name.toLowerCase();
    if (!DOCUMENT_TYPES.some((ext) => lower.endsWith(ext))) {
      setError("Only PDF and DOCX files can be attached.");
      return;
    }
    if (file.size > MAX_DOCUMENT_MB * 1024 * 1024) {
      setError(`The file is too large. The limit is ${MAX_DOCUMENT_MB} MB.`);
      return;
    }
    setUploading(true);
    try {
      setDoc(await api.uploadDocument(chatId, file));
    } catch (err) {
      setDoc(null);
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function send() {
    const content = text.trim();
    if (!content || busy) return;
    if (listening) recognition.current?.stop();
    const attached = doc;
    setDoc(null);
    setText("");
    setError("");
    setBusy(true);
    const pending = { id: `tmp-${Date.now()}`, role: "user", text: content };
    setMessages((list) => [...list, pending]);
    try {
      const result = await api.send(chatId, content, mode, format, attached ? attached.id : null);
      setMessages((list) => [...list.filter((m) => m.id !== pending.id), result.user, result.assistant]);
      onChanged();
    } catch (err) {
      setMessages((list) => list.filter((m) => m.id !== pending.id));
      setText(content);
      setDoc(attached);
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!chatId) {
    return (
      <main className="empty">
        <h2>What should I draw?</h2>
        <p className="muted">Start a new chat, then describe a picture, a chart or a small animation.</p>
        <button className="primary" onClick={onNew}>New chat</button>
      </main>
    );
  }

  return (
    <main className="chat">
      <div className="messages" aria-live="polite">
        {messages.length === 0 && !busy && (
          <p className="muted center">Try: "Simple flat logo of a coffee cup", "Bar chart of sales: Jan 10, Feb 14, Mar 9" or "Animate a ball bouncing".</p>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`row ${m.role}`}>
            <div className="bubble">
              {m.text && <p>{m.text}</p>}
              {m.file_url && <VisualView url={m.file_url} type={m.visual_type} />}
            </div>
          </div>
        ))}
        {busy && (
          <div className="row assistant">
            <div className="bubble working">
              <span className="dots" aria-hidden="true"><i /><i /><i /></span> Drawing, this can take a few seconds...
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>
      {error && <p className="error bar-error" role="alert">{error}</p>}
      <div className="options" aria-label="Prompt options">
        <label>
          Make
          <select value={mode} onChange={(e) => setMode(e.target.value)} disabled={busy}>
            <option value="auto">Let the model choose</option>
            <option value="image">A still image</option>
            <option value="chart">A chart</option>
            <option value="animation">An animation</option>
            <option value="video">A short video</option>
          </select>
        </label>
        <label>
          Shape
          <select value={format} onChange={(e) => setFormat(e.target.value)} disabled={busy}>
            <option value="free">Any shape</option>
            <option value="vertical">Vertical 9:16 (Reels, Shorts)</option>
            <option value="square">Square 1:1 (posts)</option>
            <option value="landscape">Landscape 16:9 (YouTube, slides)</option>
          </select>
        </label>
        <label>
          Voice language
          <select value={lang} onChange={(e) => setLang(e.target.value)} disabled={busy || listening || !Recognition}>
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>{l.label}</option>
            ))}
          </select>
        </label>
      </div>
      {doc && (
        <p className="doc-chip" data-testid="doc-chip">
          Document: <strong>{doc.name}</strong> ({doc.characters.toLocaleString()} characters{doc.truncated ? ", cut after the limit" : ""})
          <button type="button" className="link" onClick={() => setDoc(null)}>Remove</button>
        </p>
      )}
      {(voiceNote || !Recognition) && <p className="hint voice-note" role="status">{voiceNote || NOT_SUPPORTED}</p>}
      <form
        className="input-bar"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          value={text}
          rows={2}
          placeholder={doc ? "Say what to make from the document, for example a chart or an infographic." : "Describe what to draw. Enter sends, Shift+Enter adds a line."}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
          maxLength={4000}
        />
        <input ref={fileRef} type="file" accept=".pdf,.docx" hidden onChange={attach} data-testid="file-input" />
        <button type="button" className="tool" onClick={() => fileRef.current?.click()} disabled={busy || uploading}
                title={`Attach a PDF or DOCX, up to ${MAX_DOCUMENT_MB} MB`} aria-label="Attach a document">
          {uploading ? "Reading..." : "Attach"}
        </button>
        <button type="button" className={`tool mic${listening ? " on" : ""}`} onClick={toggleVoice} disabled={busy}
                aria-pressed={listening} data-testid="mic"
                title={Recognition ? (listening ? "Stop listening" : "Speak your prompt") : NOT_SUPPORTED}
                aria-label={listening ? "Stop voice input" : "Start voice input"}>
          {listening ? "Listening..." : "Mic"}
        </button>
        <button className="primary" type="submit" disabled={busy || !text.trim()}>Send</button>
      </form>
    </main>
  );
}

import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import VisualView from "./VisualView";

export default function ChatView({ chatId, onNew, onChanged }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef(null);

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
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  async function send() {
    const content = text.trim();
    if (!content || busy) return;
    setText("");
    setError("");
    setBusy(true);
    const pending = { id: `tmp-${Date.now()}`, role: "user", text: content };
    setMessages((list) => [...list, pending]);
    try {
      const result = await api.send(chatId, content);
      setMessages((list) => [...list.filter((m) => m.id !== pending.id), result.user, result.assistant]);
      onChanged();
    } catch (err) {
      setMessages((list) => list.filter((m) => m.id !== pending.id));
      setText(content);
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
          placeholder="Describe what to draw. Enter sends, Shift+Enter adds a line."
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
          maxLength={4000}
        />
        <button className="primary" type="submit" disabled={busy || !text.trim()}>Send</button>
      </form>
    </main>
  );
}

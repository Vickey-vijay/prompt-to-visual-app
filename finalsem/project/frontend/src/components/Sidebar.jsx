import { useState } from "react";

export default function Sidebar({ chats, activeId, email, error, onSelect, onNew, onRename, onDelete, onLogout }) {
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState("");

  function startEdit(chat) {
    setEditingId(chat.id);
    setDraft(chat.title);
  }

  function finishEdit(chat) {
    const title = draft.trim();
    setEditingId(null);
    if (title && title !== chat.title) onRename(chat.id, title);
  }

  return (
    <aside className="sidebar">
      <div className="brand">Prompt to Visual</div>
      <button className="primary new" onClick={onNew}>
        New chat
      </button>
      {error && <p className="error small">{error}</p>}
      <nav className="chat-list" aria-label="Recent chats">
        {chats.length === 0 && <p className="muted small pad">No chats yet.</p>}
        {chats.map((chat) => (
          <div key={chat.id} className={`chat-item${chat.id === activeId ? " active" : ""}`}>
            {editingId === chat.id ? (
              <input
                autoFocus
                className="rename"
                value={draft}
                maxLength={120}
                onChange={(e) => setDraft(e.target.value)}
                onBlur={() => finishEdit(chat)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") finishEdit(chat);
                  if (e.key === "Escape") setEditingId(null);
                }}
              />
            ) : (
              <>
                <button className="chat-title" onClick={() => onSelect(chat.id)} title={chat.title}>
                  {chat.title}
                </button>
                <span className="chat-actions">
                  <button aria-label="Rename chat" onClick={() => startEdit(chat)}>Rename</button>
                  <button
                    aria-label="Delete chat"
                    onClick={() => window.confirm(`Delete "${chat.title}"? This cannot be undone.`) && onDelete(chat.id)}
                  >
                    Delete
                  </button>
                </span>
              </>
            )}
          </div>
        ))}
      </nav>
      <div className="account">
        <span className="email" title={email}>{email}</span>
        <button className="link" onClick={onLogout}>Log out</button>
      </div>
    </aside>
  );
}

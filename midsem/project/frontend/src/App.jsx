import { useCallback, useEffect, useState } from "react";
import { api, session, setUnauthorizedHandler } from "./lib/api";
import Login from "./components/Login";
import Sidebar from "./components/Sidebar";
import ChatView from "./components/ChatView";

export default function App() {
  const [email, setEmail] = useState(session.token ? session.email : null);
  const [chats, setChats] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [loadError, setLoadError] = useState("");

  const logout = useCallback(() => {
    session.clear();
    setEmail(null);
    setChats([]);
    setActiveId(null);
  }, []);

  useEffect(() => setUnauthorizedHandler(logout), [logout]);

  const refreshChats = useCallback(async () => {
    try {
      setChats(await api.listChats());
      setLoadError("");
    } catch (err) {
      setLoadError(err.message);
    }
  }, []);

  useEffect(() => {
    if (email) refreshChats();
  }, [email, refreshChats]);

  if (!email) {
    return (
      <Login
        onDone={(token, userEmail) => {
          session.save(token, userEmail);
          setEmail(userEmail);
        }}
      />
    );
  }

  async function newChat() {
    try {
      const chat = await api.createChat();
      setChats((list) => [chat, ...list]);
      setActiveId(chat.id);
    } catch (err) {
      setLoadError(err.message);
    }
  }

  async function renameChat(id, title) {
    try {
      const updated = await api.rename(id, title);
      setChats((list) => list.map((c) => (c.id === id ? updated : c)));
    } catch (err) {
      setLoadError(err.message);
    }
  }

  async function deleteChat(id) {
    try {
      await api.remove(id);
      setChats((list) => list.filter((c) => c.id !== id));
      if (activeId === id) setActiveId(null);
    } catch (err) {
      setLoadError(err.message);
    }
  }

  return (
    <div className="shell">
      <Sidebar
        chats={chats}
        activeId={activeId}
        email={email}
        error={loadError}
        onSelect={setActiveId}
        onNew={newChat}
        onRename={renameChat}
        onDelete={deleteChat}
        onLogout={logout}
      />
      <ChatView key={activeId ?? "none"} chatId={activeId} onNew={newChat} onChanged={refreshChats} />
    </div>
  );
}

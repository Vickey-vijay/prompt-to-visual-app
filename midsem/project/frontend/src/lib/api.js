// Small fetch wrapper. Every call returns data or throws an Error with a message fit to show the user.
const TOKEN_KEY = "ptv_token";
const EMAIL_KEY = "ptv_email";

export const session = {
  get token() {
    return localStorage.getItem(TOKEN_KEY);
  },
  get email() {
    return localStorage.getItem(EMAIL_KEY);
  },
  save(token, email) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(EMAIL_KEY, email);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EMAIL_KEY);
  },
};

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

async function request(path, { method = "GET", body, raw = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (session.token) headers.Authorization = `Bearer ${session.token}`;
  let response;
  try {
    response = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new Error("Cannot reach the server. Check that the app is running.");
  }
  if (response.status === 401 && path !== "/auth/login") {
    onUnauthorized();
    throw new Error("Please log in again.");
  }
  if (!response.ok) {
    let detail = "";
    try {
      const data = await response.json();
      detail = typeof data.detail === "string" ? data.detail : Array.isArray(data.detail) ? "Check what you typed and try again." : "";
    } catch {
      /* body was not JSON */
    }
    throw new Error(detail || `The server returned an error (${response.status}).`);
  }
  if (response.status === 204) return null;
  return raw ? response : response.json();
}

export const api = {
  register: (email, password) => request("/auth/register", { method: "POST", body: { email, password } }),
  login: (email, password) => request("/auth/login", { method: "POST", body: { email, password } }),
  listChats: () => request("/chats"),
  createChat: () => request("/chats", { method: "POST" }),
  messages: (id) => request(`/chats/${id}/messages`),
  send: (id, content) => request(`/chats/${id}/messages`, { method: "POST", body: { content } }),
  rename: (id, title) => request(`/chats/${id}`, { method: "PATCH", body: { title } }),
  remove: (id) => request(`/chats/${id}`, { method: "DELETE" }),
  file: async (url) => (await request(url, { raw: true })).blob(),
};

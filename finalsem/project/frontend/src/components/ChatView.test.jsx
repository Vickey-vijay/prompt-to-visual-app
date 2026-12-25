import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/api", () => ({
  api: {
    messages: vi.fn(async () => []),
    send: vi.fn(async (id, content) => ({
      user: { id: 1, role: "user", text: content },
      assistant: { id: 2, role: "assistant", text: "done" },
    })),
    uploadDocument: vi.fn(async (id, file) => ({ id: 7, name: file.name, characters: 1234, truncated: false })),
  },
}));
vi.mock("./VisualView", () => ({ default: () => null }));

import { api } from "../lib/api";
import ChatView from "./ChatView";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
Element.prototype.scrollIntoView = () => {}; // jsdom has no scrolling

let root;
let host;

async function mount() {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<ChatView chatId={1} onNew={() => {}} onChanged={() => {}} />));
}

class FakeRecognition {
  static last = null;
  constructor() {
    FakeRecognition.last = this;
    this.started = false;
  }
  start() {
    this.started = true;
  }
  stop() {
    this.started = false;
    this.onend?.();
  }
  abort() {
    this.stop();
  }
}

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  delete window.SpeechRecognition;
  delete window.webkitSpeechRecognition;
  FakeRecognition.last = null;
  vi.clearAllMocks();
});

describe("voice button", () => {
  it("stays clickable and shows the message when the browser has no speech recognition", async () => {
    await mount();
    const mic = host.querySelector('[data-testid="mic"]');
    expect(mic.disabled).toBe(false);
    await act(async () => mic.click());
    expect(host.textContent).toContain("Voice input needs Chrome or Edge. Type your prompt instead.");
    expect(mic.getAttribute("aria-pressed")).toBe("false");
  });

  it("starts listening, fills the prompt box with the transcript and stops", async () => {
    window.webkitSpeechRecognition = FakeRecognition;
    await mount();
    const mic = host.querySelector('[data-testid="mic"]');
    expect(mic.disabled).toBe(false);
    expect(mic.getAttribute("aria-pressed")).toBe("false");
    await act(async () => mic.click());
    expect(FakeRecognition.last.started).toBe(true);
    expect(mic.getAttribute("aria-pressed")).toBe("true");
    await act(async () => FakeRecognition.last.onresult({ results: [[{ transcript: "bar chart of sales" }]] }));
    expect(host.querySelector("textarea").value).toBe("bar chart of sales");
    await act(async () => mic.click());
    expect(mic.getAttribute("aria-pressed")).toBe("false");
    expect(host.querySelector("textarea").value).toBe("bar chart of sales");
  });

  it("shows a clear message when the microphone is blocked", async () => {
    window.SpeechRecognition = FakeRecognition;
    await mount();
    await act(async () => host.querySelector('[data-testid="mic"]').click());
    await act(async () => FakeRecognition.last.onerror({ error: "not-allowed" }));
    expect(host.textContent).toContain("The microphone is blocked");
  });
});

describe("document attach", () => {
  async function pick(file) {
    const input = host.querySelector('[data-testid="file-input"]');
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    await act(async () => input.dispatchEvent(new Event("change", { bubbles: true })));
  }

  it("uploads a PDF, shows it and sends its id with the prompt", async () => {
    await mount();
    await pick(new File(["%PDF-1.4"], "sales.pdf", { type: "application/pdf" }));
    expect(api.uploadDocument).toHaveBeenCalledOnce();
    expect(host.querySelector('[data-testid="doc-chip"]').textContent).toContain("sales.pdf");
    const box = host.querySelector("textarea");
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(box, "make a chart");
      box.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => host.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
    expect(api.send).toHaveBeenCalledWith(1, "make a chart", "auto", "free", 7);
    expect(host.querySelector('[data-testid="doc-chip"]')).toBeNull();
  });

  it("refuses other file types and big files before uploading", async () => {
    await mount();
    await pick(new File(["x"], "notes.txt"));
    expect(host.textContent).toContain("Only PDF and DOCX");
    const big = new File(["x"], "big.pdf");
    Object.defineProperty(big, "size", { value: 6 * 1024 * 1024 });
    await pick(big);
    expect(host.textContent).toContain("too large");
    expect(api.uploadDocument).not.toHaveBeenCalled();
  });
});

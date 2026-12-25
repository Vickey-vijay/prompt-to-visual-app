// Voice input with the browser's own speech recognition (Chrome and Edge). No model is downloaded and no key is needed.
export const LANGUAGES = [
  { code: "en-US", label: "English (US)" },
  { code: "en-IN", label: "English (India)" },
  { code: "en-GB", label: "English (UK)" },
  { code: "hi-IN", label: "Hindi" },
  { code: "ta-IN", label: "Tamil" },
];

export const NOT_SUPPORTED = "Voice input needs Chrome or Edge. Type your prompt instead.";

/** The speech recognition class of this browser, or null when it has none. */
export function speechSupport(win = typeof window === "undefined" ? undefined : window) {
  return (win && (win.SpeechRecognition || win.webkitSpeechRecognition)) || null;
}

/** Text for each error the browser can report. */
export function speechErrorMessage(code) {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "The microphone is blocked. Allow it for this page in the address bar and try again.";
    case "no-speech":
      return "No speech was heard. Try again.";
    case "audio-capture":
      return "No microphone was found.";
    case "network":
      return "Voice input needs an internet connection.";
    case "language-not-supported":
      return "This language is not available for voice input.";
    case "aborted":
      return "";
    default:
      return "Voice input stopped. Try again or type your prompt.";
  }
}

/** Put a spoken transcript after what is already in the box, with one space between them. */
export function joinSpeech(base, spoken) {
  const a = (base || "").replace(/\s+$/, "");
  const b = (spoken || "").trim();
  if (!b) return base || "";
  return a ? `${a} ${b}` : b;
}

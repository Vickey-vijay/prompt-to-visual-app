import { describe, expect, it } from "vitest";
import { joinSpeech, speechErrorMessage, speechSupport } from "./speech";

describe("speechSupport", () => {
  it("finds the standard or the prefixed class, and null when there is none", () => {
    class A {}
    class B {}
    expect(speechSupport({ SpeechRecognition: A })).toBe(A);
    expect(speechSupport({ webkitSpeechRecognition: B })).toBe(B);
    expect(speechSupport({})).toBeNull();
  });
});

describe("joinSpeech", () => {
  it("adds the spoken text after what is typed", () => {
    expect(joinSpeech("Make a chart", "of sales")).toBe("Make a chart of sales");
    expect(joinSpeech("", "  hello  ")).toBe("hello");
    expect(joinSpeech("keep me", "")).toBe("keep me");
  });
});

describe("speechErrorMessage", () => {
  it("explains a blocked microphone and stays silent when the user stops it", () => {
    expect(speechErrorMessage("not-allowed")).toMatch(/blocked/);
    expect(speechErrorMessage("no-speech")).toMatch(/No speech/);
    expect(speechErrorMessage("aborted")).toBe("");
    expect(speechErrorMessage("whatever")).toMatch(/stopped/);
  });
});

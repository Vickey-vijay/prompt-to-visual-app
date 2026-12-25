import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { frameDocument } from "../lib/sanitize";

const EXT = { svg: "svg", html: "html", chart: "png", video: "mp4" };

// Loads the generated file with the login token, then shows it: PNG as an image, MP4 in a video player, SVG and HTML as cleaned
// markup in an iframe with an empty sandbox attribute (no scripts can run inside it).
export default function VisualView({ url, type }) {
  const [state, setState] = useState({ status: "loading" });

  useEffect(() => {
    let revoked = false;
    let objectUrl = "";
    (async () => {
      try {
        const blob = await api.file(url);
        if (type === "chart" || type === "video") {
          objectUrl = URL.createObjectURL(blob);
          if (!revoked) setState({ status: "ready", src: objectUrl, blob });
        } else {
          const text = await blob.text();
          if (!revoked) setState({ status: "ready", doc: frameDocument(type, text), blob });
        }
      } catch (err) {
        if (!revoked) setState({ status: "error", message: err.message });
      }
    })();
    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url, type]);

  function download() {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(state.blob);
    link.download = `visual.${EXT[type] || "bin"}`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  if (state.status === "loading") return <div className="visual placeholder">Loading picture...</div>;
  if (state.status === "error") return <div className="visual placeholder error">Could not load the picture. {state.message}</div>;
  return (
    <figure className="visual">
      {type === "chart" ? (
        <img src={state.src} alt="Generated chart" />
      ) : type === "video" ? (
        <video src={state.src} controls loop muted playsInline aria-label="Generated video" />
      ) : (
        <iframe title="Generated visual" sandbox="" srcDoc={state.doc} className={type === "svg" ? "frame-svg" : "frame-html"} />
      )}
      <figcaption>
        <button className="link" onClick={download}>Download</button>
      </figcaption>
    </figure>
  );
}

# Prompt-to-Visual Chat App

A ChatGPT-style web app. You type a prompt and the app answers with an image, a chart, an animation or a short video. The language model does not draw pixels: it writes code, and the backend turns that code into the result. It works with a hosted model (Gemini) or with a local model (Llama through Ollama) that needs no internet and no key.

## Run it (Windows)

The finished app is in `finalsem\project`. (`midsem\project` is the earlier build and works the same way.)

1. Install Python 3.10 or newer (tick "Add python.exe to PATH") and the LTS version of Node.js. For videos install ffmpeg and add it to PATH. For the offline model install Ollama and run `ollama pull llama3.2:3b` once.
2. Double-click `finalsem\project\setup.bat`. It installs everything, builds the web pages and asks for a free Gemini API key (https://aistudio.google.com/apikey). You can press Enter and add the key later in the `.env` file, or skip it if you only use the local model.
3. To use the local model, open `.env` and set `LLM_PROVIDER=ollama`. For the hosted model leave it as `gemini`.
4. Double-click `finalsem\project\run.bat`. The browser opens at http://127.0.0.1:8000.
5. Register an account, click **New chat** and describe what to draw.

If setup fails, it prints what went wrong and what to do. `setup.bat --reset` starts from a clean state. Details are written to `setup.log`.

## Getting a Gemini API key (hosted model)

The hosted model needs a free key. The offline model (Ollama) does not.

1. Open https://aistudio.google.com/apikey and sign in with a Google account.
2. Click **Create API key** (choose any project, or let it create one) and copy the key.
3. Open the file `.env` in the project folder (`setup.bat` creates it from `.env.example`). Find the line `GEMINI_API_KEY=` and paste the key straight after the equals sign, with no spaces and no quotes, for example `GEMINI_API_KEY=your-key-here`. Save the file.
4. If the app is running, close the run window and double-click `run.bat` again, because settings are read at start-up.

`setup.bat` also offers to save the key for you: paste it when it asks, or press Enter to add it later. The key stays on your computer in `.env`, which is never committed. Never share the key or paste it into a chat or a document. The free tier has a daily limit; if the app says the limit is used up, wait or switch to the offline model with `LLM_PROVIDER=ollama`.

## Stopping the application

Close the run window, or double-click `stop.bat` in the same project folder. It stops the server, its helper process and the run window, and says that the port is free. Nothing keeps running after the window is closed. If port 8000 is busy the app starts on the next free port and the run window shows the address. The browser tab of a stopped app stays open and shows that the page is not responding: close it by hand.

## What it can make

| Request | How it is made |
|---|---|
| Logo, scene, diagram | The model writes SVG or HTML, which is cleaned and shown in a sandboxed frame |
| Animation | Animated SVG (SMIL or CSS keyframes) |
| Chart | The model writes matplotlib code, which runs in a separate limited process and returns a PNG |
| Short video | The model writes frame-drawing code (Pillow); the sandbox draws the frames and ffmpeg encodes an MP4 (up to 10 seconds, 720p) |
| From a spoken prompt | Press **Mic** next to the prompt box (Chrome or Edge) and speak; the words fill the box so you can edit them before sending |
| From a document | Press **Attach** and choose a PDF or DOCX file (up to 5 MB; the first 50 pages and 12,000 characters are read), then say what to make from it |

If drawing fails, the error is sent back to the model, which gets up to two more tries.

Voice input uses the browser's own speech recognition, so it needs Chrome or Edge, a microphone and an internet connection; in other browsers the app shows the message "Voice input needs Chrome or Edge. Type your prompt instead." and the Mic does nothing else. A document is only read, never run. Its text is given to the model as data, and other file types, larger files and files with no text are refused with a message. Both features are in the final build only.

## Folders

```
midsem/    earlier build: project, docs (report, KT document, deck, figures)
finalsem/  final build: project, docs (report, KT document, deck, figures)
  project/backend    FastAPI app, model adapters, renderers, sandbox, tests, evaluation scripts
  project/frontend   React (Vite) screens
  project/e2e        browser run of the main flow
```

## Settings (`.env`)

| Name | Meaning | Default |
|---|---|---|
| `LLM_PROVIDER` | `gemini` (hosted) or `ollama` (local) | `gemini` |
| `GEMINI_API_KEY` | Your Gemini key | empty |
| `GEMINI_MODEL` | Gemini model name | `gemini-3.1-flash-lite` |
| `OLLAMA_URL` | Address of the local model server | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Local model name | `llama3.2:3b` |
| `JWT_SECRET` | Signs login tokens; `setup.bat` creates it | generated |
| `PROMPTS_PER_HOUR` | Limit per user | `30` |
| `MAX_RETRIES` | Extra tries after a failed render | `2` |
| `VIDEO_MAX_SECONDS` | Longest video | `10` |

## Tests

```
cd finalsem\project\backend
.venv\Scripts\python -m pytest
cd ..\frontend
npm test
```

112 backend tests and 13 frontend tests. The tests use a scripted fake model, so they need no key and no network.

## Known limits

- Voice input needs Chrome or Edge and an internet connection. A scanned document with no text layer cannot be read.
- Not photorealistic: the model draws with code, so pictures are flat graphics, charts and diagrams.
- Quality depends on the model. The small local model (3 billion parameters) is good at charts and weak at free drawing; failed drawings show a plain message and are saved in the chat.
- The sandbox is a practical limit for a single-user demo, not a security boundary.
- Single user on one computer (localhost). No password reset or sharing.

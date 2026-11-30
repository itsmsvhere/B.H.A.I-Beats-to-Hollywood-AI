# B.H.A.I — Beats to Hollywood AI

**Story → screenplay in seconds, then a real screenplay editor to finish it.**

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Tests: 185 passing](https://img.shields.io/badge/tests-185%20passing-brightgreen)
![Local-first](https://img.shields.io/badge/AI-local--first-purple)
![Languages: 11](https://img.shields.io/badge/languages-11-orange)

B.H.A.I runs on your own computer. Paste a story and it streams back as properly formatted screenplay pages in any of 11 languages. Then open the result in the Writer, a Final Draft–style editor with AI help built in. The AI is free: a local model through [Ollama](https://ollama.com), or your own free Gemini or Groq key. The Writer, the page preview and every export also work with no AI at all.

---

## What's inside

### Converter
- Paste a story of up to 40,000 characters and pick a language. Scenes, action, characters, parentheticals, dialogue and transitions stream onto live screenplay pages as the model writes them.
- Long stories are converted in parts. Character names stay consistent from part to part, and lines repeated at the joins are removed.
- One-click exports: **PDF, Final Draft (.fdx), Word (.docx), Fountain, plain text**. You can also copy the script, translate it into another language, or open it in the Writer.
- **History** keeps your last 40 conversions, in your browser.

### Writer
- **Element flow like Final Draft and Scrite.** Enter moves to the logical next element, Tab cycles element types, and Ctrl+1 to Ctrl+7 jump straight to one.
- **SmartType** suggests characters, locations, times of day and transitions as you type.
- Live page count and runtime, a scene navigator, a character list and a title page. The **Pages** view paginates like the exports, with (MORE) and (CONT'D).
- **AI Assist:** continue the scene, rewrite it, punch up dialogue, expand action, pitch three next-beat ideas, turn rough notes into script format, or translate the whole script. Suggestions appear in the side panel first. Nothing in your script changes until you insert one, and Ctrl+Z undoes it.
- Autosave, multiple scripts and undo/redo. You can import .fdx, .fountain and .txt files, and pasted lines are formatted automatically.

### Languages
English, Tamil, Hindi, Spanish, French, German, Japanese, Korean, Mandarin, Portuguese and Russian.

Each language gets its own slugline words, times of day and transitions. Tamil and Hindi default to English sluglines, as most Indian productions use; you can change that in Settings → Writing.

### Exports
| Format | For |
|---|---|
| PDF | Reading, sharing, printing. Industry page layout with bundled fonts, so it looks the same on every computer. Tamil and Hindi are shaped with HarfBuzz, so conjuncts and vowel signs come out right. |
| Final Draft (.fdx) | Final Draft and other screenwriting apps that open FDX |
| Word (.docx) | Editing in Word or Google Docs, with real paragraph styles for each element |
| Fountain | Plain-text screenwriting apps (Highland, Slugline, Beat) |
| Plain text | Anything else |

Exports can use Letter or A4 paper, with optional scene numbers, title page and bold scene headings (Settings → Export).

### Privacy
- B.H.A.I listens only on your own computer (127.0.0.1) and has no accounts. It answers only to its own address (so a web page you visit can't use it through a "DNS rebinding" trick), refuses requests from other websites, and can't be shown inside another site's frame.
- Scripts, history and settings are stored in your browser's local storage.
- An API key you paste stays in your browser. It is sent to your local B.H.A.I server only with each request, which passes it on to Google or Groq and never saves or logs it.
- With Ollama, nothing leaves your computer.
- **Note:** Google's free Gemini tier may use what you send to improve its products, and human reviewers may read it. For unreleased work, use Ollama.

---

## Quick start: Windows

1. **Python 3.10 or newer.** Get it from [python.org](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"** in the installer.
2. **Get the code.** Click **Code → Download ZIP** on this page and unzip it, or run `git clone https://github.com/itsmsvhere21/BHAI.git`.
3. **Open the folder and double-click `start.bat`.**
   - The first run sets everything up, which takes about a minute.
   - Your browser then opens **http://127.0.0.1:8000**.
   - Keep the black window open while you work. Close it, or press Ctrl+C, to stop B.H.A.I.
4. **Pick an AI engine.** You can skip this; the Writer and every export work without one.
   - **Ollama (local, free, private):**
     1. Install it from [ollama.com/download](https://ollama.com/download) and start it.
     2. In B.H.A.I open **Settings → AI engine** and click **Download** next to `gemma4:12b`, a 7.6 GB download. You can also run `ollama pull gemma4:12b` in a terminal.
   - **Gemini (free key):** create a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and paste it into **Settings → AI engine**.
   - **Groq (free key):** create a key at [console.groq.com/keys](https://console.groq.com/keys) and paste it into the same place.

The engine pill in the top bar shows what's connected. Set to **Auto**, B.H.A.I uses Ollama when it's running, then your Gemini key, then your Groq key.

## Quick start: macOS and Linux

```sh
./start.sh
```

## Running it by hand

```sh
python -m venv .venv
.venv\Scripts\activate              # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

`run.py` takes these options. They also work after `start.bat` or `./start.sh`.

| Option | Effect |
|---|---|
| `--port 9000` | Use another port. If the port is busy, the next free one is used. |
| `--host 0.0.0.0` | Let phones and other computers on your Wi-Fi open B.H.A.I. They need the key in the "On your network" address it prints. |
| `--no-browser` | Don't open a browser tab. |
| `--reload` | Restart when the code changes (development). |

Starting B.H.A.I a second time just opens the copy that's already running.

### Settings file

Copy `.env.example` to `.env` to change defaults: port, Ollama address and model, context size, server-wide API keys and limits. Every option is explained in the file. If you already set `OLLAMA_HOST` for Ollama, B.H.A.I reads that too.

---

## Choosing an engine

| | Ollama | Gemini | Groq |
|---|---|---|---|
| Cost | Free | Free tier | Free tier |
| Internet | Only to download the model | Needed | Needed |
| Privacy | Everything stays on your computer | Sent to Google (see the note above) | Sent to Groq |
| Speed | Depends on your GPU. The first request loads the model. | Fast, and handles long stories in big parts | Very fast; tighter free limits, so stories go in smaller parts |

B.H.A.I chooses a model for you, and you can override it in Settings:
- **Ollama:** `gemma4:12b` if it's installed, otherwise the best chat model you have.
- **Gemini:** the best available Flash model.
- **Groq:** the best available model.

`gemma4:12b` is the recommended Ollama model. It handles Tamil, Hindi and the other languages well and runs comfortably on a GPU with 10 GB or more. Settings lists lighter options for smaller machines.

---

## Writer shortcuts

| Keys | Action |
|---|---|
| Enter | New element: Scene → Action, Character → Dialogue, Dialogue → Character, Transition → Scene |
| Enter on an empty line | Change it: an empty Action becomes a Scene Heading, anything else becomes Action |
| Tab | Change the element type: Action → Character → Transition, Dialogue ↔ Parenthetical |
| Tab at the end of dialogue | Add a parenthetical after it |
| Shift+Tab | Cycle the element type backwards |
| Ctrl/⌘ + 1 … 7 | Scene, Action, Character, Parenthetical, Dialogue, Transition, Shot |
| `(` in empty dialogue | Start a parenthetical |
| Tab / Enter in a suggestion list | Accept a character, location, time or transition |
| Ctrl/⌘+Z · Ctrl/⌘+Shift+Z | Undo · Redo |
| Ctrl/⌘+S | Save now (it also saves automatically) |
| Backspace at the start | Join with the line above, or delete an empty line |
| Alt+1 · Alt+2 | Switch between Converter and Writer |

---

## Your scripts and backups

Scripts live in your browser, tied to the address you opened (for example `http://127.0.0.1:8000`). Clearing the browser's site data deletes them.

**Settings → Data & privacy → Download backup** saves every script and your conversion history in one file. API keys are never included. **Restore from backup** brings everything back, in this browser or another one. If a script already exists, the newer copy wins.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| A blank page after opening `web/index.html` directly | The interface needs the server. Open the address that `start.bat` prints. |
| "Ollama isn't running" | Start the Ollama app (check the tray icon) or run `ollama serve`. |
| "Model not installed" | Use Settings → AI engine → Download, or run `ollama pull gemma4:12b`. |
| The first Ollama conversion is slow | Ollama loads the model into memory on the first request; later requests are much faster. For very long stories, a Gemini key is quicker. |
| "Rate limit" from Gemini or Groq | B.H.A.I waits and retries automatically. Free tiers allow a limited number of requests per minute. |
| My scripts disappeared | Check the address bar. If port 8000 was busy, B.H.A.I started on 8001, and scripts saved at :8000 appear again once :8000 is used. Back up regularly from Settings. |
| "Your version was saved as … (from another tab)" | The same script was edited in two tabs at once. Nothing was lost: both versions are in the Writer's Scripts list. With one tab idle, it simply picks up the other tab's changes. |
| "That request is too large" | Requests are capped (32 MB, 2 million pasted characters, 40,000 elements) so one paste can't freeze the app. Raise the limits in `.env` if you really need to. |
| Opening it from a phone | Start with `start.bat --host 0.0.0.0`, allow Python through Windows Firewall when asked, and open the "On your network" address it prints (it ends in `?key=…`; the phone remembers it for 30 days). Use this on networks you trust: pages travel unencrypted. Each device keeps its own scripts. |

Developed and tested in Chrome. Any current Chromium browser (Edge, Brave, Arc) works the same.

---

## How it works

```
run.py                  launcher: checks Python and packages, picks a free port, opens the browser
bhai/
  main.py               FastAPI app: JSON + streaming API, serves the web UI and fonts
  config.py             settings from environment variables / .env
  languages.py          the 11 languages: slugline words, transitions, fonts, example scenes
  parser.py             streaming parser: tagged lines, JSON, Fountain or plain text → screenplay elements
  pipelines.py          convert / assist / translate: chunking, character continuity, overlap removal, retries
  chunker.py            splits long stories at scene and paragraph boundaries
  ai/                   Ollama, Gemini and Groq engines, prompts, engine selection
  exporters/            PDF, DOCX, FDX, Fountain, TXT, plus shared pagination (layout.py)
  importers/            FDX, Fountain and plain-text import
web/                    React UI. No build step: the browser compiles the JSX on load.
fonts/                  bundled fonts (Courier Prime, Cousine, Noto Sans Tamil/Devanagari/CJK)
tests/                  pytest suite, plus fake Ollama/Gemini/Groq servers for offline testing
```

The model is asked for one screenplay element per line, each tagged with its type (`H:` heading, `A:` action, `C:` character, `P:` parenthetical, `D:` dialogue, `T:` transition, `S:` shot). That format streams well and works the same in every language. When a model ignores it, the parser falls back to JSON, Fountain or plain-text heuristics. A normalizer then repairs the structure: dialogue with no speaker, a character cue with no lines, and headings or transitions written as action.

### API

Interactive docs: **http://127.0.0.1:8000/api/docs**

| Endpoint | Does |
|---|---|
| `POST /api/convert` | Story → screenplay. Streams NDJSON events: `start`, `progress`, `partial`, `element`, `warning`, `done`, `error`. Send `"stream": false` for one JSON reply. |
| `POST /api/assist` | Writer AI actions: continue, rewrite, dialogue, expand, ideas, format, custom |
| `POST /api/translate` | Translate a screenplay, keeping its structure and names |
| `POST /api/export` | Screenplay → pdf / fdx / docx / fountain / txt |
| `POST /api/import` | .fdx, .fountain or text → screenplay |
| `POST /api/parse` | Rough text → screenplay elements, with no AI |
| `POST /api/stats` | Page count, runtime, scenes and words |
| `POST /api/engines/status` · `/models` · `/test` | Which engine is ready, its models, and a quick key test |
| `POST /api/ollama/pull` | Download an Ollama model, streaming progress |
| `GET /api/health` · `/api/config` | Health check · languages and limits |

```sh
curl -s http://127.0.0.1:8000/api/convert -H "Content-Type: application/json" \
  -d '{"story": "Rain on the platform. Meera runs in, too late. The tea seller shrugs: the last train has gone.", "language": "English", "stream": false}'
```

### Development

```sh
pip install -r requirements-dev.txt
python -m pytest                       # 185 tests: parser, exporters, API, engines, security, properties
```

The suite includes regression tests for every finding of the v1.1 security and robustness review
(`tests/test_security.py`, `tests/test_robustness.py`), property-based tests with Hypothesis
(`tests/test_properties.py`) and browser tests that run when Playwright and Chrome are installed
(`tests/test_ui.py`).

To try the full app without a real model, start a fake Ollama and point B.H.A.I at it:

```sh
python -m tests.fake_engines --port 11500
OLLAMA_URL=http://127.0.0.1:11500 python run.py      # Windows: set OLLAMA_URL=... then python run.py
```

---

## Roadmap

- One-click desktop installer (PyInstaller). `bhai/paths.py` already resolves bundled files in a frozen build.
- Precompiled UI bundle, so the browser no longer compiles JSX on load.
- Optional hosted version with accounts and cloud sync.

## Credits

- **[Scrite](https://github.com/teriflix/scrite)** (GPL-3.0) was studied as a reference for element behaviour, Final Draft file structure and page metrics. B.H.A.I contains no Scrite code.
- Scrite, Celtx and Final Draft were reference points for the interface. Page layout follows standard US screenplay format: 12-point Courier, a 1.5″ left margin, about 55 lines per page.
- Fonts under the SIL Open Font License: Courier Prime, Cousine, Noto Sans Tamil, Noto Sans Devanagari, Noto Sans JP/KR/SC, Space Grotesk and JetBrains Mono. The licence files are in `fonts/`.
- React and Babel (MIT), and Swagger UI 5.36.0 for the API docs (Apache-2.0), are in `web/vendor/` with their licences. The Python packages in `requirements.txt` are under their own licences.

## License

[MIT](LICENSE). Use it, change it, share it.

B.H.A.I is an independent project. Final Draft, Celtx and Scrite are trademarks of their respective owners, and B.H.A.I is not affiliated with or endorsed by any of them.

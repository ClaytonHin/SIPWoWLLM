# WoW Talent Advisor

A desktop app for **World of Warcraft: Midnight** that lets you pick your class and spec, browse every known talent build (with copyable in-game import codes and a screenshot of each tree), and ask a locally-run AI model free-text questions about which build fits your situation — all offline, no browser required.

The chat side is a real RAG (retrieval-augmented generation) pipeline: guide text scraped from icy-veins.com is chunked and embedded once into a local vector index, and at question time the most relevant chunks are retrieved and handed to a small local LLM (a 3B-parameter Qwen model, run through llama.cpp) to generate a grounded, sourced answer — entirely on your own machine, no API calls.

## Features

- **Reference panel** — pick a class and spec, instantly see every known build for it: hero talent, content type (Raid/Mythic+/Delves/etc.), a screenshot of the talent tree, a description, and a one-click copy button for the import code. This comes straight from a local SQLite database, not the AI model, so it's always complete and accurate.
- **Chat panel** — ask a free-text question ("what talents should I get for raiding?", "how many stacks of Bone Shield should I maintain?") and get a grounded answer with its sources listed underneath, streamed in as it generates.
- **Class/spec auto-detection** — if your question mentions a different class or spec than what's currently selected, the app switches the reference panel to match and tells you it did so.
- **Guardrails against hallucination** — the model is never asked to produce a talent import code itself (codes are always inserted directly from the database); direct number questions (cooldowns, durations, stack counts) bypass the model entirely and show the exact source sentence instead; and every generated answer carries a disclaimer plus its retrieved sources so you can verify anything that looks off.
- **Runs on CPU or GPU** — auto-detects an NVIDIA/AMD GPU and offloads to it if a GPU-enabled `llama-cpp-python` build is installed, falling back to CPU automatically otherwise. CPU-only is a hard requirement, not an afterthought — not everyone playing has a GPU.

## How it works

The project is split into two separate workflows:

|  | Maintainer workflow | End-user app |
|---|---|---|
| Runs | Occasionally, when talents change | Every time you play |
| Needs internet? | Yes (to scrape icy-veins.com) | No |
| Dependencies | Playwright + LangChain + llama-cpp-python + faiss-cpu | LangChain + llama-cpp-python + faiss-cpu |
| Output | `data/` folder (SQLite DB, screenshots, vector index) | Reads `data/`, writes nothing back |

**Maintainer side:** the scraper renders each talent-build page with Playwright, extracts hero talents, import codes (via clipboard interception, since the site copies to clipboard rather than exposing the code in the DOM), descriptions, and a cropped screenshot of each talent tree, plus the Rotation/Stats guide pages. Everything is validated (missing/malformed data is logged and excluded, never silently stored) before being written to `data/talents.db`. A separate indexing step chunks the validated data, embeds it with a local GGUF embedding model, and builds a FAISS vector index under `data/vector_index/`.

**End-user side:** the app loads the pre-built `data/` folder — no scraping or internet access needed. Picking a class/spec queries SQLite directly for the reference panel. Typing a question runs it through the FAISS index (filtered to your selected class/spec) to retrieve relevant chunks, then either answers deterministically (import-code questions, numeric-fact questions) or hands the retrieved context to the local chat model for a grounded, sourced response.

## Repo structure

```
SIP/
├── app/                      # end-user app — GUI, retrieval, chat pipeline
│   ├── main.py                   # entry point
│   ├── gui.py                    # Tkinter window (reference panel + chat)
│   ├── chat.py                   # RAG chat chain + deterministic guards
│   ├── retrieval.py              # FAISS search + relevance threshold
│   ├── database.py               # reference panel SQLite queries
│   └── hardware.py               # CPU thread count / GPU detection
├── scraper/                  # maintainer-only — scraping + indexing
│   ├── scrape_talents.py         # main scrape entry point
│   ├── extract_talent_page.py    # per-page talent/build extraction
│   ├── extract_guide_sections.py # Rotation/Stats guide extraction
│   ├── clipboard.py              # import-code capture via clipboard intercept
│   ├── screenshot.py             # talent-tree screenshot cropping
│   ├── validate.py               # data validation before DB insert
│   ├── db.py                     # SQLite schema + insert helpers
│   ├── build_chunks.py           # DB rows -> embeddable text chunks
│   ├── embed_chunks.py           # chunk embedding (nomic-embed-text)
│   └── build_index.py            # builds the FAISS index
├── data/                     # talents.db, screenshots/, vector_index/
├── models/                   # GGUF model files (see Setup below)
├── Class_URLs.txt            # source URLs the scraper reads
├── requirements.txt          # end-user app dependencies
└── requirements-scraper.txt  # maintainer-only dependencies (adds Playwright)
```

## Tech stack

| Piece | Tool |
|---|---|
| Scraping | [Playwright](https://playwright.dev/python/) |
| Data store | SQLite (Python's built-in `sqlite3`) |
| Embeddings | `LlamaCppEmbeddings` (LangChain) + `nomic-embed-text-v1.5` (GGUF) |
| Vector store | [FAISS](https://github.com/facebookresearch/faiss) (`faiss-cpu`) |
| RAG orchestration | LangChain (LCEL: `prompt \| model \| parser`) |
| Generation | `ChatLlamaCpp` wrapping `Qwen2.5-3B-Instruct` (GGUF) |
| GUI | Tkinter/ttk (ships with Python, no install step) |

## Setup

### Both workflows need

1. Python 3.10+ installed.
2. (Recommended) a virtual environment: `python -m venv .venv`, then activate it.
3. Two GGUF model files, placed in `models/`:
   - `nomic-embed-text-v1.5.Q8_0.gguf` — the embedding model
   - `qwen2.5-3b-instruct-q8_0.gguf` — the chat model

   Both are freely available on Hugging Face (search `nomic-embed-text-v1.5-GGUF` and `Qwen2.5-3B-Instruct-GGUF`). Grab the `Q8_0` quantization of each to match the filenames above.

### Maintainer workflow (rebuilding the data)

```bash
pip install -r requirements-scraper.txt
playwright install chromium

python -m scraper.scrape_talents   # scrapes all 40 talent-build pages + guides into data/talents.db
python -m scraper.build_index      # chunks + embeds + builds data/vector_index/
```

Re-running these two commands is the entire "update for a new patch" workflow — review the printed scrape report for any failed/excluded pages before committing the updated `data/` folder.

### End-user app

```bash
pip install -r requirements.txt
python -m app.main
```

Note the `-m` — the app uses relative imports within its package, so it must be launched as a module (`python -m app.main`), not run directly as a script (`python app/main.py`).

First launch loads both GGUF models into memory, which takes a few seconds to a couple of minutes depending on your hardware. After that, everything is instant — the data ships pre-built, nothing is downloaded or scraped at runtime.

## Design notes

A few deliberate choices worth knowing about if you're reading the code:

- **The reference panel never depends on the AI model.** Every build's import code, description, and screenshot comes straight from validated scrape data — the chat model is never in the loop for that.
- **The chat model never produces an import code itself.** Any code shown in a chat answer is inserted by the app from the database, never generated text.
- **Numeric questions bypass the model entirely.** Testing found small local models reliably misstate specific numbers (cooldowns, durations, stack counts) even when the correct value is right there in their context. Rather than trust the model to copy a number correctly, these questions are detected and answered by showing the exact source sentence instead.
- **Every generated answer carries a disclaimer and its sources.** So a wrong-looking answer can be traced back to whether it's a retrieval problem (wrong chunks found) or a generation problem (right chunks, wrong summary) in seconds.

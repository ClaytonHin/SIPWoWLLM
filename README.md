# WoW Talent Advisor

A desktop app for **World of Warcraft: Midnight** that lets you pick your class and spec, browse every known talent build (with copyable in-game import codes and a screenshot of each tree), and ask a locally-run AI model free-text questions about which build fits your situation — all offline, no browser or alt-tabbing required.

The chat side is a real RAG (retrieval-augmented generation) pipeline: guide text is embedded into a local vector index, and at question time the most relevant chunks are retrieved and handed to a small local LLM (a 3B-parameter Qwen model, run through llama.cpp) to generate a grounded, sourced answer — entirely on your own machine, no API calls, no internet required once installed.

## Features

- **Reference panel** — pick a class and spec, instantly see every known build for it: hero talent, content type (Raid/Mythic+/Delves/etc.), a screenshot of the talent tree, a description, and a one-click copy button for the import code. This comes straight from a local database, not the AI model, so it's always complete and accurate.
- **Chat panel** — ask a free-text question ("what talents should I get for raiding?", "how many stacks of Bone Shield should I maintain?") and get a grounded answer with its sources listed underneath, streamed in as it generates.
- **Class/spec auto-detection** — if your question mentions a different class or spec than what's currently selected, the app switches the reference panel to match and tells you it did so.
- **Runs on CPU or GPU** — auto-detects an NVIDIA/AMD GPU and offloads to it if a GPU-enabled `llama-cpp-python` build is installed, falling back to CPU automatically otherwise. CPU-only is a hard requirement, not an afterthought — not everyone playing has a GPU.

## Setup

1. Install Python 3.10+ if you don't already have it.
   
2. (Recommended) create a virtual environment: python -m venv .venv
  
3. Install dependencies:
   pip install -r requirements.txt

4. Download two GGUF model files and place them in the `models/` folder:
   - nomic-embed-text-v1.5.Q8_0.gguf — the embedding model
   - qwen2.5-3b-instruct-q8_0.gguf — the chat model
   Both are freely available on Hugging Face (search `nomic-embed-text-v1.5-GGUF` and `Qwen2.5-3B-Instruct-GGUF`). Grab the `Q8_0` quantization of each to match the filenames above.
   
6. Run the app:
   python -m app.main

First launch loads both models into memory, which takes a few seconds to a couple of minutes depending on your hardware. After that, everything is instant.

## Using the app

1. Pick your class and spec from the dropdowns at the top.
2. The reference panel on the left fills in with every known build for that spec — browse the screenshots, descriptions, and click **Copy Code** to grab an import code straight into your clipboard for use in-game.
3. Type a question in the chat box on the right and hit **Ask** (or Enter) for a grounded answer with sources. If your question mentions a different class or spec than what's selected, the app will switch to match automatically.

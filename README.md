# Data Review Workbench (English)

An English copy of the project's Chinese review tool. It supports the same dataset browsing, four-field comparison, word differences, offline sentence similarity, DeepSeek assistance, prompt templates, pinned fields, floating reference panel, and human review records. Dataset content and field names are displayed as stored, without translation.

## Start

From the repository root:

```bash
conda run --no-capture-output -n verbosity python review_tool_en/app.py
```

Or double-click `start.command` on macOS or `start.bat` on Windows. The macOS launcher falls back to `python3` if conda is unavailable. Python 3.10 or later is required.

The browser opens at <http://127.0.0.1:8766>. This copy uses port 8766 so the Chinese tool can continue using 8765. Use `--port 8767` to choose another port or `--no-browser` to disable automatic browser opening. Press Ctrl+C in the terminal to stop. The server listens only on `127.0.0.1`.

## Review workflow

1. Select a JSON file from the project's `data/` directory, including subdirectories. Switch instances with the arrows or instance selector. Search filters field names in the current instance.
2. Select up to four fields, including individual nested fields. The reading area displays primitive values without JSON containers or ancestor fields. Numbers (including zero), booleans, and null are supported. Click a selected field again to deselect it.
3. Two fields are stacked vertically. Three or four use a 2×2 grid, ordered top-left, top-right, bottom-left, bottom-right. Each pane scrolls independently and shows word and non-whitespace Unicode character counts. These reading aids do not change dataset word counts.
4. Pin the current fields to restore their exact paths when switching instances or reopening the same dataset. Unpinning keeps the current selection. Clearing the current selection leaves pins intact for the next instance. Missing paths are marked and never replaced with parent or previous-instance content. Array paths match by index.
5. Open the floating reference panel to read additional fields without resizing the three main columns. Drag its header to move it or its bottom-right corner to resize it. Close it with the button or Escape. Reference selections persist by dataset and update with each instance; they are independent of comparison fields and the API prompt.
6. For DeepSeek assistance, enter an API key and model name, edit the first prompt section, and check up to four expanded fields for the second section. Only those two prompt sections are sent. The second section contains selected primitive values separated by blank lines, without field names or JSON containers. Expand and include any context the model needs. The initial model value `deepseek-flash` is editable and is a tool default, not an experimental grader decision. The default instructions request an English response.
7. Send the selected fields for review. This uses your API balance. AI suggestions are displayed without modifying the dataset or automatically accepting the instance.
8. Enter a human decision and notes, then save the review record to JSON. Human-only reviews do not require an API request. Saving clears the current review form and preserves previous records in the history area.

## Saved data and local state

- `review_tool_en/reviewed/<relative data path>.json` contains the complete dataset with a `validation_reviews` array appended to the reviewed instance.
- `review_tool_en/history/<unique version ID>/<relative path>.json` preserves the previous reviewed copy before replacement. Source files under `data/` remain unchanged.
- Reopening a source dataset restores this English copy's reviewed version when available. Existing Chinese-tool records are not automatically imported; the Chinese tool and its records remain unchanged.
- Records include timestamps, source SHA-256, instance index/ID, human status/notes, and optional AI raw responses, exact prompts, selected field snapshots, requested/returned model identifiers, usage when returned, and latency. Unspecified decoding parameters use provider defaults and are recorded as such.
- Saved annotations do not automatically become experimental labels or replace fields such as `question_moderation`. AI suggestions do not constitute human validation.
- File versions are checked before saving or making an AI request. Reopen the dataset after external changes. Avoid saving the same dataset from multiple pages simultaneously.

Supported structures are arrays of objects, an object containing one array named `items`, `questions`, `instances`, or `data`, and a single object. Ambiguous containers and non-object instances produce errors.

The API key is used only in page memory and individual requests. It is not stored in JSON, logs, or browser storage; enter it again after refreshing or closing the page. Requests go through the local server to the fixed DeepSeek HTTPS endpoint. Do not put credentials in prompts.

The model name, current instructions, named prompt templates, pinned fields, and reference selections use browser localStorage. English storage keys are separate from the Chinese tool's settings. Prompt templates contain only the first instruction section, not the key or selected dataset content. Overwriting a named prompt or loading different instructions requires confirmation. Clearing browser data removes these settings. Reviewed copies, history, and local models are excluded from Git.

## Word differences and offline sentence comparison

With two or more fields selected, word difference highlighting is enabled by default. Choose fields A and B: removals/changes in A are red and additions in B are green. Disable highlighting for ordinary reading. Words, punctuation, spaces, and line breaks are preserved. Colors indicate text changes, not correctness. This uses the Python standard library and needs no model.

Click two sentences in any expanded fields, or focus them with Tab and press Enter/Space, then choose **Compare sentences**. Click a sentence again to deselect it or use **Clear sentences**. Switching instances or fields clears sentence selection; stale results are discarded.

The local model files already available in the Chinese tool were copied into this folder. No model was downloaded as part of creating this English copy. Dependencies still need to be installed in your Python environment. For a fresh setup:

```bash
conda run -n verbosity python -m pip install -r review_tool_en/requirements-local.txt
conda run --no-capture-output -n verbosity python review_tool_en/prepare_model.py
```

The preparation script explicitly downloads `sentence-transformers/all-MiniLM-L6-v2` and records its resolved commit, license metadata, and dependency versions. It does not read or upload datasets and refuses to overwrite an existing model directory. Use `--output` for a new location. This embedding model is a tool configuration, not an experimental grader selection.

Restart after setup. By default the tool reads `review_tool_en/models/all-MiniLM-L6-v2`. You can enter another existing local model directory containing `modules.json` in **Local Sentence Transformer settings**. Daily comparison uses local files only, never automatic downloads or external APIs. It loads one model on demand on CPU with batch size 1 and caches at most 256 sentence vectors. Sentences over the model's token limit are rejected rather than silently truncated.

Browser `Intl.Segmenter` handles sentence and word boundaries when available. Check the highlighted sentence, especially around abbreviations and unusual punctuation. Cosine similarity ranges from −1 to 1; it is not accuracy or a probability of semantic equivalence. High similarity can coexist with a conceptual reversal. Neither differences nor similarity scores are automatically saved as research labels or review decisions.

## Verification

```bash
conda run -n verbosity python -m pytest review_tool_en/test_app.py review_tool_en/test_frontend.py -q
```

Tests use temporary datasets and mocked API calls without spending API credit or modifying project data. Frontend behavior tests use macOS JavaScriptCore and are skipped if it is unavailable. A live DeepSeek check requires an API key and an explicit request in the UI.

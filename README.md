# Data Review Workbench

A local workbench for reviewing JSON datasets: read, compare, get AI suggestions, and save human decisions.

> **Screenshot: workspace overview**
>
> Add an image here showing dataset navigation, comparison panes, and the review panel.

<!-- Replace the placeholder above with: ![Workspace overview](docs/images/overview.png) -->

## Quick start

Requires **Python 3.10+**. Put JSON files in `data/`, then double-click **`start.command`** (macOS) or **`start.bat`** (Windows).

Or run `python3 app.py` from this folder (`py -3 app.py` on Windows). Open [127.0.0.1:8766](http://127.0.0.1:8766) if the browser does not open automatically. An example dataset is included.

## Features

### Browse structured datasets

- Open JSON files from `data/`, including subdirectories, and move between instances with arrows or the instance selector.
- Search field names and select individual nested fields, including values inside arrays.
- Read values without surrounding JSON syntax. Text, numbers, zero, booleans, and null are supported; dataset content is displayed as stored.
- Pin up to four field paths to restore the same view across instances and when reopening a dataset. Missing fields are marked explicitly.

### Read and compare up to four fields

- Expand a question, reference answer, rubric, or candidate answer into its own reading pane.
- Compare two fields vertically or three to four fields in a **2×2 grid**. Each pane scrolls independently.
- See word and non-whitespace character counts beneath each field.
- Choose any two expanded fields for **word difference highlighting**: red marks removed or changed text in A; green marks additions in B. Toggle highlighting off for ordinary reading.

> **Screenshot: four-field comparison**
>
> Add an image here showing the 2×2 layout, word counts, and highlighted differences.

<!-- Replace the placeholder above with: ![Four-field comparison](docs/images/comparison.png) -->

### Keep references within reach

Open a floating reference panel for extra context without shrinking the main columns. Add multiple reference fields, drag the panel to move it, and resize it from the bottom-right corner. References follow the current instance and remain selected after closing and reopening the panel.

### Compare sentence meaning offline

Click two sentences in any expanded panes, then choose **Compare sentences** to calculate cosine similarity with a local Sentence Transformer model. Sentence selection also supports Tab and Enter/Space.

The model runs on CPU and uses local files without uploading text or downloading automatically. Similarity is a reading aid, not a correctness score: even a reversed claim can have high similarity. Setup is optional; the other review features work without it.

### Get DeepSeek review suggestions

- Enter your API key and an editable model name.
- Write your instructions in **Prompt · Section 1**, then save named prompt templates for reuse across datasets.
- Check up to four expanded fields for **Prompt · Section 2**. Preview the exact text before sending; field names and JSON wrappers are omitted.
- Send those two prompt sections to DeepSeek and read the suggestions beside your dataset. Reference-panel fields are only included if you also expand and check them.

API requests use your DeepSeek balance. The key stays in page memory and must be re-entered after refresh. AI suggestions remain separate from your human decision.

> **Screenshot: assisted review**
>
> Add an image here showing saved prompts, selected input fields, and an AI review result. Hide your API key.

<!-- Replace the placeholder above with: ![Assisted review](docs/images/assisted-review.png) -->

### Save decisions with review evidence

Choose **Pending human confirmation**, **Accepted**, **Needs changes**, or **Rejected**, add notes, and save. Human-only reviews do not require an API key.

- A complete dataset copy is saved under `reviewed/`, with records appended to the instance's `validation_reviews` array. The source stays unchanged.
- Previous saved copies are preserved under `history/`; reopening a dataset restores its reviewed copy when available.
- Records include timestamps, instance identity, source SHA-256, human notes, and optional AI prompts, selected field snapshots, raw responses, model identifiers, usage, and latency.
- Saved records can be inspected per instance. External file changes are checked before saving or requesting AI review.

## Supported JSON

An array of objects, a single object, or an object containing one array named `items`, `questions`, `instances`, or `data`. Ambiguous containers and non-object instances are rejected.

## Optional setup and settings

<details>
<summary>Local sentence similarity</summary>

Run from this folder using Python 3.10+:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python prepare_model.py
```

On Windows, use `py -3 -m venv .venv` and replace `.venv/bin/python` with `.venv\Scripts\python.exe`.

Skip `prepare_model.py` if `models/all-MiniLM-L6-v2/modules.json` already exists. Installation and the initial model download require internet access; daily comparison runs offline. The preparation script records the resolved model revision and refuses to overwrite an existing model.

Restart with the launcher, which prefers `.venv`. To use another downloaded model, enter its directory in **Local Sentence Transformer settings**. Sentences exceeding the model's token limit are rejected rather than silently truncated.

</details>

<details>
<summary>Startup options, saved settings, and moving the tool</summary>

- `--port 8767`: choose another port; `--no-browser`: skip opening the browser.
- `--data-dir "/path/to/datasets"`: read an existing data folder instead of the default `data/` beside `app.py`. Relative paths are resolved from the terminal's current directory. Input must not overlap `reviewed/` or `history/`.
- Reviewed copies are matched by relative filename. Use distinct subfolder/file names across datasets, or separate tool copies for unrelated data folders with identical names.
- Prompt templates, current instructions, model name, pins, and reference selections are stored in the browser. Changing browser or port uses separate settings; clearing browser data removes them.
- When moving the tool, keep its code and `static/` together. Carry `data/`, `reviewed/`, `history/`, and `models/` to retain datasets, work, and local models. Recreate `.venv` on a new computer.
- The server listens on `127.0.0.1` only. Press Ctrl+C in the terminal to stop it.

</details>

<details>
<summary>Run tests</summary>

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
```

Use the same interpreter for installation and testing. Tests use temporary datasets and mocked API calls. Frontend behavior tests use macOS JavaScriptCore and are skipped where unavailable.

</details>

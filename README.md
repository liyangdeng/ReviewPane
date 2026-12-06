# Data Review Workbench

A local workbench for reviewing JSON datasets: read, compare, get AI suggestions, and save human decisions.

> **Screenshot: workspace overview**
>
> Add an image here showing dataset navigation, comparison panes, and the review panel.

<!-- Replace the placeholder above with: ![Workspace overview](docs/images/overview.png) -->

## Quick start

Requires **Python 3.10+**. First configure **venv or Conda** using the [setup commands below](#environment-setup-and-settings). All Python dependencies, including Sentence Transformer and the test runner, are in `requirements.txt`.

Then put JSON files in `data/` and run **`start.command`** or **`start.bat`**. Or activate your configured environment and run `python app.py`. Open [127.0.0.1:8766](http://127.0.0.1:8766) if the browser does not open automatically. An example dataset is included.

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

The model runs on CPU and uses local files without uploading text or downloading automatically during app use. It is downloaded during initial setup and loaded only when comparing sentences. Similarity is a reading aid, not a correctness score: even a reversed claim can have high similarity.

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

## Environment setup and settings

<details>
<summary>Required setup: venv or Conda</summary>

Before starting the app, choose **venv or Conda** below. Both install `requirements.txt`, including Sentence Transformer, and prepare the local model. Run commands from this folder. Installation and the initial model download require internet access; daily comparison runs offline.

**Option A — venv**

macOS / Linux (with Python 3.12 installed):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python prepare_model.py
python app.py
```

Windows (PowerShell, with Python 3.12 installed; activation is not needed):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe prepare_model.py
.\.venv\Scripts\python.exe app.py
```

Use the command for your installed Python version (3.10+). Check the version before installing dependencies. If an existing `.venv` is broken or uses older Python, close the app and deactivate that environment, rename `.venv` to an unused backup name (for example `.venv-py37-backup`), then create a fresh environment. Upgrading pip alone does not upgrade Python.

**Option B — Conda**

With Conda installed, execute each command only after the previous one succeeds:

```bash
conda create -n review-tool python=3.12 -y
conda activate review-tool
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python prepare_model.py
python app.py
```

If `review-tool` already exists, skip creation, activate it and check `python --version` (3.10+ required) before installing dependencies. Do not create a venv inside your Conda environment.

Run each command only after the previous one succeeds. For later sessions, activate your environment and run `python app.py`; on Windows venv, use `.\.venv\Scripts\python.exe app.py`. The start scripts also remain available.

**Environment selection and models**

- Start scripts prefer an explicitly activated venv, then activated Conda, then the project's `.venv`. Without an environment, they stop and show setup instructions. An invalid selected environment produces an error instead of silently switching interpreters. The app also checks the environment and Sentence Transformer import before opening the server. To launch with Conda, run the start script from the activated terminal, or use `python app.py` directly.
- Run `prepare_model.py` only once. Skip it if `models/all-MiniLM-L6-v2/modules.json` already exists. The script refuses to overwrite an existing model directory; rename an incomplete directory before retrying. Model preparation records the resolved revision.
- The default model is `sentence-transformers/all-MiniLM-L6-v2`. To use another downloaded model, enter its directory in **Local Sentence Transformer settings**. Sentences exceeding the model's token limit are rejected rather than silently truncated.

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
python -m pytest -q
```

Run in the configured environment; pytest is included in `requirements.txt`. Tests use temporary datasets and mocked API calls. Frontend behavior tests use macOS JavaScriptCore and are skipped where unavailable.

</details>

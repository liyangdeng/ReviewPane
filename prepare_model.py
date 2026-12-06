"""Explicit one-time download of an embedding model, without dataset access."""
from __future__ import annotations

import sys

if sys.version_info < (3, 10):
    raise SystemExit('Python 3.10+ is required. Current: ' + sys.version.split()[0]
                     + '. Recreate your venv or Conda environment with a supported Python.')

import argparse
import json
import platform
import tempfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description='Download a local semantic comparison model (requires internet; no dataset is read or uploaded)')
    parser.add_argument('--model', default='sentence-transformers/all-MiniLM-L6-v2')
    parser.add_argument('--revision', default='main', help='Branch or exact commit; the resolved commit will be recorded')
    parser.add_argument('--output', type=Path, default=ROOT / 'models' / 'all-MiniLM-L6-v2')
    args = parser.parse_args()
    target = args.output.expanduser().resolve()
    if target.exists():
        parser.error('The target directory already exists. Specify a new directory to preserve the existing model.')
    try:
        from huggingface_hub import model_info
        from sentence_transformers import SentenceTransformer
    except ImportError:
        parser.error('In your activated environment, run: python -m pip install -r requirements.txt')
    info = model_info(args.model, revision=args.revision)
    print(f'Downloading {args.model} @ {info.sha}', flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.model-download-', dir=target.parent) as temporary:
        model = SentenceTransformer(args.model, revision=info.sha, device='cpu',
                                    trust_remote_code=False)
        stage = Path(temporary) / 'model'
        model.save_pretrained(str(stage))
        provenance = {'model_id': args.model, 'resolved_revision': info.sha,
                      'requested_revision': args.revision,
                      'downloaded_at': datetime.now(timezone.utc).isoformat(),
                      'license': info.card_data.to_dict().get('license') if info.card_data else None,
                      'python': platform.python_version(),
                      'packages': {name: version(name) for name in
                                   ('sentence-transformers', 'transformers', 'torch', 'huggingface-hub')}}
        (stage / 'review_tool_provenance.json').write_text(
            json.dumps(provenance, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        stage.rename(target)
    print(f'Model ready: {target}\nSentence comparison can now be used offline.', flush=True)


if __name__ == '__main__':
    main()

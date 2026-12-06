"""Validate the required application environment before opening the server."""
import importlib
import os
from pathlib import Path
import sys


def check_environment():
    conda_prefix = os.environ.get('CONDA_PREFIX')
    in_conda = conda_prefix and Path(conda_prefix).resolve() == Path(sys.prefix).resolve()
    if sys.prefix == sys.base_prefix and not in_conda:
        raise ValueError('A venv or Conda environment is required. '
                         'Follow the environment setup commands in README.md.')
    try:
        importlib.import_module('sentence_transformers')
    except Exception as error:
        raise ValueError('Sentence Transformer could not be loaded: ' + str(error)
                         + '. Run: python -m pip install -r requirements.txt '
                         'in your activated environment.') from error

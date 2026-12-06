"""Startup environment checks without loading model dependencies."""
import sys
import unittest
from unittest.mock import patch

import environment


class EnvironmentTests(unittest.TestCase):
    def test_global_python_rejected_before_import(self):
        with patch.dict(environment.os.environ, {}, clear=True), \
             patch.object(sys, 'prefix', sys.base_prefix), \
             patch.object(environment.importlib, 'import_module') as load:
            with self.assertRaisesRegex(ValueError, 'venv or Conda'):
                environment.check_environment()
        load.assert_not_called()

    def test_conda_accepted(self):
        with patch.dict(environment.os.environ, {'CONDA_PREFIX': sys.prefix}), \
             patch.object(environment.importlib, 'import_module') as load:
            environment.check_environment()
        load.assert_called_once_with('sentence_transformers')

    def test_venv_with_missing_dependency_gets_install_instructions(self):
        with patch.object(sys, 'prefix', '/test/venv'), \
             patch.object(environment.importlib, 'import_module', side_effect=ImportError('missing')):
            with self.assertRaisesRegex(ValueError, 'requirements.txt'):
                environment.check_environment()

    def test_venv_accepted(self):
        with patch.object(sys, 'prefix', '/test/venv'), \
             patch.object(environment.importlib, 'import_module'):
            environment.check_environment()


if __name__ == '__main__':
    unittest.main()

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from apps.recommendations.services.model_runtime import ModelRuntime


class ModelRuntimeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_loads_selected_version_once(self):
        (self.root / "v2").mkdir()
        artifacts = {"model_version": "v2"}
        inference = SimpleNamespace(load_artifacts=Mock(return_value=artifacts), rank_candidates=Mock())
        runtime = ModelRuntime(self.root, "v2")
        with patch("apps.recommendations.services.model_runtime.import_module", return_value=inference) as imp:
            first = runtime.get()
            self.assertIs(first, runtime.get())
        imp.assert_called_once_with("ml.inference")
        inference.load_artifacts.assert_called_once_with(self.root / "v2")
        self.assertIs(first.artifacts, artifacts)
        self.assertIs(first.ranker, inference.rank_candidates)
        self.assertIsNone(first.unavailable_reason)

    def test_missing_and_wrong_version_enable_fallback(self):
        with patch("apps.recommendations.services.model_runtime.import_module") as imp:
            absent = ModelRuntime(self.root, "v1").get()
        imp.assert_not_called()
        self.assertIsNone(absent.ranker)
        (self.root / "v1").mkdir()
        inference = SimpleNamespace(load_artifacts=Mock(return_value={"model_version": "v2"}))
        with patch("apps.recommendations.services.model_runtime.import_module", return_value=inference):
            wrong = ModelRuntime(self.root, "v1").get()
        self.assertIsNone(wrong.artifacts)
        self.assertIn("Версия", wrong.unavailable_reason)

    def test_missing_module_and_unreadable_artifacts(self):
        (self.root / "v1").mkdir()
        with patch("apps.recommendations.services.model_runtime.import_module",
                   side_effect=ModuleNotFoundError(name="ml.inference")):
            self.assertIsNone(ModelRuntime(self.root, "v1").get().ranker)
        inference = SimpleNamespace(load_artifacts=Mock(side_effect=ValueError("broken schema")))
        with patch("apps.recommendations.services.model_runtime.import_module", return_value=inference):
            self.assertIsNone(ModelRuntime(self.root, "v1").get().ranker)

    def test_invalid_version_is_rejected(self):
        for version in ("../v1", "v0", "v01", "v1/"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                ModelRuntime(self.root, version)

"""Ленивая загрузка выбранного комплекта ML для интеграции A19."""

from importlib import import_module
from pathlib import Path
import re
from threading import Lock
from typing import NamedTuple

from .ranking import Ranker


class LoadedModel(NamedTuple):
    ranker: Ranker | None
    artifacts: dict | None
    unavailable_reason: str | None


class ModelRuntime:
    """Переиспользовать один результат загрузки комплекта в процессе сайта."""

    def __init__(self, artifacts_root: Path, version: str):
        if not isinstance(version, str) or not re.fullmatch(r"v[1-9][0-9]*", version):
            raise ValueError("ML_MODEL_VERSION должна иметь вид v1, v2 и т. д.")
        self._directory = Path(artifacts_root) / version
        self._version = version
        self._model: LoadedModel | None = None
        self._lock = Lock()

    def get(self) -> LoadedModel:
        with self._lock:
            if self._model is None:
                self._model = self._load()
            return self._model

    def _load(self) -> LoadedModel:
        if not self._directory.is_dir():
            return LoadedModel(None, None, "Выбранный комплект модели отсутствует.")
        try:
            inference = import_module("ml.inference")
        except ModuleNotFoundError as error:
            if error.name not in {"ml", "ml.inference"}:
                raise
            return LoadedModel(None, None, "Модуль ранжирования ещё недоступен.")

        try:
            artifacts = inference.load_artifacts(self._directory)
        except (OSError, ValueError):
            return LoadedModel(None, None, "Комплект модели не прошёл загрузку.")
        if not isinstance(artifacts, dict) or artifacts.get("model_version") != self._version:
            return LoadedModel(None, None, "Версия загруженной модели не совпадает с выбранной.")

        return LoadedModel(inference.rank_candidates, artifacts, None)

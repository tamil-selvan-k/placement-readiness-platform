from __future__ import annotations

import gc
import logging
import threading
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class SelfDisposingModel[T]:
    """Ref-counted model wrapper that auto-unloads after a TTL of inactivity.

    Thread-safe via RLock. When ref_count drops to zero:
      - ttl > 0  -> schedule unload after ttl seconds
      - ttl == 0 -> unload immediately
      - ttl < 0  -> never unload
    """

    def __init__(
        self,
        model_id: str,
        load_fn: Callable[[], T],
        ttl: int,
        on_unload: Callable[[str], None] | None = None,
    ) -> None:
        self.model_id = model_id
        self._load_fn = load_fn
        self.ttl = ttl
        self._on_unload = on_unload

        self.ref_count: int = 0
        self._lock = threading.RLock()
        self._timer: threading.Timer | None = None
        self.model: T | None = None

    def _load(self) -> None:
        with self._lock:
            if self.model is not None:
                return
            start = time.perf_counter()
            self.model = self._load_fn()
            elapsed = time.perf_counter() - start
            logger.info("Model %s loaded in %.2fs", self.model_id, elapsed)

    def unload(self) -> None:
        with self._lock:
            if self.model is None:
                return
            if self.ref_count > 0:
                logger.warning(
                    "Cannot unload %s: %d active references",
                    self.model_id,
                    self.ref_count,
                )
                return
            if self._timer:
                self._timer.cancel()
                self._timer = None
            self.model = None
            gc.collect()
            logger.info("Model %s unloaded", self.model_id)
            if self._on_unload is not None:
                self._on_unload(self.model_id)

    def _acquire(self) -> None:
        with self._lock:
            self.ref_count += 1
            if self._timer:
                self._timer.cancel()
                self._timer = None

    def _release(self) -> None:
        with self._lock:
            self.ref_count -= 1
            if self.ref_count <= 0:
                self.ref_count = 0
                if self.ttl > 0:
                    self._timer = threading.Timer(self.ttl, self.unload)
                    self._timer.daemon = True
                    self._timer.start()
                elif self.ttl == 0:
                    self.unload()

    def __enter__(self) -> T:
        with self._lock:
            if self.model is None:
                self._load()
            self._acquire()
            assert self.model is not None
            return self.model

    def __exit__(self, *_args: object) -> None:
        self._release()


class BaseModelManager[T](ABC):
    """Abstract pool of SelfDisposingModel instances keyed by model_id."""

    def __init__(self, ttl: int) -> None:
        self.ttl = ttl
        self._models: OrderedDict[str, SelfDisposingModel[T]] = OrderedDict()
        self._lock = threading.Lock()

    @abstractmethod
    def _create_model(self, model_id: str) -> T:
        ...

    def _handle_unload(self, model_id: str) -> None:
        with self._lock:
            self._models.pop(model_id, None)

    def get_model(self, model_id: str) -> SelfDisposingModel[T]:
        with self._lock:
            if model_id in self._models:
                return self._models[model_id]
            wrapper: SelfDisposingModel[T] = SelfDisposingModel(
                model_id=model_id,
                load_fn=lambda: self._create_model(model_id),
                ttl=self.ttl,
                on_unload=self._handle_unload,
            )
            self._models[model_id] = wrapper
            return wrapper

    def unload_all(self) -> None:
        """Unload all models in the pool.

        Race-free shutdown: drain ``_models`` atomically while holding the lock
        so that any concurrent ``get_model()`` call either observes an empty
        dict (and creates a fresh entry that won't be unloaded) or observes the
        entry before it was removed (and uses it safely via ref-counting).
        Calling ``wrapper.unload()`` outside the lock means ``_handle_unload``
        finds nothing left to pop — no phantom removal of a freshly-created
        entry.
        """
        with self._lock:
            snapshot = dict(self._models)
            self._models.clear()
        for wrapper in snapshot.values():
            wrapper.unload()

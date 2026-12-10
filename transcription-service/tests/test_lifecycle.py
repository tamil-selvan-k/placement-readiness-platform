from __future__ import annotations

from unittest.mock import MagicMock

from app.lifecycle import BaseModelManager, SelfDisposingModel


class TestSelfDisposingModel:
    def test_load_on_enter(self) -> None:
        load_fn = MagicMock(return_value="mock-model")
        wrapper: SelfDisposingModel[str] = SelfDisposingModel(
            model_id="test", load_fn=load_fn, ttl=-1
        )
        assert wrapper.model is None
        with wrapper as model:
            assert model == "mock-model"
            assert wrapper.ref_count == 1
        load_fn.assert_called_once()

    def test_ref_counting(self) -> None:
        wrapper: SelfDisposingModel[str] = SelfDisposingModel(
            model_id="test", load_fn=lambda: "model", ttl=-1
        )
        with wrapper:
            assert wrapper.ref_count == 1
            with wrapper:
                assert wrapper.ref_count == 2
            assert wrapper.ref_count == 1
        assert wrapper.ref_count == 0

    def test_unload_clears_model(self) -> None:
        wrapper: SelfDisposingModel[str] = SelfDisposingModel(
            model_id="test", load_fn=lambda: "model", ttl=-1
        )
        with wrapper:
            pass
        wrapper.unload()
        assert wrapper.model is None

    def test_unload_with_active_refs_is_noop(self) -> None:
        wrapper: SelfDisposingModel[str] = SelfDisposingModel(
            model_id="test", load_fn=lambda: "model", ttl=-1
        )
        with wrapper:
            wrapper.unload()
            assert wrapper.model is not None

    def test_ttl_zero_unloads_immediately(self) -> None:
        callback = MagicMock()
        wrapper: SelfDisposingModel[str] = SelfDisposingModel(
            model_id="test", load_fn=lambda: "model", ttl=0, on_unload=callback
        )
        with wrapper:
            pass
        assert wrapper.model is None
        callback.assert_called_once_with("test")

    def test_ttl_negative_never_unloads(self) -> None:
        wrapper: SelfDisposingModel[str] = SelfDisposingModel(
            model_id="test", load_fn=lambda: "model", ttl=-1
        )
        with wrapper:
            pass
        assert wrapper.model is not None


class ConcreteManager(BaseModelManager[str]):
    def __init__(self, ttl: int = -1) -> None:
        super().__init__(ttl=ttl)
        self.create_calls: list[str] = []

    def _create_model(self, model_id: str) -> str:
        self.create_calls.append(model_id)
        return f"model-{model_id}"


class TestBaseModelManager:
    def test_get_model_creates_wrapper(self) -> None:
        manager = ConcreteManager()
        wrapper = manager.get_model("v1")
        assert wrapper.model_id == "v1"
        with wrapper as model:
            assert model == "model-v1"

    def test_get_model_returns_same_wrapper(self) -> None:
        manager = ConcreteManager()
        w1 = manager.get_model("v1")
        w2 = manager.get_model("v1")
        assert w1 is w2

    def test_unload_all(self) -> None:
        manager = ConcreteManager()
        with manager.get_model("a"):
            pass
        with manager.get_model("b"):
            pass
        manager.unload_all()
        assert len(manager._models) == 0

    def test_multiple_models(self) -> None:
        manager = ConcreteManager()
        with manager.get_model("a") as m1:
            assert m1 == "model-a"
        with manager.get_model("b") as m2:
            assert m2 == "model-b"
        assert manager.create_calls == ["a", "b"]

"""A busy language model must not stop the rest of the API (NFR-01, FR-18)."""

import threading

import pytest

from app import extraction as ex
from app.model_gate import ModelBusy, ModelGate

EMPTY = '{"entities": []}'


class SlowModel:
    """A model that answers only when the test allows it, and counts the calls inside."""

    def __init__(self):
        self.finish = threading.Event()
        self.started = threading.Semaphore(0)
        self.lock = threading.Lock()
        self.now = self.most = 0

    def __call__(self, system, prompt, schema):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        self.started.release()
        assert self.finish.wait(10)
        with self.lock:
            self.now -= 1
        return EMPTY


def wait_until(condition):
    pause = threading.Event()
    for _ in range(500):
        if condition():
            return
        pause.wait(0.01)
    raise AssertionError("the condition did not become true")


def test_calls_run_one_by_one_and_the_extra_one_is_refused_at_once():
    model = SlowModel()
    gate = ModelGate(running=1, waiting=2, wait_seconds=10)
    chat = gate.limited(model)
    answers = []
    threads = [
        threading.Thread(target=lambda: answers.append(chat("s", "p", {}))) for _ in range(3)
    ]
    for thread in threads:
        thread.start()
    wait_until(lambda: gate._inside == 3)

    with pytest.raises(ModelBusy, match="too many"):
        chat("s", "p", {})

    model.finish.set()
    for thread in threads:
        thread.join(10)
    assert answers == [EMPTY] * 3
    assert model.most == 1
    assert chat("s", "p", {}) == EMPTY  # the places are free again


def test_a_note_does_not_wait_for_ever():
    model = SlowModel()
    chat = ModelGate(running=1, waiting=1, wait_seconds=0.05).limited(model)
    first = threading.Thread(target=chat, args=("s", "p", {}))
    first.start()
    assert model.started.acquire(timeout=10)

    with pytest.raises(ModelBusy, match="waited too long"):
        chat("s", "p", {})

    model.finish.set()
    first.join(10)


def test_a_failed_call_frees_its_place():
    def broken(system, prompt, schema):
        raise ex.ModelUnavailable("down")

    gate = ModelGate(running=1, waiting=0, wait_seconds=1)
    for _ in range(3):
        with pytest.raises(ex.ModelUnavailable, match="down"):
            gate.limited(broken)("s", "p", {})
    assert gate.limited(lambda *_: EMPTY)("s", "p", {}) == EMPTY


# ----------------------------------------------------------------- through the API


@pytest.fixture
def visit_id(world):
    response = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        headers=world.headers("doctor_a"),
        json={"note": "Принимает ибупрофен."},
    )
    return response.json()["id"]


def use_model(world, chat):
    from app.api.extraction import get_chat

    world.client.app.dependency_overrides[get_chat] = lambda: chat


def test_the_database_connection_is_free_while_the_model_works(world, visit_id):
    from app.db import get_engine

    in_use = []

    def chat(system, prompt, schema):
        in_use.append(get_engine().pool.checkedout())
        return EMPTY

    use_model(world, chat)
    before = get_engine().pool.checkedout()
    response = world.client.post(f"/visits/{visit_id}/extract", headers=world.headers("doctor_a"))

    assert response.status_code == 200 and response.json()["available"]
    assert in_use == [before]


def test_a_busy_model_is_answered_like_a_missing_one(world, visit_id):
    def busy(system, prompt, schema):
        raise ModelBusy("The language model is busy, too many notes are waiting")

    use_model(world, busy)
    response = world.client.post(f"/visits/{visit_id}/extract", headers=world.headers("doctor_a"))

    assert response.status_code == 200
    body = response.json()
    assert body["available"] is False and body["suggestions"] == []
    assert "busy" in body["error"]


def test_the_api_calls_the_model_through_the_gate(world, visit_id, monkeypatch):
    from app import model_gate
    from app.api.extraction import get_chat

    gate = ModelGate(running=1, waiting=0, wait_seconds=1)
    monkeypatch.setattr("app.api.extraction.get_gate", lambda: gate)
    monkeypatch.setattr(ex, "ollama_chat", lambda *args: lambda *call: EMPTY)
    world.client.app.dependency_overrides.pop(get_chat)

    with gate.slot():
        response = world.client.post(
            f"/visits/{visit_id}/extract", headers=world.headers("doctor_a")
        )
    assert response.json()["available"] is False
    response = world.client.post(f"/visits/{visit_id}/extract", headers=world.headers("doctor_a"))
    assert response.json()["available"] is True
    assert isinstance(model_gate.get_gate(), ModelGate)

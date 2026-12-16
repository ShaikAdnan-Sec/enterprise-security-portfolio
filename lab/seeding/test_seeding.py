import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from botocore.exceptions import ClientError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import seed
import selection
import store as secret_store

REPORT = "programs/00-initial-assessment/reports/assessment.md"
RUN = ["--commit", "a" * 40, "--run-url", "https://example.com/run/1"]
KNOWN_SEED = "00" * 31 + "01"


class FakeStore:
    def __init__(self):
        self.seeds = {}

    def stored_draws(self):
        return sorted(self.seeds)

    def put(self, draw, value):
        self.seeds[draw] = value

    def get(self, draw):
        return self.seeds[draw]


@pytest.fixture
def lab(tmp_path):
    root = tmp_path / "repo"
    (root / "catalog").mkdir(parents=True)
    (root / "lab" / "seeding").mkdir(parents=True)
    shutil.copy(seed.ROOT / "catalog" / "scenarios.yaml", root / "catalog")
    shutil.copy(seed.HERE / "selection.py", root / "lab" / "seeding")
    report = root / REPORT
    report.parent.mkdir(parents=True)
    report.write_text("Final report\n", encoding="utf-8")
    return root, FakeStore()


def run(lab, *args):
    return seed.main(list(args), root=lab[0], store=lab[1])


def record_path(lab, draw=1):
    return lab[0] / "lab" / "seeding" / "records" / f"draw-{draw:03d}.json"


def edit_catalog(lab, change):
    path = lab[0] / "catalog" / "scenarios.yaml"
    scenarios = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(scenarios)
    path.write_text(yaml.safe_dump(scenarios, allow_unicode=True), encoding="utf-8")


def test_repository_records_are_consistent():
    seed.Seeding().check()


def test_selection_known_answer():
    ids = [f"SC-{n:02d}" for n in range(1, 21)]
    expected = []
    for condition_id in ids:
        key = bytes(31) + b"\x01"
        block = key + bytes(32)
        inner = hashlib.sha256(bytes(b ^ 0x36 for b in block) + f"orvessa-variant-selection-1:{condition_id}".encode())
        outer = hashlib.sha256(bytes(b ^ 0x5C for b in block) + inner.digest()).digest()
        if outer[0] < 128:
            expected.append(condition_id)
    assert selection.select(KNOWN_SEED, reversed(ids)) == expected


def test_each_variant_is_an_even_independent_chance():
    seeds = [hashlib.sha256(str(n).encode()).hexdigest() for n in range(4000)]
    first = [selection.is_selected(s, "SC-02") for s in seeds]
    second = [selection.is_selected(s, "SC-06") for s in seeds]
    assert 0.46 < sum(first) / len(seeds) < 0.54
    assert 0.46 < sum(second) / len(seeds) < 0.54
    assert 0.46 < sum(a == b for a, b in zip(first, second)) / len(seeds) < 0.54


@pytest.mark.parametrize("value", ["", "00", "AB" * 32, "zz" * 32, "00" * 32 + "\n", None])
def test_malformed_seed_is_refused(value):
    with pytest.raises(ValueError):
        selection.seed_hash(value)


def test_published_hash_can_be_checked_with_sha256sum(lab):
    assert run(lab, "draw", *RUN) == 0
    record = json.loads(record_path(lab).read_text(encoding="utf-8"))
    assert record["seed_sha256"] == hashlib.sha256(lab[1].seeds[1].encode()).hexdigest()


def test_draws_use_different_full_length_seeds(lab):
    assert run(lab, "draw", *RUN) == 0
    assert run(lab, "draw", *RUN) == 0
    assert lab[1].seeds[1] != lab[1].seeds[2]
    assert all(len(value) == 64 for value in lab[1].seeds.values())


def test_draw_reveals_neither_seed_nor_selection(lab, capfd):
    assert run(lab, "draw", *RUN) == 0
    captured = capfd.readouterr()
    published = captured.out + captured.err + record_path(lab).read_text(encoding="utf-8")
    assert lab[1].seeds[1] not in published
    assert "SC-" not in captured.out + captured.err
    record = json.loads(record_path(lab).read_text(encoding="utf-8"))
    variants = [c["id"] for c in seed.Seeding(lab[0]).pool()]
    assert record["pool"] == variants
    assert set(record) == seed.RECORD_FIELDS


def test_selection_reaches_the_build_but_not_the_log(lab, tmp_path, capfd):
    assert run(lab, "draw", *RUN) == 0
    enabled = []
    for zone in "ABCD":
        out = tmp_path / f"{zone}.json"
        assert run(lab, "select", "--zone", zone, "--out", str(out)) == 0
        value = json.loads(out.read_text(encoding="utf-8"))
        zones = {c["id"]: c["zones"].split() for c in seed.Seeding(lab[0]).pool()}
        assert all(zone in zones[condition_id] for condition_id in value["enabled"])
        enabled += value["enabled"]
    assert set(enabled) == set(selection.select(lab[1].seeds[1], zones))
    captured = capfd.readouterr()
    assert "SC-" not in captured.out + captured.err
    assert lab[1].seeds[1] not in captured.out + captured.err


def test_selection_is_never_written_into_the_repository(lab):
    assert run(lab, "draw", *RUN) == 0
    target = lab[0] / "lab" / "selection.json"
    assert run(lab, "select", "--zone", "A", "--out", str(target)) == 1
    assert not target.exists()


def test_replaced_stored_seed_is_refused(lab, tmp_path):
    assert run(lab, "draw", *RUN) == 0
    lab[1].seeds[1] = "11" * 32
    assert run(lab, "select", "--zone", "A", "--out", str(tmp_path / "a.json")) == 1
    assert run(lab, "reveal", "--draw", "1", "--report", REPORT) == 1


@pytest.mark.parametrize("change", [
    lambda s: next(c for c in s if c["mode"] == "variant").update(condition="Changed"),
    lambda s: next(c for c in s if c["mode"] == "variant").update(mode="core"),
    lambda s: next(c for c in s if c["mode"] == "core").update(mode="variant"),
])
def test_variant_pool_is_frozen_while_sealed(lab, change, capsys):
    assert run(lab, "draw", *RUN) == 0
    edit_catalog(lab, change)
    assert run(lab, "check") == 1
    assert "variant pool changed" in capsys.readouterr().err


def test_core_conditions_can_still_be_added_while_sealed(lab):
    assert run(lab, "draw", *RUN) == 0
    edit_catalog(lab, lambda s: s.append({**next(c for c in s if c["mode"] == "core"), "id": "SC-999"}))
    assert run(lab, "check") == 0


def test_selection_code_is_frozen_after_a_draw(lab, capsys):
    assert run(lab, "draw", *RUN) == 0
    path = lab[0] / "lab" / "seeding" / "selection.py"
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert run(lab, "check") == 0
    path.write_text(path.read_text(encoding="utf-8").replace("< 128", "< 200"), encoding="utf-8")
    assert run(lab, "check") == 1
    assert "selection.py changed" in capsys.readouterr().err


def test_unpublished_draw_is_declared_by_the_next_one(lab):
    assert run(lab, "draw", *RUN) == 0
    lab[1].put(2, "22" * 32)
    assert run(lab, "draw", *RUN) == 0
    assert json.loads(record_path(lab, 3).read_text(encoding="utf-8"))["abandoned_draws"] == [2]
    assert run(lab, "check") == 0


def test_removed_record_is_noticed(lab, capsys):
    assert run(lab, "draw", *RUN) == 0
    assert run(lab, "draw", *RUN) == 0
    record_path(lab, 1).unlink()
    assert run(lab, "check") == 1
    assert "gap" in capsys.readouterr().err


def test_record_without_a_stored_seed_blocks_the_next_draw(lab):
    assert run(lab, "draw", *RUN) == 0
    lab[1].seeds.clear()
    assert run(lab, "draw", *RUN) == 1


def test_reveal_needs_the_finished_report(lab):
    assert run(lab, "draw", *RUN) == 0
    assert run(lab, "reveal", "--draw", "1", "--report", "programs/00-initial-assessment/reports/missing.md") == 1
    assert run(lab, "reveal", "--draw", "1", "--report", "catalog/scenarios.yaml") == 1
    assert not (lab[0] / "lab" / "seeding" / "reveals").exists()


def test_reveal_can_be_verified_and_not_altered(lab, capsys):
    assert run(lab, "draw", *RUN) == 0
    assert run(lab, "reveal", "--draw", "1", "--report", REPORT) == 0
    path = lab[0] / "lab" / "seeding" / "reveals" / "draw-001.json"
    original = json.loads(path.read_text(encoding="utf-8"))
    assert original["seed"] == lab[1].seeds[1]
    assert original["report_sha256"] == hashlib.sha256(b"Final report\n").hexdigest()
    edit_catalog(lab, lambda s: next(c for c in s if c["mode"] == "variant").update(condition="Fixed"))
    assert run(lab, "check") == 0
    path.write_text(json.dumps({**original, "seed": "33" * 32}), encoding="utf-8")
    assert run(lab, "check") == 1
    assert "published hash" in capsys.readouterr().err
    path.write_text(json.dumps({**original, "selected": original["selected"] + ["SC-999"]}), encoding="utf-8")
    assert run(lab, "check") == 1
    assert "does not follow" in capsys.readouterr().err


def test_record_is_never_overwritten(lab):
    assert run(lab, "draw", *RUN) == 0
    with pytest.raises(FileExistsError):
        seed.write_json(record_path(lab), {})


class FakeSession:
    def __init__(self):
        self.calls = []

    def client(self, service, **_):
        return FakeClient(service, self.calls)


class FakeClient:
    def __init__(self, service, calls):
        self.service, self.calls = service, calls

    def __getattr__(self, name):
        def call(**kwargs):
            self.calls.append((self.service, name, kwargs))
            return {
                "describe_secret": {"VersionIdsToStages": {"a": ["AWSCURRENT", "draw-001"], "b": ["draw-012"]}},
                "get_caller_identity": {"Account": "111122223333"},
                "assume_role": {"Credentials": {"AccessKeyId": "a", "SecretAccessKey": "b", "SessionToken": "c"}},
                "get_secret_value": {"SecretString": KNOWN_SEED},
            }.get(name, {})
        return call


def test_store_labels_each_draw_and_reads_only_through_the_reader_role(monkeypatch):
    session = FakeSession()
    reader = FakeSession()
    monkeypatch.setattr(secret_store.boto3, "client", reader.client)
    vault = secret_store.SecretStore(session)
    assert vault.stored_draws() == [1, 12]
    vault.put(13, KNOWN_SEED)
    assert vault.get(13) == KNOWN_SEED
    names = [(service, name) for service, name, _ in session.calls]
    assert ("secretsmanager", "get_secret_value") not in names
    put = next(kwargs for _, name, kwargs in session.calls if name == "put_secret_value")
    assert put["VersionStages"] == ["draw-013"]
    assume = next(kwargs for _, name, kwargs in session.calls if name == "assume_role")
    assert assume["RoleArn"] == "arn:aws:iam::111122223333:role/lab-seed-reader"
    assert reader.calls[0][2]["VersionStage"] == "draw-013"


def denied(attempts):
    class Sts:
        calls = 0

        def get_caller_identity(self):
            return {"Account": "111122223333"}

        def assume_role(self, **_):
            self.calls += 1
            if self.calls <= attempts:
                raise ClientError({"Error": {"Code": "AccessDenied", "Message": "not yet"}}, "AssumeRole")
            return {"Credentials": "ready"}

    sts = Sts()
    return sts, secret_store.SecretStore(type("Session", (), {"client": lambda self, *_, **__: sts})())


def test_new_reader_role_is_given_time_to_become_usable(monkeypatch):
    monkeypatch.setattr(secret_store.time, "sleep", lambda seconds: None)
    sts, vault = denied(3)
    assert vault.reader_credentials(1) == "ready"
    assert sts.calls == 4
    sts, vault = denied(secret_store.ROLE_ATTEMPTS)
    with pytest.raises(ClientError):
        vault.reader_credentials(1)

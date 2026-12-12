"""Guards for mode k8s (ADR 1): the internal port's tokens. The input token fetches its build's input
once; the output token posts its build's result once; neither works for another build; tokens are
compared as bearer tokens and a wrong one is refused with 403. The output token travels only inside
the input, never in the pod spec or environment."""

from __future__ import annotations

import json
import threading

from k8s_fake_cluster import internal_call, k8s_service, limits, project
from sqa_compiler import broker, build_pod, transfer


def _start(box, work, results: dict, key: str) -> threading.Thread:
    thread = threading.Thread(target=lambda: results.update({key: box.run(work, ["true"], limits(), 100)}))
    thread.start()
    return thread


def _result_tar(text: str) -> bytes:
    meta = {"exit_code": 0, "duration_ms": 5, "output": text, "timed_out": False, "deleted": []}
    return transfer.pack(broker.OUTPUT_META, meta, [("work/sqa-out/output.log", text.encode())])


def _input(base: str, build_id: str, token: str) -> tuple[int, bytes]:
    return internal_call(f"{base}/internal/builds/{build_id}/input", token)


def _output(base: str, build_id: str, token: str, body: bytes) -> int:
    return internal_call(f"{base}/internal/builds/{build_id}/output", token, body)[0]


def test_tokens_work_once_and_only_for_their_own_build(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch, kubelet=False) as (cluster, box):
        results: dict = {}
        threads = [_start(box, project(tmp_path, pid, {"main.tex": pid.encode()}), results, pid)
                   for pid in ("pa", "pb")]
        names = cluster.wait_for(lambda: len(cluster.names("build")) == 2 and cluster.names("build"))
        base = cluster.env(names[0])[build_pod.ENV_URL]
        ids = [cluster.env(n)[build_pod.ENV_BUILD] for n in names]
        inputs = [cluster.env(n)[build_pod.ENV_TOKEN] for n in names]

        assert _input(base, ids[1], inputs[0])[0] == 403  # the other build's
        status, payload = _input(base, ids[0], inputs[0])
        assert status == 200
        assert _input(base, ids[0], inputs[0])[0] == 403  # used up
        meta, members = transfer.read(payload, broker.INPUT_META)
        output_token = meta["output_token"]
        first = next(m.data for m in members if m.name == "work/main.tex").decode()  # pa or pb
        assert meta["build"] == ids[0] and first in ("pa", "pb")
        assert output_token not in json.dumps(cluster.created)  # never in a pod spec or env

        assert _output(base, ids[0], inputs[0], _result_tar("x")) == 403
        assert _output(base, ids[1], output_token, _result_tar("x")) == 403
        assert _output(base, ids[0], output_token, _result_tar("ok")) == 200
        assert _output(base, ids[0], output_token, _result_tar("again")) == 403

        _, payload_b = _input(base, ids[1], inputs[1])
        token_b = transfer.read(payload_b, broker.INPUT_META)[0]["output_token"]
        assert token_b != output_token
        assert _output(base, ids[1], token_b, _result_tar("b")) == 200
        for thread in threads:
            thread.join(timeout=20)
    second = "pb" if first == "pa" else "pa"
    assert results[first].output == "ok" and results[second].output == "b"
    assert (tmp_path / "warm" / first / "work" / "sqa-out" / "output.log").read_text() == "ok"


def test_unknown_routes_and_missing_tokens_are_refused(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch, kubelet=False) as (_cluster, box):
        base = f"http://127.0.0.1:{box.server.server_address[1]}"
        assert internal_call(f"{base}/internal/builds/abc/input", "")[0] == 403
        assert internal_call(f"{base}/internal/pool/sqa-pool-x/claim", "guess")[0] == 403
        assert internal_call(f"{base}/projects/p/manifest", "")[0] == 404  # no public API on this port
        assert internal_call(f"{base}/internal/builds/abc/output", "t")[0] == 404  # GET on a POST route


def test_a_posted_result_with_unsafe_paths_is_an_error_not_a_write(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch, kubelet=False) as (cluster, box):
        results: dict = {}
        thread = _start(box, project(tmp_path, "pc", {"main.tex": b"x"}), results, "pc")
        [name] = cluster.wait_for(lambda: cluster.names("build"))
        env = cluster.env(name)
        base, build_id = env[build_pod.ENV_URL], env[build_pod.ENV_BUILD]
        _, payload = _input(base, build_id, env[build_pod.ENV_TOKEN])
        token = transfer.read(payload, broker.INPUT_META)[0]["output_token"]
        evil = transfer.pack(broker.OUTPUT_META, {"exit_code": 0, "deleted": []},
                             [("work/../../escaped.txt", b"x")])
        assert _output(base, build_id, token, evil) == 400
        thread.join(timeout=20)
    assert results["pc"].exit_code == -1 and "unusable" in results["pc"].output
    assert not (tmp_path / "warm" / "escaped.txt").exists() and not (tmp_path / "escaped.txt").exists()

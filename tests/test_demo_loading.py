"""Browser-demo loading contract.

The v3 worker names its persistent cache from the shipped model's identity and
loads the model through one stream on a cache miss. Those constants must track the release artifacts even
when the 30 MB weights are absent from a checkout (CI does not ship them), so this
is the cheap always-on guard; build_v3_space.py additionally checks the real file.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def test_worker_model_identity_matches_release_artifacts():
    worker = read("demo/v3_worker.js")
    sizes = json.load(open(os.path.join(ROOT, "release", "benchmarks", "sizes.json"),
                           encoding="utf-8"))["systems"]["v32_native"]
    card = read("release/README.md")
    m = re.search(r"SHA256=([0-9a-f]{64})", card)
    assert m, "release card is missing the v3.2.0 model SHA256"
    assert f"const MODEL_BYTES = {sizes['weights_bytes']};" in worker
    assert f"const MODEL_SHA256 = '{m.group(1)}';" in worker


def test_worker_cache_name_is_model_identity_scoped():
    worker = read("demo/v3_worker.js")
    assert "const MODEL_CACHE = MODEL_CACHE_PREFIX + MODEL_SHA256.slice(0, 16);" in worker
    assert "await cache.put(modelCacheKey(modelUrl), new Response(modelBytes" in worker
    assert "await caches.open(MODEL_CACHE)" in worker


def test_worker_defaults_to_single_stream_and_cache():
    worker = read("demo/v3_worker.js")
    assert "const cached = await readCachedModel(modelUrl);" in worker
    assert "modelBytes = await fetchWithProgress(modelUrl, reportModel);" in worker
    assert "RANGE_PARTS" not in worker
    assert "fetchRangeWithProgress" not in worker

import os
import subprocess

import pytest

from qvac_bench import smoke


@pytest.mark.parametrize("sidecar", [False, True], ids=["legacy-bare", "bare-sidecar"])
def test_install_selects_matching_worker_runtime(tmp_path, monkeypatch, sidecar):
    modules = tmp_path / "js" / "node_modules"
    worker = modules / "@qvac/sdk/dist/src/worker/index.js"
    bare = modules / "bare-runtime-darwin-arm64/bin/bare"

    def install(cmd, cwd):
        worker.parent.mkdir(parents=True)
        worker.touch()
        if sidecar:
            worker.with_name("unbundled-shim.js").touch()
        else:
            bare.parent.mkdir(parents=True)
            bare.touch(mode=0o644)
        return subprocess.CompletedProcess(cmd, 0), 0.1

    monkeypatch.setattr(smoke, "_run", install)
    result = smoke.install_js("0.24.0" if sidecar else "0.23.0", tmp_path)
    expected = {"QVAC_WORKER_PATH": str(worker.resolve())}
    if not sidecar:
        expected["QVAC_BARE_PATH"] = str(bare.resolve())
        assert os.access(bare, os.X_OK)
    assert result["worker_env"] == expected

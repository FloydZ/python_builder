""" fixtures shared by all tests """
import pytest


@pytest.fixture(autouse=True)
def bazel_output_root(tmp_path, monkeypatch):
    """ with TEST_TMPDIR set, bazel keeps its output root in there and the
    server exits after 15s idle, instead of running on for hours """
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "bazel-root"))

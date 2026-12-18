#!/usr/bin/env python3
""" tests for meson.py """
import shutil
from pathlib import Path

from build_system_parser import Meson, find_build_system

from .flags import SOURCE, check_flags
from .rebuild import check_rebuild

TEST_DIR = Path(__file__).parent.absolute()


def meson(tmp_path):
    shutil.copytree(TEST_DIR / "meson", tmp_path / "src")
    return Meson(tmp_path / "src", build_path=tmp_path / "build")


def test_meson_targets(tmp_path):
    m = meson(tmp_path)
    assert m.available()
    assert m.__version__()
    assert sorted(t.name() for t in m.targets()) == ["helper", "simple"]
    assert isinstance(find_build_system(tmp_path / "src"), Meson)


def test_meson_build_run(tmp_path):
    m = meson(tmp_path)
    t = m.target("simple")
    assert m.build(t)
    assert m.run(t) == ["simple 42\n"]
    assert m.build(m.target("helper"))  # in a subdir


def test_meson_rebuild(tmp_path):
    m = meson(tmp_path)
    t = m.target("simple")
    check_rebuild(m, t, t.build_path())


def test_meson_flags(tmp_path):
    """ meson's default warning_level=1 adds -Wall """
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.c").write_text(SOURCE)
    (tmp_path / "src" / "meson.build").write_text("project('p', 'c')\nexecutable('m', 'm.c')\n")
    m = Meson(tmp_path / "src", build_path=tmp_path / "build")
    check_flags(m, m.target("m"))

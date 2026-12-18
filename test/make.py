#!/usr/bin/env python3
""" test make.py """
import os

from build_system_parser.make import Make

TEST_PATH = "test/make/"

def test_make():
    """ if this fails something fishy is going on """
    m = Make(TEST_PATH + "Makefile")
    assert m.available()
    assert m.__version__()
    assert len(m.targets()) == 6  # incl. the .PHONY `all`


def test_make_path():
    """ tests if only a single Path is enough """
    m = Make(TEST_PATH)
    assert m.available()
    assert m.__version__()
    assert len(m.targets()) == 6  # incl. the .PHONY `all`


def test_make_build():
    """ tests the .build command """
    m = Make(TEST_PATH + "Makefile")
    assert m.available()
    assert m.__version__()
    assert len(m.targets()) == 6  # incl. the .PHONY `all`
    t = m.target("simple")
    assert t
    assert m.build(t, "")
    assert m.build(t, "-O3")


def test_make_target_build_run():
    """ tests the .build and .run command of the target """
    m = Make(TEST_PATH + "Makefile")
    assert m.available()
    assert m.__version__()
    assert len(m.targets()) == 6  # incl. the .PHONY `all`
    t = m.target("simple")
    assert t
    assert t.build()
    ret = t.run()
    if ret is False:
        assert ret

def test_all():
    """ parse all Makefile test files (their sources are not available) """
    dir_ = TEST_PATH + "files"
    for filename in os.listdir(dir_):
        c = Make(os.path.join(dir_, filename))
        assert c.available()
        assert c.__version__()
        assert c.targets(), filename


if __name__ == "__main__":
    test_make()
    test_make_path()
    test_make_build()
    test_make_target_build_run()
    test_all()

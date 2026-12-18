#!/usr/bin/env python3
""" contains all functions/classes which are needed by all builders """
import logging
import os.path
from collections.abc import Callable
from pathlib import Path
from subprocess import DEVNULL, PIPE, STDOUT, run


class Target:
    """
    :param name: is the actual name of the build target
    :param build_path: full path (including file name) to the build result
            this is used to run/execute the final binary
    :param build_commands: list of commands to build the target
    """
    def __init__(self, name: str,
                 build_path: str | Path,
                 build_commands: list[str],
                 build_function: Callable | None = None,
                 run_function: Callable | None = None,
                 **kwargs):
        """
        :param name: TODO
        :param build_path:
        :param build_commands:
        :param build_function:
        :param run_function:
        """
        self.__name = name
        self.__build_path = build_path
        self.__build_commands = build_commands

        # if set to true: the target was build and the binary is
        # under `self.__build_path`
        self.__build = False

        self.__build_function = build_function
        self.__run_function = run_function

        for k, v in kwargs.items():
            self.__dict__[k] = v

    def build_commands(self) -> list[str]:
        """
        :return: a list of str commands which can be executed
                via cli to build the target
        """
        return self.__build_commands

    def build_path(self):
        """
        :return: the final output path of the binary
        """
        return self.__build_path

    def name(self) -> str:
        """
        :return: the name of the output binary/target
        """
        return self.__name

    def is_build(self):
        """ flags the Target, that it was build and ready to run """
        self.__build = True

    def __str__(self):
        return str(self.__dict__)

    def __repr__(self) -> str:
        return str(self.__dict__)

    def build(self, rebuild: bool = True) -> bool:
        """
        NOTE: no additional flags are passed
        :param rebuild: rebuild the target even if it is up to date
        """
        if not self.__build_function:
            logging.error("no build function")
            return False
        return self.__build_function(self, rebuild=rebuild)

    def run(self) -> bool | str:
        """
        execute the build executable.
        :return: STDOUT of the binary
        """
        assert self.__build
        if not self.__run_function:
            logging.error("no run function")
            return False
        return self.__run_function(self)

    def kind(self) -> str:
        """
        :return either ["binary", "library", "test"]
        """
        return "TODO"


class Builder:
    """
    wrapper class of all the different project builders
    """
    def __init__(self):
        self._error = False
        self._targets = []

        # how many threads are used to build a target
        self._threads = 1

    def threads(self, t: int):
        """ set the number of threads to build a target, 0 = all available """
        if t < 0:
            logging.error("wrong thread number")
            return self

        self._threads = t
        return self

    def _jobs(self) -> str:
        """ the number of parallel jobs as a cli argument """
        return str(self._threads or os.cpu_count() or 1)

    def run(self, target: Target) -> list[str]:
        """
        runs the target
        :param target:
        :return the output of the shell
        """
        _, out = run_file(target.build_path())
        return out

    def targets(self) -> list[Target]:
        """
        returns a list of possible targets that are defined in the given
        CMake file.
        """
        if self._error:
            logging.error("error is present, cannot return anything")
            return []
        return self._targets

    def target(self, name: str) -> Target | list[Target]:
        """
        NOTE: this function fallbacks to the `in` operator if no exact match
            is found.
        :param name: name of the executable/binary/library
        :return: all targets named `name`, e.g. the library and the binary
            of a cargo package. A single match is returned as the `Target`
            itself, no match as an empty list.
        """
        found = [t for t in self.targets() if name == t.name()]
        if not found:
            # fallback
            found = [t for t in self.targets() if name in t.name()]
        return found[0] if len(found) == 1 else found

    def is_valid_target(self, target: str | Target) -> bool:
        """
        :param target: the string or `Target` to check if its exists
        :return true/false: if the target name is valid or not
        """
        name = target if isinstance(target, str) else target.name()
        for t in self.targets():
            if name == t.name():
                return True

        return False


def clean_lines(lines: list[str] | list[bytes]) -> list[str]:
    """
    :param lines: output of p.stdout.readlines()
    :return the cleaned lines
    """
    if len(lines) == 0:
        return []

    if isinstance(lines[0], bytes):
        lines = [line.decode("utf-8") for line in lines]

    lines = [a.replace("b'", "")
              .replace("\\n'", "")
              .lstrip() for a in lines]
    return lines


def check_if_file_or_path_containing(n: str | Path,
                                     b: str = "") -> Path | None:
    """
    checks whether `n` is a file and if not it checks if `n`
    is a directory containing a file name `b`.
    :returns if one of the properties is fullfiled it returns the `Path`
        the file (either n or n+b)
        else None
    """
    # first translate a str to a `Path`
    if isinstance(n, str):
        n = os.path.abspath(n)
        if not os.path.exists(n):
            return None

        n = Path(n)

    assert isinstance(n, Path)

    if not n.exists():
        return None
    if n.is_file():
        return n

    # ok if we are here, we know that `n` is not a file
    assert n.is_dir()
    t = [x for x in n.iterdir() if x.name == b]
    if len(t) == 0:
        return None

    assert len(t) == 1
    return t[0]


def run_file(file: Path | str,
             cwd: str | Path = "") -> tuple[int, list[str]]:
    """
    NOTE: this function does non perform any sanity checks
        like checking the return value
    :param file: runs it
    :param cwd: working directory
    :return list of str of the output
    """
    if isinstance(file, Path):
        file = str(file)
    file = os.path.abspath(file)
    assert os.path.isfile(file)
    cmd = [file]
    return run_cmd(cmd, cwd=cwd)


def run_cmd(cmd: list[str],
            cwd: str | Path = "",
            env: dict | None = None) -> tuple[int, list[str]]:
    """
    NOTE: this function does non perform any sanity checks
        like checking the return value
    :param cmd: runs it
    :param cwd: working directory
    :param env: environment of the process, defaults to the current one
    :return returncode and list of str of the output
    """
    # `run` drains the pipe while waiting; `Popen.wait()` followed by
    # `readlines()` deadlocks once the output exceeds the pipe buffer.
    p = run([str(c) for c in cmd], stdin=DEVNULL, stdout=PIPE, stderr=STDOUT,
            cwd=cwd or None, env=env, check=False)
    return p.returncode, clean_lines(p.stdout.splitlines(keepends=True))


def inject_env(env: dict, var: str, add_flags: str = "", flags: str = ""):
    """ simple helper function: if `flags` is set
        env[var] = flags
    if `add_flags` set
        env[var] += flags
    """
    if add_flags == "" and flags == "":
        return

    if flags != "":
        env[var] = flags
    else:
        # append flags
        if add_flags != "":
            if var not in env.keys():
                env[var] = add_flags
            else:
                env[var] += " " + add_flags

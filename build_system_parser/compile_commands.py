#!/usr/bin/env python3
"""
wrapper around compile_commands.json
"""
import json
import logging
import os
import shlex
import tempfile
from pathlib import Path

from .common import Builder, Target

# options which take a separate value argument, e.g. `-o out.o`
_WITH_VALUE = {"-o", "-I", "-D", "-U", "-isystem", "-iquote", "-idirafter", "-include",
               "-imacros", "-x", "-MF", "-MT", "-MQ", "-isysroot", "--sysroot", "-target",
               "-arch", "-Xclang", "-Xpreprocessor", "-Xassembler", "-Xlinker"}
# options kept when the compiler flags are replaced: they select the inputs,
# outputs, includes, defines and the target, they are not compiler flags
_KEEP = {"-c", "-o", "-I", "-D", "-U", "-isystem", "-iquote", "-idirafter", "-include",
         "-imacros", "-x", "-isysroot", "--sysroot", "-target", "--target"}
_KEEP_ATTACHED = ("-o", "-I", "-D", "-U", "-x", "-isystem", "-iquote", "--sysroot=",
                  "--target=")


def _without_flags(args: list[str]) -> list[str]:
    """ removes the compiler flags from a compile command """
    ret = args[:1]
    it = iter(args[1:])
    for arg in it:
        value = [next(it, "")] if arg in _WITH_VALUE else []
        if not arg.startswith("-") or arg in _KEEP or arg.startswith(_KEEP_ATTACHED):
            ret += [arg] + value
    return ret


class CompileCommands(Builder):
    """
    wrapper for the compile_commands.json file
    """

    def __init__(self, file: str | Path,
                 build_path: str | Path = "",
                 nr_threads : int = 1):
        """
        :param file: can be one of the following:
            - relative or absolute path to a `compile_commands.json`
            - relative of absolute path to a directory containing a
                `compile_commands.json`
            the `path` can be a `str` or `Path`
        :param build_path:
            path where the binary should be generated. If not passed
            as an argument a random temp path will be chosen
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self._error = False

        assert(nr_threads >= 0)
        self.threads(nr_threads)

        # build path
        if build_path:
            self.__build_path = build_path if isinstance(build_path, Path) else Path(build_path)
        else:
            t = tempfile.gettempdir()
            self.__build_path = Path(t)

        data = {}
        try:
            with open(file) as f:
                data = json.load(f)
        except Exception as e:
            logging.error(e)
            self._error = True
            return

        for t in data:
            # per spec `output` is optional and either `arguments` or
            # `command` is given; CMake for example only emits `command`
            name = Path(t.get("output") or t["file"]).name
            source_path = Path(os.path.abspath(t["directory"]))
            args = t["arguments"] if "arguments" in t else shlex.split(t["command"])
            tmp = Target(name, os.path.join(self.__build_path, name), args,
                         self.build, self.run,
                         source_path=source_path, kind="object")
            self._targets.append(tmp)

    def available(self):
        """
        useless, because 'compile commands' is not a program
        """
        return True

    def build(self, target: Target,
              add_flags: str = "",
              flags: str = "",
              rebuild: bool = True) -> bool:
        """
        :param target:
        :param add_flags: appended to the compile command
        :param flags: replace the compiler flags of the compile command,
            inputs, outputs, includes and defines are kept
        :param rebuild: ignored, the compile command always runs
        return  True on success,
                False on error
        """
        assert isinstance(target, Target)
        if self._error:
            return False

        tmp_build_path = target.source_path
        cmd = target.build_commands()
        if flags:
            cmd = _without_flags(cmd) + shlex.split(flags)
        elif add_flags:
            cmd = cmd + shlex.split(add_flags)

        logging.debug(cmd)
        rc, data = self._run(cmd, cwd=tmp_build_path)
        if rc != 0:
            logging.error("could not build %s %s", cmd, data)
            return False
        target.is_build()
        return True

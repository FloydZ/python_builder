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

from .common import Target, Builder, run_cmd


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
        self.__error = False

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
            self.__error = True
            return

        for t in data:
            # per spec `output` is optional and either `arguments` or
            # `command` is given; CMake for example only emits `command`
            name = Path(t.get("output") or t["file"]).name
            source_path = Path(os.path.abspath(t["directory"]))
            args = t["arguments"] if "arguments" in t else shlex.split(t["command"])
            tmp = Target(name, os.path.join(self.__build_path, name), args,
                         self.build, self.run,
                         source_path=source_path)
            self._targets.append(tmp)

    def available(self):
        """
        useless, because 'compile commands' is not a program
        """
        return True

    def build(self, target: Target,
              add_flags: str = "",
              flags: str = "") -> bool:
        """
        :param target:
        :param add_flags:
        :param flags:
        return  True on success,
                False on error
        """
        _ = add_flags
        _ = flags
        assert isinstance(target, Target)
        if self.__error:
            return False

        tmp_build_path = target.source_path
        cmd = target.build_commands()

        logging.debug(cmd)
        rc, data = run_cmd(cmd, cwd=tmp_build_path)
        if rc != 0:
            logging.error("could not build %s %s", cmd, data)
            return False
        target.is_build()
        return True

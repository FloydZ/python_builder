#!/usr/bin/env python3
""" wrapper around `bazel`"""
import itertools
import logging
import os
import re
import shlex
import tempfile
from pathlib import Path

from .common import Builder, Target


class Bazel(Builder):
    """
    This class wraps the functionality of `Bazel`.
    """
    CMD = "bazel"


    def __init__(self, bazel_path: str | Path,
                 build_path: str | Path = "",
                 bazel_binary: str = "",
                 nr_threads: int = 1):
        """
        :param bazel_path: can be one of the following:
            - relative or absolute path to a `Makefile`
            - relative of absolute path to a directory containing a `Makefile`
            the `path` can be a `str` or `Path`
        :param build_path:
            path where the binary should be generated. If not passed
            as an argument a random temp path will be chosen
        :param cmake_bin: path to the `cmake` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self.bazel = bazel_binary or Bazel.CMD

        assert(nr_threads >= 0)
        self.threads(nr_threads)

        self.target_choices = ['cc', 'py']
        self.rule_choices = ['binary', 'library', 'test']
        self.__bazel_path = os.path.abspath(bazel_path)

        # TODO allow custom rules
        target = ""
        rule = ""
        self.__all_choices = Bazel.filter_choices(self.target_choices,
                                                  self.rule_choices,
                                                  target, rule)

        # build path
        if build_path:
            self.__build_path: Path = build_path if isinstance(build_path, Path) \
                else Path(build_path)
        else:
            t = tempfile.gettempdir()
            self.__build_path = Path(t)

        # let bazel evaluate the BUILD/BUILD.bazel files (macros, globs, ...)
        # and return labels like `//main:hello-world`, `//:root-target`
        kinds = "|".join(self.__all_choices)
        cmd = [self.bazel, "query", "--noshow_progress", "--keep_going",
               f'kind("^({kinds}) rule$", //...)', "--output=label_kind"]
        rc, data = self._run(cmd, cwd=self.__bazel_path, merge_stderr=False)
        # 3: partial result, some packages could not be loaded. E.g. stale
        # `bazel-*` symlinks (from another output root or bazel version) are
        # not recognized as such, so `//...` descends into them.
        if rc not in (0, 3):
            self._error = True
            logging.error("bazel query failed: %s", data)
            return
        if rc == 3:
            logging.warning("bazel query: some packages failed to load: %s", data)
        # lines like `cc_binary rule //main:hello-world`, without the targets
        # below the top-level symlinks, which are bazel's output directories
        found = [line.split() for line in data if " rule //" in line]
        found = [(kind, r, label) for kind, r, label in found
                 if not (Path(self.__bazel_path) / re.split("[/:]", label[2:])[0]).is_symlink()]
        self._targets = [Target(label.split(":")[-1], self.__build_path,
                                [label], self.build, self.run, kind=kind)
                         for kind, _, label in found]

    def build(self, target: Target,
              add_flags: str | list[str] = "",
              flags: str = "",
              rebuild: bool = True) -> bool:
        """
        :param target: target to build
        :param add_flags: if passed will be appended to the original flags
        :param flags: if this flag is set, all compiler flags (even the original)
            ones will be overwritten: the toolchain's default compile flags
            (-Wall, -fstack-protector, ...) are disabled
        :param rebuild: rebuild even if up to date. NOTE: bazel has no
            per-target clean, this runs `bazel clean` for the whole workspace
        :return true or false
        """
        if rebuild:
            self._run([self.bazel, "clean"], cwd=self.__bazel_path)

        # next construct the build command
        cmd = [self.bazel, 'build', "--jobs", self._jobs(),
               target.build_commands()[0]]

        if flags:
            cmd.append("--features=-default_compile_flags")
            add_flags = flags
        if isinstance(add_flags, str):
            # same format as for the other builders, e.g. "-O3 -march=native"
            add_flags = shlex.split(add_flags)

        for f in add_flags:
            cmd += [f"--copt={f}"]

        logging.debug(cmd)
        rc, data = self._run(cmd, cwd=self.__bazel_path)
        if rc != 0:
            logging.error("couldnt build project: %s", data)
            return False

        target.is_build()
        return True

    def run(self, target: Target) -> list[str]:
        """
        runs the target
        """
        cmd = [self.bazel, 'run', target.build_commands()[0]]
        _, ret = self._run(cmd, self.__bazel_path)
        return ret

    def available(self) -> bool:
        """
        return a boolean value depending on cmake is available on the machine or not.
        NOTE: this function will check whether the given command in the constructor
        is available or not.
        """
        cmd = [self.bazel, '--version']
        logging.debug(cmd)
        b, _ = self._run(cmd)
        return b == 0

    def __version__(self):
        """ returns the version of the installed/given `bazel` """
        cmd = [self.bazel, "--version"]
        # stdout only: bazel may print notices on stderr (e.g. with TEST_TMPDIR)
        b, data = self._run(cmd, merge_stderr=False)
        if b != 0:
            return None
        ver = re.findall(r"\d+\.\d+\.\d+", "".join(data))
        return ver[0] if ver else None

    def __str__(self):
        """ print only the name """
        return "bazel runner"

    @staticmethod
    def find_build_files(path: str):
        """
        :param path: path to the bazel build directory
        """
        #t = list(glob.iglob(path + '/**/BUILD', recursive=True,
        #                    follow_symlinks=False))
        #return t
        ret = []
        target_filename = "BUILD"
        for root, _, files in os.walk(path, topdown=True, followlinks=False):
            if target_filename in files:
                ret.append(os.path.join(root, target_filename))
        return ret

    @staticmethod
    def filter_choices(target_choices: list[str],
                       type_choices: list[str],
                       user_target: str,
                       user_type: str):
        """
        :param target_choices:
        :param type_choices:
        :param user_target:
        :param user_type:
        """
        all_choices_tuple = itertools.product(target_choices, type_choices)
        all_choices = ['_'.join(list(x)) for x in all_choices_tuple]

        for choice in [user_target, user_type]:
            if choice:
                all_choices = filter(lambda x: choice in x, all_choices)
        all_choices = list(all_choices)
        return all_choices

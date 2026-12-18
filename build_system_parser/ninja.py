#!/usr/bin/env python3
""" wrapper around ninja """
import logging
import os.path
import re
import tempfile
from pathlib import Path
from subprocess import PIPE, STDOUT, Popen

from .common import Builder, Target, check_if_file_or_path_containing, run_file

# `$FLAGS` (CMake), `$cflags`, `${cxxflags}`, ... in a rule's command
_RE_FLAGS_VAR = re.compile(r"\$\{?\w*flags\}?", re.IGNORECASE)
_RE_INCLUDE = re.compile(r"^(include|subninja)\s+(\S+)\s*$")
# a compile rule: `command = gcc ... -c $in ...`
_RE_COMPILE = re.compile(r"^\s+command\s*=.*\s-c\s.*\$in")


class Ninja(Builder):
    """
    Abstraction of a Makefile
    """
    CMD = "ninja"

    def __init__(self, ninjafile: str | Path,
                 build_path: str | Path = "",
                 ninja_cmd: str = "",
                 nr_threads: int = 1):
        """
        :param ninjafile: MUST be the absolute path to the ninjafile
        :param build_path:
        :param ninja_cmd: path to the ninja binary. If nothing set the default:
            `ninja` will be used.
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()

        self._error = False

        assert(nr_threads >= 0)
        self.threads(nr_threads)

        self.ninja = Ninja.CMD
        if ninja_cmd:
            self.ninja = ninja_cmd

        assert ninjafile
        ninjafile_ = check_if_file_or_path_containing(ninjafile, "build.ninja")
        if not ninjafile_:
            self._error = True
            logging.error("build.ninja not available")
            return

        ninjafile = ninjafile_
        # that's the full path to the ninja file (including the name of the ninja file)
        self.ninjafile = ninjafile

        # that's only the name of the ninja file
        self.ninjafile_name = Path(ninjafile).name

        # only the path of the ninja file
        self.path = Path(ninjafile).parent

        # build path
        if build_path:
            self.__build_path = build_path if isinstance(build_path, Path) else Path(build_path)
        else:
            t = tempfile.gettempdir()
            self.__build_path = Path(t)

        command1 = [self.ninja, "-f", self.ninjafile_name, "-t", "targets", "all"]
        b, data = self._run(command1, cwd=self.path, merge_stderr=False)
        assert b == 0

        for line in data:
            # Skip malformed lines
            if ':' not in line:
                continue

            name, type_ = line.split(':', 1)
            name = name.strip()
            type_ = type_.strip()
            # rule names are arbitrary: `link` (handwritten),
            # `C_EXECUTABLE_LINKER__foo_` (CMake), `c_LINKER` (Meson), ...
            if "link" in type_.lower().replace("symlink", ""):
                tmp = Target(name, os.path.join(self.__build_path, name), [],
                         build_function=self.build, run_function=self.run)
                self._targets.append(tmp)

    def available(self):
        """
        return a boolean value depending on `ninja` is available on the machine or not.

        NOTE: this function will check weather the given command in the constructor
        is available.
        """
        cmd = [self.ninja, '--version']
        logging.debug(cmd)
        with Popen(cmd, stdout=PIPE, stderr=STDOUT,
                   universal_newlines=True) as p:
            p.wait()
            if p.returncode != 0:
                return False
            return True

    def build(self, target: Target, add_flags: str = "", flags: str = "",
              rebuild: bool = True):
        """
        NOTE: ninja has no way to inject flags, the build runs on temporary
            copies of the ninja files in which every compile rule is changed.
        :param target: The target to build
        :param add_flags: appended to every compile command
        :param flags: replace the flag variables (`$FLAGS`, `$cflags`, ...) of
            every compile command, they are appended if a rule has none
        :param rebuild: rebuild even if up to date (cleans the target first)
        """
        if self._error:
            return False

        manifest, copies = self.ninjafile_name, []
        try:
            if add_flags or flags:
                manifest = self.__with_flags(self.ninjafile_name, add_flags, flags, copies)
            if rebuild:
                # removes the target and everything built for it
                clean = [self.ninja, "-f", manifest, "-t", "clean", target.name()]
                self._run(clean, cwd=self.path)
            cmd = [self.ninja, "-f", manifest, "-j", self._jobs(), target.name()]
            b, data = self._run(cmd, cwd=self.path)
        finally:
            for copy in copies:
                copy.unlink(missing_ok=True)
        if b != 0:
            logging.error("ninja build failed %d: %s", b, data)
            return False

        target.is_build()
        return True

    def __with_flags(self, name: str, add_flags: str, flags: str,
                     copies: list[Path]) -> str:
        """
        writes a copy of the ninja file `name` (and of the files it includes)
        with the flags applied to all compile rules.
        :return the name of the copy, relative to the ninja working dir
        """
        new_flags = (flags or add_flags).replace("$", "$$")
        lines = []
        for line in (self.path / name).read_text(encoding="utf-8").splitlines():
            include = _RE_INCLUDE.match(line)
            if include and "$" not in include.group(2):
                line = f"{include.group(1)} " + self.__with_flags(
                    include.group(2), add_flags, flags, copies)
            elif _RE_COMPILE.match(line):
                if flags and _RE_FLAGS_VAR.search(line):
                    line = _RE_FLAGS_VAR.sub(lambda _: new_flags, line)
                else:
                    line += " " + new_flags
            lines.append(line)
        copy = self.path / f".bsp-{os.getpid()}-{len(copies)}.ninja"
        copy.write_text("\n".join(lines) + "\n", encoding="utf-8")
        copies.append(copy)
        return copy.name

    def run(self, target: Target) -> list[str]:
        """ runs the target """
        # TODO the build path seems to be arbitrary
        _, r = run_file(self.path / target.name(), cwd=self.path, timeout=self._timeout)
        return r

    def __version__(self):
        """
            returns the version of the installed/given `cmake`
        """
        cmd = [self.ninja, "--version"]
        b, data = self._run(cmd)
        if b != 0:
            return None

        assert len(data) == 1
        data = data[0]
        ver = re.findall(r'\d.\d+.\d+', data)
        assert len(ver) == 1
        return ver[0]

    def __str__(self):
        return "ninja runner"

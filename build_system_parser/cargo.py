#!/usr/bin/env python3
"""wrapper around `cargo`"""

import logging
import re
import json
import os.path
from subprocess import Popen, PIPE, STDOUT
from os.path import join
from pathlib import Path

from .common import Target, Builder, check_if_file_or_path_containing, inject_env, run_cmd


# cargo cli flag selecting a target of the given kind, the remaining
# library kinds (lib, rlib, dylib, cdylib, staticlib, proc-macro) map to --lib
_KIND_FLAGS = {"bin": "--bin", "example": "--example", "test": "--test", "bench": "--bench"}


class Cargo(Builder):
    """
    Abstraction of a Makefile
    """

    CMD = "cargo"

    def __init__(
        self,
        file: str | Path,
        build_path: str | Path = "",
        cargo_cmd: str = "cargo",
        nr_threads: int = 1
    ):
        """
        :param file: can be one of the following:
            - relative or absolute path to a `Cargo.toml`
            - relative of absolute path to a directory containing a `Cargo.toml`
            the `path` can be a `str` or `Path`
        :param build_path:
            path where the binary should be generated. If not passed
            as an argument a random temp path will be chosen
        :param cargo_cmd: path to the `cargo` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self.cargo = cargo_cmd or Cargo.CMD

        assert(nr_threads >= 0)
        self.threads(nr_threads)

        file_ = check_if_file_or_path_containing(file, "Cargo.toml")
        if not file_:
            self._error = True
            logging.error("Cargo.toml not available")
            return

        file = file_

        # that's the full path to the cargo.toml (including the name of the cargo.toml)
        self.__file = Path(os.path.abspath(file))

        # only the path of the cargo.toml
        self.__path = self.__file.parent

        # first parse all metadata about the project
        self.__metadata = self.__get_metadata()
        if self.__metadata is None:
            self._error = True
            return
        # next get the build path
        self.__build_path = self.__metadata["target_directory"]
        for package in self.__metadata["packages"]:
            targets = package["targets"]
            for t in targets:
                if t["kind"][0] == "custom-build":
                    continue  # build.rs, not buildable on its own
                # TODO build path not available?
                target = Target(
                    t["name"],
                    # NOTE: build() uses the default `debug` profile
                    join(self.__build_path, "debug",
                         "examples" if t["kind"][0] == "example" else "", t["name"]),
                    [],
                    build_function=self.build,
                    run_function=self.run,
                    kind=t["kind"][0],
                    package=package["name"],
                    # unambiguous, unlike the name: a crate can depend on
                    # a registry version of itself (e.g. serde_json)
                    package_id=package["id"],
                )
                self._targets.append(target)

    def build(self,
              target: Target,
              add_flags: str = "",
              flags: str = "",
              rebuild: bool = True):
        """
        these flags are injected into `RUSTFLAGS`
        :param target: to build
        :param add_flags: TODO
        :param flags: TODO
        :param rebuild: rebuild even if up to date (cleans the package first)
        """
        assert isinstance(target, Target)
        if self._error:
            return False

        env = os.environ.copy()
        if add_flags or flags:
            inject_env(env, "RUSTFLAGS", add_flags, flags)

        kind = target.kind
        assert isinstance(kind, str)
        if rebuild:
            # only the package itself, its dependencies stay built
            run_cmd([self.cargo, "clean", "-p", target.package_id], cwd=self.__path)
        cmd = [self.cargo, "build", "--jobs", self._jobs()] + self.__select(target)
        logging.debug(cmd)
        rc, data = run_cmd(cmd, cwd=self.__path, env=env)
        if rc != 0:
            logging.error("ERROR Build %d: %s", rc, data)
            return False

        # TODO copy back
        target.is_build()
        return True

    def run(self, target: Target) -> list[str]:
        """
        runs the target
        """
        subcommand = {"bench": "bench", "test": "test"}.get(target.kind, "run")
        if target.kind not in _KIND_FLAGS:
            logging.error("cannot run the library target %s", target.name())
            return []
        cmd = [self.cargo, subcommand] + self.__select(target)
        _, r = run_cmd(cmd, cwd=self.__path)
        return r

    @staticmethod
    def __select(target: Target) -> list[str]:
        """ cargo cli arguments selecting exactly `target` """
        if target.kind in _KIND_FLAGS:
            return ["-p", target.package_id, _KIND_FLAGS[target.kind], target.name()]
        # `--lib` takes no name: there is at most one library per package
        return ["-p", target.package_id, "--lib"]

    def available(self) -> bool:
        """
        return a boolean value depending on `make` is available on the machine or not.
        NOTE: this function will check whether the given command in the constructor
        is available.
        """
        cmd = [self.cargo, "--version"]
        logging.debug(cmd)
        with Popen(cmd, stdout=PIPE, stderr=STDOUT, universal_newlines=True) as p:
            p.wait()
            if p.returncode != 0:
                self._error = True
                return False
        return True

    def __version__(self) -> str | None:
        """returns the version of the installed/given `cargo`"""
        cmd = [self.cargo, "--version"]
        b, data = run_cmd(cmd)
        if b != 0:
            return None

        assert len(data) == 1
        data = data[0]
        ver = re.findall(r"\d.\d+.\d?", data)
        assert len(ver) >= 1
        return ver[0]
    def __get_metadata(self) -> dict | None:
        """
        runs:
            cargo metadata --format-version=1 --no-deps
        :return 
        {
            "packages": [
                {
                "name": "cargo_test",
                "version": "0.1.0",
                "id": "path+file:///path/python_builder/test/cargo#cargo_test@0.1.0",
                "license": null,
                "license_file": null,
                "description": null,
                "source": null,
                "dependencies": [
                    {
                        "name": "criterion",
                        "source": "registry+https://github.com/rust-lang/crates.io-index",
                        "req": "^0.4",
                        "kind": null,
                        "rename": null,
                        "optional": false,
                        "uses_default_features": true,
                        "features": [
                            "html_reports"
                        ],
                        "target": null,
                        "registry": null
                    }
                ],
                "targets": [
                    {
                        "kind": [
                            "bench"
                        ],
                        "crate_types": [
                            "bin"
                        ],
                        "name": "my_benchmark",
                        "src_path": "/path/test/cargo/benches/my_benchmark.rs",
                        "edition": "2021",
                        "doc": false,
                        "doctest": false,
                        "test": false
                    }
                ],
                "features": {},
                "manifest_path": "/path/python_builder/test/cargo/Cargo.toml",
                "metadata": null,
                "publish": null,
                "authors": [],
                "categories": [],
                "keywords": [],
                "readme": null,
                "repository": null,
                "homepage": null,
                "documentation": null,
                "edition": "2021",
                "links": null,
                "default_run": null,
                "rust_version": null
              }
            ],
            "workspace_members": [
              "path+file:///path/python_builder/test/cargo#cargo_test@0.1.0"
            ],
            "workspace_default_members": [
              "path+file:///path/python_builder/test/cargo#cargo_test@0.1.0"
            ],
            "resolve": null,
            "target_directory": "/path/.cache/cargo",
            "version": 1,
            "workspace_root": "/path/python_builder/test/cargo",
            "metadata": null
        }
        """
        cmd = [self.cargo, "metadata", "--format-version=1", "--no-deps"]
        b, data = run_cmd(cmd, cwd=self.__path)
        # stderr is merged into the output: skip warnings printed by cargo
        lines = [line for line in data if line.startswith("{")]
        if b != 0 or len(lines) != 1:
            logging.error("cargo metadata failed %d: %s", b, data)
            return None
        return json.loads(lines[0])

    def __str__(self):
        return "cargo runner"

Build System Parser:
==============

This library wraps common build systems and let you control
them via python. Supported build systems are
- `bazel`
- `make`
- `CMake`
- `ninja`
- `cargo`
- `compile_commands.json`
- `meson`
- `autotools` (any project with `configure` or `configure.ac`)

Runs on Linux and macOS. Windows is not supported: timeouts kill whole
process groups and the builders rely on POSIX tools.

Installation:
===========

```shell
pip install build_system_parser
```

A `shell.nix` is provided for local development.

Usage:
======

You can either use the function `find_build_system(path)` to detect
the build system automatically like:
```python
# import this package
from build_system_parser import find_build_system

# parse the build system
B = find_build_system("path/to/Makefile")
# a directory works too; with max_depth > 0 subdirectories are searched if
# the directory itself has no build file (find_build_files lists them all)
B = find_build_system("path/to/project", max_depth=2)

# afterward the following functions are available
# get all available targets
all_targets = B.targets()
# a single `Target`, or a list if several targets match (e.g. a cargo lib
# and bin with the same name), or [] if none does
target = B.target("simple")

# build the target via
target.build()
# or
B.build(target)

# now you can run the target
target.run()
B.run(target)
```

Alternatively you can use a specific build system wrapper directly:
```python
# available builders: Ninja, Make, CMake, CompileCommands, Cargo, Bazel, Meson, Autotools
from build_system_parser import Ninja
B = Ninja("path/to/build.ninja")
B.targets()
B.build(B.target("simple"))
```

Additionally, you can pass specific compiler flags to the builder:
```python
from build_system_parser import Make
B = Make("path/to/Makefile")
t = B.target("name_of_target")
B.build(t, "-O3 -march=native -fno-inline")
B.run(t)
```

The same from the command line (values starting with `-` need the `=` form):
```shell
build_system_parser -b make -p path/to/Makefile -t name_of_target \
    --add-flags="-O3 -march=native" --jobs 0 --timeout 600
```

Limitations:
============

- `make`:
  - `flags`/`add_flags` are exported as `CFLAGS`/`CXXFLAGS`, so they only
    have an effect if the Makefile uses these variables.
  - `rebuild=True` (the default) passes `-B`, which recursive makes inherit;
    this breaks some projects (e.g. redis, fd). Use `rebuild=False` for them.
  - The target list includes object files and internal targets, and the
    output of a target is assumed to be `<makefile dir>/<target name>`.
  - Listing the targets (`make -p`) still evaluates `$(shell ...)` calls.
- `CMake`:
  - Needs CMake >= 3.14 (File API).
  - Header-only projects (`INTERFACE` libraries) have no targets.
  - The default build directory (a fresh temporary directory) is not removed.
- `meson`:
  - Header-only projects have no targets; custom and run targets are ignored.
  - `rebuild=True` cleans the whole project, not only the target.
  - The default build directory (a fresh temporary directory) is not removed.
- `ninja`:
  - A target is any output of a rule whose name contains `link`.
  - `flags` replace a rule's whole flag variable (e.g. CMake's `$FLAGS`),
    including `-std=` or `-fPIC`; rules without one only get them appended.
- `compile_commands.json`:
  - The targets are object files, so `run()` is not useful; `rebuild` has
    no effect, the compile command always runs.
- `cargo`:
  - The flags are passed via `RUSTFLAGS`, so they apply to all dependencies
    as well and trigger a full rebuild.
  - Always builds the `debug` profile; the output paths of tests and
    benchmarks are not exact (cargo adds a hash to their file names).
- `bazel`:
  - Only `cc_*` and `py_*` rules (`binary`, `library`, `test`) are targets.
  - `rebuild=True` runs `bazel clean` for the whole workspace.
  - A `.bazelversion` pin must match the installed bazel; `find_build_system`
    always uses the `bazel` on the PATH.
- `autotools`:
  - Without `build_path`, `autoreconf`/`configure`/`make` run in the source
    directory and write their files there.
  - The target list contains the many internal automake targets.
  - Some handwritten `configure` scripts reject the `CFLAGS=...` arguments.
  - Projects without a `configure` script need autoconf, automake and libtool.

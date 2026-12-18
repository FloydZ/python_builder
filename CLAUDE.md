# CLAUDE.md

`build_system_parser` wraps build systems (make, CMake, ninja, cargo, bazel,
`compile_commands.json`) behind one API: list targets, build them with extra or
replaced compiler flags, and run them.

## Layout

- `build_system_parser/common.py`: `Target`, the `Builder` base class, and
  `run_cmd`. All subprocess calls must go through `run_cmd`. Calling
  `Popen(...).wait()` before reading the pipe deadlocks once the output passes
  64 KiB.
- One module per builder: `make.py`, `cmake.py`, `ninja.py`, `cargo.py`,
  `bazel.py`, `compile_commands.py`. `compile.py` is a stub whose `build()`
  does nothing.
- `builder.py`: `find_build_system(path)` detects the build system of a file
  or directory.
- `__init__.py`: re-exports plus the CLI `main()`. `cli.py` is the
  `build_system_parser` entry point.

## Design rule: let the tool parse its own build files

Text-parsing build files failed on every real project tried. Each builder now
asks the tool itself:

| builder | target discovery |
|---|---|
| Make | `make -pRrq` database dump (the bash-completion technique) |
| CMake | CMake File API (codemodel-v2) after configure; needs CMake >= 3.14 |
| Ninja | `ninja -t targets all`; a target is any rule whose name contains `link` (case-insensitive, `symlink` excluded) |
| Cargo | `cargo metadata --no-deps` |
| Bazel | `bazel query 'kind("^(cc_binary\|...) rule$", //...)'` |

Keep it this way. Do not add regex parsing of Makefiles, CMakeLists or BUILD
files.

## Flags

`build(target, add_flags="", flags="")`: `flags` replaces the compiler flags,
`add_flags` appends to them. Both are space-separated strings.

- Make: exported as `CFLAGS`/`CXXFLAGS`. This only works if the Makefile uses
  them.
- CMake: the project is re-configured with
  `-DCMAKE_C_FLAGS`/`-DCMAKE_CXX_FLAGS` on every build. Environment
  `CFLAGS` is only read when the cache is first created.
- Cargo: `RUSTFLAGS`. Bazel: one `--copt` per flag; `flags` also disables the
  toolchain's `default_compile_flags` feature.
- Ninja: the build runs on temporary copies of the ninja files (incl.
  `include`/`subninja`) whose compile rules (`... -c $in`) are rewritten:
  `add_flags` are appended, `flags` replace the rule's `$...flags` variables.
- compile_commands: `add_flags` are appended; `flags` drop the compiler flags
  but keep inputs, outputs, `-I`/`-D`/`-U`/`-include`/`-x`/sysroot/target.

## Tests

```bash
pytest            # configured in pyproject.toml, run from the repo root
```

- Test modules are named after the builder (`test/make.py`, not
  `test_make.py`). `python_files = ["*.py"]` in pyproject.toml handles that.
- Tests use paths relative to the repo root (`"test/make/"`).
- Running the bazel tests creates `test/bazel/*/bazel-*` symlinks that contain
  bazel's own Python tests. `norecursedirs` excludes them.
- `test/regressions.py` holds one test per bug found against real projects.
  Add to it when fixing a bug.
- The toolchain (gcc, make, cmake, ninja, cargo, bazel 7) comes from
  `shell.nix`.

## Validating against real projects

The unit fixtures are tiny. Before claiming a builder works, run it against
real projects, each cloned into its own scratch directory outside the repo.
These worked well as targets:

- Make: antirez/kilo, lua/lua (lowercase `makefile`), DaveGamble/cJSON
- CMake / Ninja / compile_commands: cJSON and madler/zlib. Generate the
  ninja file and the database with
  `cmake -G Ninja -DCMAKE_EXPORT_COMPILE_COMMANDS=ON`.
- Cargo: sharkdp/hexyl (lib + bin + example + test), BurntSushi/ripgrep
  (workspace)
- Bazel: bazelbuild/examples `cpp-tutorial/*`. Several other examples pin
  Bazel 9 through `.bazelversion` and will not run with the nix Bazel 7.

## Known gotchas / open issues

- `Builder.target(name)` returns all exact matches, or if there are none all
  substring matches; a single match is returned as the `Target` itself, none
  as `[]`. Names can collide: in cargo the lib and bin of `hexyl` are both
  named `hexyl`, and ninja names include the output dir (`build_ninja/simple`).
- `Target(**kwargs)` stores extra kwargs as attributes. Cargo's `kind=` shadows
  the `Target.kind()` method.
- `clean_lines` left-strips every output line, so indentation in tool output
  is lost.
- `build(..., rebuild=True)` is the default for every builder: Make passes
  `-B`, CMake `--clean-first`, Ninja/Cargo clean the target/package first,
  Bazel runs `bazel clean` (no per-target clean exists). `make -B` is
  inherited by recursive makes through `MAKEFLAGS` and breaks some projects
  (redis, fd, cJSON's `ln -s`); use `rebuild=False` for those.
- CMake's default build dir is a fresh `mkdtemp` per instance. Pass
  `build_path` to reuse one.
- `ripgrep` metadata includes many workspace members. Cargo builds pass
  `-p <package>` so that targets are unambiguous.

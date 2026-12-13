# Plan: standalone `book-loader` binary for macOS, built with Pixi

Status: **built and smoke-tested** (2026-12-12). Not yet installed or committed.

**Results:**

- **Folder build:** 104 MB.
- **Speed:** `--version` starts in 0.1 s; a test EPUB → PDF conversion takes
  0.36 s once fontconfig has built its cache.
- **Versions:** WeasyPrint 70.0, Pango 1.58.2, Python 3.13.18,
  PyInstaller 6.22.3, all from conda-forge.
- **Smoke test** (all passing):
  - every bundled library links only to the bundle or macOS
  - `--version`, `info`, `auth info` and `kobo list` run without errors
  - a self-test imports every module and runs crypto round trips
  - a real EPUB → PDF conversion works, and the rendered page shows correct
    Latin, Traditional Chinese, italic, bold and ligatures
  - no library is loaded from outside the bundle or macOS (checked via
    `DYLD_PRINT_LIBRARIES`)
- **Cooldown:** `exclude-newer` is confirmed to be honoured. Resolving with an
  old cutoff date is refused.
- **Version drift from `uv.lock`:** pycryptodome resolved to 4.6.0 (`uv.lock`
  has 3.23.0). The self-test covers the APIs used (AES-CBC/ECB, ARC4, RSA
  PKCS1_v1_5, SHA, DerSequence, oscrypto key parsing). A real ACSM
  fulfilment and decryption has not been tested.

**Decisions:**

- **Full build only**, with PDF conversion built in. The lite variant is
  dropped, so Phase 2 below no longer builds it.
- **Folder build**, installed under `~/.local/opt` with a link from
  `~/.local/bin`.
- **No run-time sandbox** (`sandbox-exec`).

- **Target:** Apple Silicon (arm64) macOS, with PDF conversion inside the
  binary.
- **Build host:** your Mac (macOS 27.2.1), using Pixi 0.85 (installed).
- **Out of scope:** a Linux binary, and isolated builds in a VM. The VM
  approach is deferred; see [tart-isolated-builds.md](tart-isolated-builds.md).

---

## 1. Why Pixi rather than uv

Both tools install packages into a project-local environment that you never
have to activate or manage. The difference is **which packages they can
install**:

| | uv | Pixi |
|---|---|---|
| Python packages (from PyPI) | Yes | Yes (Pixi uses uv's own resolver code for these) |
| A Python interpreter | Yes | Yes (from conda-forge) |
| **Native, non-Python libraries** (Pango, cairo, GLib, HarfBuzz, fontconfig, ...) | **No** | **Yes** (from conda-forge) |
| Lock file with hashes | `uv.lock` (already in the repo) | `pixi.lock` |
| Installed on your Mac | No | Yes |

**The deciding factor is WeasyPrint.** It loads Pango, cairo and GLib at
runtime, and those aren't Python packages, so uv can't provide them. With
only uv, the full build would need either:

- **Homebrew's Pango**, installed system-wide plus the
  `DYLD_FALLBACK_LIBRARY_PATH` setting, which you wanted to avoid; or
- **hand-vendored copies of the libraries**, which would be fragile.

Pixi puts the Python packages *and* the native libraries into one local
`.pixi/` folder, pinned in one lock file, and PyInstaller bundles them from
there.

**If you choose the lite build, uv would be enough.** With no native
libraries, a single command like `uv run --with pyinstaller pyinstaller ...`
would build it. I'd still use Pixi for both variants so there is one build
path and one tool, and because Pixi is the one already installed.

**Costs of adding Pixi:**

- **A second lock file.** `uv.lock` keeps serving development (per
  `CLAUDE.md`). `pixi.lock` is resolved separately, so the binary can contain
  slightly different versions than your dev environment. We accept that and
  rely on the smoke test (Phase 1, step 6). We could tighten it later by
  generating version constraints from `uv.lock`.
- **A second package source to trust.** conda-forge is community-built from
  public recipes, and every package is hash-pinned in `pixi.lock`. That adds
  to the trust list in section 3.
- **Keeping it separate from development.** The Pixi setup goes in its own
  `pixi.toml` and installs this project from its local path. `pyproject.toml`
  stays the single place where dependencies are declared, and the uv workflow
  in `CLAUDE.md` doesn't change.

---

## 2. Folder build vs. single-file build

Both are made by PyInstaller and contain the same things: a private copy of
Python, every dependency, and the native libraries (Pango, cairo, ...). Neither
needs Python, pipx, or a virtual environment on your machine. The difference is
how those things are laid out on disk.

| | Folder build (`--onedir`) | Single file (`--onefile`) |
|---|---|---|
| What you get | A `book-loader/` folder with the executable plus `_internal/` (Python, libraries) | A single `book-loader` executable |
| What happens when you run it | Starts directly from the folder | First unpacks everything into a temporary folder, then runs, then deletes it |
| Startup time | Fast (~0.2–0.5 s) | Slower each run (likely 1–3 s with Pango, cairo etc. bundled; to be measured) |
| Install | Copy the folder to `~/.local/opt/book-loader/`, then add a link at `~/.local/bin/book-loader` | Copy one file into `~/.local/bin/` |
| Moving or sharing it | Zip the folder | Copy one file |
| Security note | Files stay where you put them | Unpacks code into a temp folder on every run, which is slightly more exposed |

**Recommendation: folder build.** After a one-line link, typing `book-loader`
behaves the same either way, and the folder build starts faster. The build
script can produce either one with a flag, so this can change later.

---

## 3. Supply-chain risk

There are two separate times when a malicious dependency could do harm:

1. **At build time.** Installing packages and running PyInstaller executes
   third-party code. In a malicious package that could be an install script,
   code that runs when the package is imported, or a PyInstaller hook. Since
   this plan builds directly on your Mac, that code runs with your user
   permissions. Isolating it is what the deferred Tart plan was for.
2. **At run time.** Every time you run `book-loader`, all the bundled
   dependency code runs on your Mac with your full user permissions, including
   access to the Adobe keys in `~/.config/book-loader/.adobe/`. No build
   setup changes this.

Measures in this plan:

| Measure | Guards against | Status |
|---|---|---|
| **Lock file with hashes.** Every package is pinned to exact bytes in `pixi.lock`. | A package being swapped or a version being re-uploaded after the fact | Builds install strictly from the lock (`pixi install --locked`) |
| **Prebuilt packages only** (no packages built from source) | Arbitrary setup code running at install time | All 24 Python packages already ship prebuilt; enforce it in the Pixi PyPI settings (to confirm the exact option). conda-forge packages are always prebuilt |
| **Waiting period before upgrades** (only accept releases older than about 14 days) | Freshly hijacked releases, which are usually caught within days | Proposed: a habit when running `pixi update`, or Pixi's equivalent of uv's `exclude-newer` if it has one (to check) |
| **Reviewing the lock-file diff on every upgrade** | Unexpected new transitive dependencies | Proposed habit |
| **Fewer dependencies.** The lite build drops 10 of 24 Python packages, plus about 20 native libraries | Less code to trust | Your call (section 4) |
| **Restricting the binary while it runs** (optional `sandbox-exec` profile: network only to Adobe, files only in the relevant folders) | Some damage at run time | Optional later step. Still works on 27.2.1 (tested), but Apple is phasing it out (see the note below) |

The current Python dependencies (24 for the full build, 14 for lite):

- **Core (lite):** asn1crypto, click, colorama, ebooklib, lxml, oscrypto,
  pillow, prompt-toolkit, pyasn1, pycryptodome, questionary, rsa, six, wcwidth
- **Added by PDF conversion:** cffi, cssselect2, fonttools, pycparser, pydyf,
  pyphen, tinycss2, tinyhtml5, weasyprint, webencodings
- **Added by PDF conversion, from conda-forge:** about 20 native libraries
  (Pango, cairo, GLib, HarfBuzz, fontconfig, freetype, fribidi, pixman, ...)

**Note on `sandbox-exec` and macOS 27:**

- Apple has deprecated it for years.
- The macOS 27 SDK documentation says programs built against the 27 SDK that
  opt into the old sandbox profiles are killed. That rule targets programs
  calling the sandboxing function themselves.
- Wrapping the binary with Apple's own `sandbox-exec` command is a different
  case, and it still runs (tested on 27.2.1).
- It may still stop working in a future release, so treat it as a "nice while
  it lasts" layer.

**Note:** `oscrypto` had its last release in 2022. On macOS it uses Apple's
Security framework, so it works, but it is effectively unmaintained.

---

## 4. Full vs. lite build

| | Full | Lite |
|---|---|---|
| `--to-pdf` | Built in (WeasyPrint) | Needs `--convert-engine calibre` and Calibre installed |
| Dependencies to trust | 24 Python packages + about 20 native libraries | 14 Python packages |
| Size | Estimated 80–120 MB (to be measured) | Much smaller |
| Build difficulty | Bundling WeasyPrint's libraries is the hard part | Straightforward |

The plan builds **both** variants from the same setup, so you can decide after
seeing real sizes and trying the PDF output.

---

## 5. Implementation phases

### Phase 1: Pixi environment and full build

1. `pixi.toml`:
   - conda-forge packages: `python=3.13`, `pango`, `cairo`, `glib`,
     `harfbuzz`, `fontconfig`, `pyinstaller`
   - PyPI: `book-loader` from the local path (`path = "."`)
   - tasks: `build`, `build-lite`, `smoke-test`, `install-local`
   - `.pixi/` added to `.gitignore`
2. `packaging/entry.py`: a small launcher that calls `book_loader.cli:cli`
   (the current `main.py` is a placeholder).
3. `packaging/book-loader.spec`, the PyInstaller recipe:
   - include all of `weasyprint`, `pyphen`, `tinycss2` and `cssselect2`, with
     their data files (WeasyPrint is only imported when converting to PDF, so
     PyInstaller would otherwise miss it)
   - copy the package metadata, which `cli.py:12` needs for `--version`
   - bundle the Pango / GLib / cairo / HarfBuzz / fontconfig libraries from
     `.pixi/`
   - a `BUILD_VARIANT` switch that leaves out the WeasyPrint stack for lite
4. A startup hook that makes WeasyPrint load the **bundled** libraries and use
   a bundled font configuration, never Homebrew or system paths.
5. Check that PyInstaller builds and signs correctly on macOS 27, since 27 is
   new. Use the newest PyInstaller, and check its changelog for macOS 27
   fixes.
6. `smoke-test`: run the built binary with Homebrew paths hidden:
   - `--version`, `info`, `auth info`, `kobo list`
   - one real EPUB → PDF conversion (full only)
   - a check that every bundled library resolves inside the bundle (`otool -L`)

### Phase 2: lite variant and measurements

1. `pixi run build-lite`; then run the smoke test against it.
2. Measure size (full vs. lite) and startup time (folder vs. single file).
3. Decide on the variant and the layout with real numbers.

### Phase 3: install and documentation

1. `pixi run install-local`: copy the folder build to
   `~/.local/opt/book-loader/` and link it from `~/.local/bin/book-loader`.
   Print the build's SHA-256 hash.
2. Add a README section covering building, the two variants, and upgrading
   dependencies (waiting period, lock-file review).
3. Add a short note to `CLAUDE.md`: uv remains the dev workflow, and Pixi is
   used only for building the binary.

---

## 6. Open questions for you

1. **Full vs. lite:** build both and decide after Phase 2, as planned?
2. **Folder build** (recommended) or **single file**? This can also wait for
   the Phase 2 measurements.
3. **Restricting the binary at run time** (`sandbox-exec`): add it as a small
   later phase, or skip it?

---

## Appendix: why containers (Podman, Docker, apple/container) cannot build this

- **Every container tool on a Mac runs Linux.** Podman and Docker Desktop run
  one hidden Linux VM and put the containers inside it. `apple/container`
  instead runs each container in its own small Linux VM (it needs macOS 26 or
  later, which you have), but each one is still Linux.
- **macOS containers do not exist.** A container borrows the kernel of the
  machine it runs on. Linux has built-in features for walling processes off
  from each other, which is what containers are made of. The macOS kernel has
  no equivalent, so the only isolated macOS environments are full VMs.
- **PyInstaller cannot build for another operating system.** It packages the
  Python it is running on, along with that system's native libraries, so a
  Linux container produces a Linux program.
- If a Linux build is ever wanted, `apple/container` would beat Podman here:
  it is Apple's own tool and needs no separately managed Podman VM.

## Sources

- Pixi documentation: https://pixi.sh
- Apple on `sandbox-exec` being deprecated: https://developer.apple.com/forums/thread/777509
- `sandbox_init` and the macOS 27 SDK: https://lists.mindrot.org/pipermail/openssh-unix-dev/2026-August/042690.html
- apple/container (Linux only, macOS 26+): https://github.com/apple/container

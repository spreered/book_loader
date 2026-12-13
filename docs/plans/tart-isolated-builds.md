# Deferred: isolated builds in a Tart macOS VM

Status: **deferred** (2026-11-27). This was split out of
[standalone-binary.md](standalone-binary.md) so the main plan can focus on a
Pixi build directly on the Mac. Nothing here has been built. Revisit if you
want the build step isolated from your home directory.

Written for a **macOS 27.2.1** host. Anything marked "to verify" was never
checked.

---

## What Tart is

Tart runs full macOS (or Linux) virtual machines on Apple Silicon, using
Apple's own Virtualization.framework.

- **Home:** the project has moved from Cirrus Labs to OpenAI. The repository
  is `github.com/openai/tart` and the install command is
  `brew install openai/tools/tart`. One guide reports that the old
  `cirruslabs/cli/tart` Homebrew tap is frozen at 2.32.1; unconfirmed.
- **License:** FSL-1.1-ALv2. Free for any use except building a competing
  commercial product, and each release becomes Apache-2.0 two years after it
  ships. Personal use is fine.

**How it would fit:** the main plan's `pixi run build` would run unchanged
inside a throwaway VM, through a wrapper script. Nothing in the Pixi build has
to change to adopt this later.

## Costs

The VM is only used for **building**. The finished binary runs directly on the
Mac with no VM.

| Cost | When | Size or time |
|---|---|---|
| Download the base image (macOS 27 guest) | Once (and again only if you choose to upgrade the base) | About 30 GB (one report: 29.9 GB for the vanilla image) |
| Make a "golden" build image (base plus Pixi plus the locked dependencies installed) | Once, then again whenever dependencies change | A few minutes; stored as a stacked copy, about 1–2 GB |
| Make a throwaway copy of the golden image for one build | Each build | Near-instant and nearly free on disk |
| Boot the VM | Each build | Tens of seconds (to verify) |
| Run PyInstaller | Each build | About 1–2 minutes |
| Delete the throwaway copy | Each build | Instant |

Everything lives in `~/.tart/`: VMs in `~/.tart/vms/`, downloaded images in
`~/.tart/cache/OCIs/`.

**Stacked copies (macOS 27 and later).** `tart clone --stacked` makes a VM that
writes only to its own private overlay disk (in Apple's ASIF format), leaving
the original disk as a shared, read-only base.

- The downloaded base is never modified.
- The golden image and each build copy store only their own changes.
- Tart recommends keeping these chains short, because every extra layer adds
  work each time the VM starts. Ours would be base → golden → build copy.
- To verify: whether `--stacked` accepts a *local* VM as its base. If it
  doesn't, the build copy would be a normal APFS copy (`clonefile`) of the
  golden image instead, which is also near-instant.

**Gotcha:** when disk space runs low, Tart automatically deletes the least
recently used cached downloads (up to 100 GB by default). With stacked copies,
that cache holds the base the golden image depends on. Set
`TART_NO_AUTO_PRUNE=1`, and verify how Tart treats a cached base that other VMs
still use.

## What it protects, and what it doesn't

- **Build time: protected.** Code that runs during the build (install
  scripts, code run on import, PyInstaller hooks) could not read anything the
  VM isn't given:
  - `~/.ssh`, browser profiles, cookies, or shell history
  - the Adobe authorization files (`~/.config/book-loader/.adobe/`)
  - the Kobo database
  - your keychain or passkeys

  The VM would get the source folder **read-only**
  (`--dir=src:~/space/book_loader:ro`) and a separate, empty output folder.
- **Run time: not protected.** A malicious dependency still ends up in the
  binary and runs on the Mac with full user permissions. The main plan's lock
  file, prebuilt-packages-only rule and waiting period apply either way.
- **Possible extra: offline builds.** Download dependencies once while making
  the golden image, then build with the network off. How to fully cut off the
  network is to verify; `--net-softnet` at least blocks the VM from reaching
  the Mac.

## Image versions and archiving

- **Guest version: macOS 27, the same as the host.**
  - One blog post reports the images as
    `ghcr.io/cirruslabs/macos-golden-gate-vanilla` and
    `macos-golden-gate-base`, the latter with developer tools and Tart's guest
    agent. Confirm on the Cirrus Labs package page.
  - They use the ASIF disk format, which needs a host on macOS 26 or later.
- **Pin the base by digest** (`...@sha256:<digest>`) in
  `packaging/tart/base-image.txt`, not by a tag like `latest`.
- **Golden image:** a stacked local VM named `book-loader-builder-<date>`,
  rebuilt by `packaging/tart/provision.sh` from the pinned base plus the lock
  files. Keep the current one and the previous one; delete older ones with
  `tart delete`.
- **Archiving:** to verify. It's unknown whether `tart export` / `tart push`
  include the base of a stacked VM. "Rebuild from script" is the dependable
  path. Pushing to a private registry would need `tart login`, which stores
  the registry password in your keychain.

## Keychain and passkeys

- **The unlocked-keychain requirement.** On macOS 15 and later,
  Virtualization.framework needs the login keychain unlocked to start a VM,
  and fails otherwise with errors like "Failed to generate keypair". My
  inference, not documented: macOS 15+ gives each VM an identity key, for
  iCloud support, and keeps it in the keychain.
- **What it means for you: nothing.** Starting Tart from Terminal while
  logged in at your desktop means the keychain is already unlocked.
- **Tart's headless workarounds** (automatic login, an empty-password
  keychain, a scripted `security unlock-keychain`) all weaken security. None
  of them would be needed.
- **What Tart stores in your keychain:** registry passwords, and only after
  `tart login`. Public images need no login. Tart cannot read your other
  keychain items without asking.
- **The VM cannot see your passkeys.**
  - It is a separate macOS installation with its own empty keychain, and has
    no path to the host's keychain or Secure Enclave.
  - iCloud Keychain would be reachable only if you signed in to your Apple
    Account inside the VM, which macOS 15+ hosts and guests allow. **Rule:
    never sign in to an Apple Account in the build VM.**
- **Network and login:**
  - Base images ship with the login `admin` / `admin` and SSH turned on. They
    are reachable only from the Mac on the default NAT network; change the
    password in the golden image anyway.
  - Use `--net-softnet` for builds. Default NAT lets the VM reach the LAN and
    any services on the Mac that listen on all network interfaces.

## Implementation sketch, if revived

1. Install Tart, confirm the image name, pin its digest, and set
   `TART_NO_AUTO_PRUNE=1`.
2. `packaging/tart/provision.sh`:
   - make a stacked copy of the base
   - change the `admin` password
   - install Pixi and pre-install the locked environment
   - shut down
3. `scripts/build-in-vm.sh`:
   - make a throwaway copy of the golden image
   - start it with `--net-softnet`, the source folder shared read-only and an
     output folder writable
   - over SSH, run `pixi run build` and `pixi run smoke-test`
   - copy the result into `dist/` and print its SHA-256 hash
   - delete the copy
4. Questions to answer first:
   - whether to rebuild the golden image from script only, export it to a
     disk, or push it to a private registry
   - whether offline builds are worth the extra setup

## Sources

- Tart FAQ (keychain, storage, auto-cleanup, softnet, stacked clones): https://tart.run/faq/
- Tart quick start (install, `--dir ...:ro`, admin/admin): https://tart.run/quick-start/
- Tart repository and license: https://github.com/openai/tart
- Apple: Using iCloud with macOS virtual machines: https://developer.apple.com/documentation/virtualization/using-icloud-with-macos-virtual-machines
- macOS 27 Tart images, ASIF, size (single source): https://www.starryhope.com/mac/tart-macos-linux-vms/
- Frozen Homebrew tap report: https://computingforgeeks.com/install-tart-macos-linux-vms-apple-silicon/
- Tart's use of `clonefile`: https://gitlab.com/gitlab-org/fleeting/nesting/-/merge_requests/7

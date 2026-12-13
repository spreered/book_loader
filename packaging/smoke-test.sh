#!/usr/bin/env bash
# Smoke-test the frozen binary in a clean environment.
#   packaging/smoke-test.sh dist/book-loader/book-loader
#
# Runs with an empty environment, a throwaway HOME and a throwaway
# BOOK_LOADER_AUTH_DIR, so it never reads or writes your real authorization,
# Kobo library or font cache, and needs no network.
set -euo pipefail

BIN="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
BUNDLE="$(dirname "$BIN")"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/book-loader-smoke.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/home" "$TMP/auth"

pass() { printf '  \033[32mok\033[0m   %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; [ -n "${2:-}" ] && printf '%s\n' "$2" | sed 's/^/       /'; exit 1; }

# Run the binary with nothing inherited from the caller's environment.
clean() {
  env -i HOME="$TMP/home" TMPDIR="$TMP" PATH=/usr/bin:/bin:/usr/sbin:/sbin \
    BOOK_LOADER_AUTH_DIR="$TMP/auth" LANG=en_US.UTF-8 "$@"
}

# Run a CLI command; fail if Python crashed (exit status alone is not enough,
# because some commands legitimately exit non-zero in an empty environment).
check() {
  local label="$1"; shift
  local out
  out="$(clean "$BIN" "$@" 2>&1 || true)"
  if grep -qE "Traceback|ModuleNotFoundError|ImportError|could not import some external libraries" <<<"$out"; then
    fail "$label" "$out"
  fi
  pass "$label"
}

echo "Smoke testing $BIN"

# 1. Static check: every bundled Mach-O file links only to the bundle or macOS.
bad_links=""
while IFS= read -r -d '' f; do
  file -b "$f" | grep -q "Mach-O" || continue
  while read -r dep; do
    case "$dep" in
      @rpath/*|@loader_path/*|@executable_path/*|/usr/lib/*|/System/*) ;;
      *) bad_links+="$f -> $dep"$'\n' ;;
    esac
  done < <(otool -L "$f" | tail -n +2 | awk '{print $1}')
done < <(find "$BUNDLE" -type f -print0)
[ -z "$bad_links" ] && pass "bundled libraries link only to the bundle or macOS" \
  || fail "bundled libraries link outside the bundle" "$bad_links"

# 2. Version from package metadata.
ver="$(clean "$BIN" --version 2>&1)" || fail "--version" "$ver"
grep -q "version" <<<"$ver" && pass "--version ($ver)" || fail "--version" "$ver"

# 3. CLI commands that need no network or real data.
check "info" info
check "auth info" auth info
check "kobo list (empty library)" kobo --source "$TMP/no-kobo" list
check "convert --help" convert --help

# 4. Self-test: all modules import, crypto round trips, WeasyPrint loads.
st="$(clean BOOK_LOADER_SELFTEST=1 "$BIN" 2>&1)" || fail "self-test" "$st"
grep -q "SELFTEST OK" <<<"$st" && pass "self-test (modules, crypto, $(grep weasyprint <<<"$st"))" \
  || fail "self-test" "$st"

# 5. Real EPUB -> PDF conversion, recording every library the process loads.
python packaging/make-test-epub.py "$TMP/test.epub"
conv="$(clean DYLD_PRINT_LIBRARIES=1 "$BIN" convert "$TMP/test.epub" -o "$TMP/test.pdf" 2>&1)" \
  || fail "EPUB -> PDF conversion" "$conv"
[ "$(head -c 5 "$TMP/test.pdf" 2>/dev/null)" = "%PDF-" ] \
  && pass "EPUB -> PDF conversion ($(wc -c <"$TMP/test.pdf" | tr -d ' ') bytes)" \
  || fail "EPUB -> PDF conversion (no PDF written)" "$conv"

# Every loaded library must come from the bundle or from macOS itself.
# dyld logs "dyld[pid]: <UUID> /path" per image (the UUID is printed on newer
# macOS) plus status lines without a path, which are ignored.
loaded="$(grep -E '^dyld\[[0-9]+\]: ' <<<"$conv" \
  | sed -E 's/^dyld\[[0-9]+\]: (<[0-9A-Fa-f-]+> )?//' | grep '^/' || true)"
[ -n "$loaded" ] || fail "could not read the loaded-library log (dyld output format changed?)" "$conv"
foreign="$(grep -vE "^($BUNDLE/|/usr/lib/|/System/)" <<<"$loaded" || true)"
[ -z "$foreign" ] && pass "no libraries loaded from outside the bundle" \
  || fail "libraries loaded from outside the bundle" "$foreign"

echo "All smoke tests passed."

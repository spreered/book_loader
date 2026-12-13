#!/usr/bin/env bash
# Install the folder build:  packaging/install-local.sh dist/book-loader
#   -> ~/.local/opt/book-loader/   (the folder)
#   -> ~/.local/bin/book-loader    (a link to its executable)
# Set BOOK_LOADER_PREFIX to install somewhere other than ~/.local.
set -euo pipefail

SRC="${1:?usage: install-local.sh dist/book-loader}"
PREFIX="${BOOK_LOADER_PREFIX:-$HOME/.local}"
DEST="$PREFIX/opt/book-loader"
LINK="$PREFIX/bin/book-loader"

[ -x "$SRC/book-loader" ] || { echo "No build found at $SRC; run: pixi run build" >&2; exit 1; }
mkdir -p "$PREFIX/opt" "$PREFIX/bin"

# Copy next to the destination first, then swap, so a failed copy never leaves
# a half-installed folder behind.
STAGING="$DEST.new"
rm -rf "$STAGING"
cp -R "$SRC" "$STAGING"
if [ -e "$DEST" ]; then
  rm -rf "$DEST.old"
  mv "$DEST" "$DEST.old"
fi
mv "$STAGING" "$DEST"
rm -rf "$DEST.old"
ln -sfn "$DEST/book-loader" "$LINK"

echo "Installed: $DEST"
echo "Linked:    $LINK"
echo "SHA-256:   $(shasum -a 256 "$DEST/book-loader" | cut -d' ' -f1)"

case ":$PATH:" in
  *":$PREFIX/bin:"*) ;;
  *) echo "Note: $PREFIX/bin is not on your PATH. Add to ~/.zshrc:"
     echo "  export PATH=\"$PREFIX/bin:\$PATH\"" ;;
esac
# Look for other copies on PATH, ignoring the Pixi build environment's own
# entry-point script: `pixi run` puts it first only while a task runs.
search_path="$PATH"
if [ -n "${CONDA_PREFIX:-}" ]; then
  search_path="$(tr ':' '\n' <<<"$PATH" | grep -vxF "$CONDA_PREFIX/bin" | paste -sd: -)"
fi
other="$(PATH="$search_path" command -v book-loader || true)"
if [ -n "$other" ] && [ "$other" != "$LINK" ]; then
  echo "Note: another book-loader comes first on your PATH: $other"
fi

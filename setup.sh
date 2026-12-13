#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$REPO_DIR/.venv"
BIN_DIR="$HOME/.local/bin"

echo "Setting up NewsTrader in $REPO_DIR..."

if command -v uv >/dev/null 2>&1; then
  uv venv "$VENV_DIR" --quiet || true
  uv pip install --python "$VENV_DIR/bin/python" -e "$REPO_DIR" --quiet
else
  python3 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --upgrade pip --quiet
  "$VENV_DIR/bin/pip" install -e "$REPO_DIR" --quiet
fi

mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/newstrader" <<EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/newstrader" "\$@"
EOF
chmod +x "$BIN_DIR/newstrader"

echo ""
echo "Setup complete! You can now run NewsTrader from any directory:"
echo "  newstrader scan"
echo "  newstrader watch --time 20:00"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo ""
    echo "Note: Add $BIN_DIR to your PATH if 'newstrader' is not found:"
    echo "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc && source ~/.zshrc"
    ;;
esac

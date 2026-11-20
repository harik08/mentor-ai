#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────
#  Mentor AI — Unified Test & Build Script (Linux VPS)
#
#  Usage:
#    chmod +x scripts/test.sh
#    ./scripts/test.sh              # Run all tests + build
#    ./scripts/test.sh --backend    # Backend only
#    ./scripts/test.sh --frontend   # Frontend only
#    ./scripts/test.sh --build      # Frontend build only (no tests)
# ─────────────────────────────────────────────────────────────────────
set -euo pipefail

# ── Colours ──────────────────────────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m' # No Colour

# ── Helpers ───────────────────────────────────────────────────────────
header()  { echo -e "\n${BLUE}${BOLD}══ $1 ══${NC}"; }
success() { echo -e "${GREEN}✓ $1${NC}"; }
warn()    { echo -e "${YELLOW}⚠ $1${NC}"; }
fail()    { echo -e "${RED}✗ $1${NC}"; }

# ── Resolve project root (script lives in scripts/) ───────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

# ── Parse arguments ───────────────────────────────────────────────────
RUN_BACKEND=true
RUN_FRONTEND=true
RUN_BUILD=true

if [[ $# -gt 0 ]]; then
  RUN_BACKEND=false
  RUN_FRONTEND=false
  RUN_BUILD=false
  for arg in "$@"; do
    case "$arg" in
      --backend)  RUN_BACKEND=true ;;
      --frontend) RUN_FRONTEND=true ;;
      --build)    RUN_BUILD=true ;;
      --help|-h)
        echo "Usage: $0 [--backend] [--frontend] [--build]"
        echo "  (no args) = run everything"
        exit 0
        ;;
      *)
        warn "Unknown flag: $arg (ignored)"
        ;;
    esac
  done
fi

OVERALL_PASS=true

# ─────────────────────────────────────────────────────────────────────
#  BACKEND — Python / pytest
# ─────────────────────────────────────────────────────────────────────
if $RUN_BACKEND; then
  header "Backend Tests (pytest)"

  # Check Python is available
  if ! command -v python3 &>/dev/null; then
    fail "python3 not found — install Python 3.11+"
    OVERALL_PASS=false
  else
    # Use the project virtualenv if it exists
    PYTHON="python3"
    if [[ -f "venv/bin/python" ]]; then
      PYTHON="venv/bin/python"
      success "Using venv Python: $PYTHON"
    fi

    # Install dev deps if pytest is missing
    if ! "$PYTHON" -m pytest --version &>/dev/null; then
      echo "Installing test dependencies from requirements-dev.txt..."
      "$PYTHON" -m pip install -q -r requirements-dev.txt
    fi

    echo "Running pytest..."
    if "$PYTHON" scripts/check_backend.py -v --tb=short 2>&1; then
      success "All backend tests passed"
    else
      fail "Backend tests FAILED"
      OVERALL_PASS=false
    fi
  fi
fi

# ─────────────────────────────────────────────────────────────────────
#  FRONTEND — Node.js / vitest + Vite build
# ─────────────────────────────────────────────────────────────────────
FRONTEND_DIR="$PROJECT_ROOT/frontend"

if $RUN_FRONTEND || $RUN_BUILD; then
  header "Frontend Setup"

  # Check Node is available
  if ! command -v node &>/dev/null; then
    fail "Node.js not found — install Node 18+ (nvm recommended)"
    OVERALL_PASS=false
  else
    NODE_VER=$(node --version)
    success "Node: $NODE_VER"

    # Install npm dependencies if node_modules is missing or outdated
    if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
      echo "Running npm ci (clean install)..."
      npm ci --prefix "$FRONTEND_DIR"
    else
      success "node_modules already present (skipping install)"
    fi
  fi
fi

if $RUN_FRONTEND && command -v node &>/dev/null; then
  header "Frontend Tests (vitest)"
  if npm run test --prefix "$FRONTEND_DIR" 2>&1; then
    success "All frontend tests passed"
  else
    fail "Frontend tests FAILED"
    OVERALL_PASS=false
  fi
fi

if $RUN_BUILD && command -v node &>/dev/null; then
  header "Frontend Build (TypeScript + Vite)"
  if npm run build --prefix "$FRONTEND_DIR" 2>&1; then
    success "Frontend build succeeded"
  else
    fail "Frontend build FAILED"
    OVERALL_PASS=false
  fi
fi

# ─────────────────────────────────────────────────────────────────────
#  Summary
# ─────────────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if $OVERALL_PASS; then
  echo -e "${GREEN}${BOLD}  ✓  ALL CHECKS PASSED${NC}"
else
  echo -e "${RED}${BOLD}  ✗  SOME CHECKS FAILED — review output above${NC}"
  exit 1
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

#!/bin/bash
# =============================================================================
# Local-Only Test Runner Script
# =============================================================================
# Runs the full pytest test suite WITHOUT any API access or network calls.
# Uses synthetic data and MockConnector only.
#
# Usage:
#   ./scripts/run_local_tests.sh              # Run all tests
#   ./scripts/run_local_tests.sh --quick      # Run quick tests only (skip slow)
#   ./scripts/run_local_tests.sh --strategy   # Run strategy tests only
#   ./scripts/run_local_tests.sh --backtest   # Run backtest tests only
#
# Requirements:
#   - Python 3.8+
#   - pytest installed
#   - Test data generated (see scripts/generate_test_data.py)
# =============================================================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Default options
RUN_SLOW=true
TEST_FILTER=""
QUICK_MODE=false

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --quick)
            QUICK_MODE=true
            RUN_SLOW=false
            shift
            ;;
        --strategy)
            TEST_FILTER="-k strategy"
            shift
            ;;
        --backtest)
            TEST_FILTER="-k backtest"
            shift
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --quick      Run only quick tests (skip slow tests)"
            echo "  --strategy   Run only strategy tests"
            echo "  --backtest   Run only backtest tests"
            echo "  --help       Show this help message"
            echo ""
            echo "Examples:"
            echo "  $0                  # Run all tests"
            echo "  $0 --quick          # Run quick tests only"
            echo "  $0 --strategy       # Run strategy tests only"
            echo "  $0 --quick --strategy # Quick strategy tests"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Change to project root directory
cd "$(dirname "$0")/.."

# Check Python version
echo -e "${GREEN}Checking Python version...${NC}"
python_version=$(python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo -e "${GREEN}  Python $python_version${NC}"

# Check pytest
echo -e "${GREEN}Checking pytest...${NC}"
if ! python -m pytest --version &> /dev/null; then
    echo -e "${RED}  pytest not found! Installing...${NC}"
    pip install pytest -q
    echo -e "${GREEN}  pytest installed${NC}"
else
    pytest_version=$(python -m pytest --version | head -1 | cut -d' ' -f2)
    echo -e "${GREEN}  pytest $pytest_version${NC}"
fi

# Check test data exists
echo -e "${GREEN}Checking test data...${NC}"
if [ ! -f "data/BTCUSDT.csv" ]; then
    echo -e "${YELLOW}  BTCUSDT.csv not found! Generating synthetic data...${NC}"
    python scripts/generate_test_data.py --days 14 --symbols BTCUSDT ETHUSDT
    echo -e "${GREEN}  Test data generated${NC}"
else
    btc_rows=$(wc -l < data/BTCUSDT.csv)
    echo -e "${GREEN}  BTCUSDT.csv: $((btc_rows - 1)) candles${NC}"
fi

# Set up environment for local-only testing
export USE_MOCK_CONNECTOR_OVERRIDE=true
export USE_PUBLIC_ONLY_OVERRIDE=true
export USE_TESTNET_OVERRIDE=false

echo ""
echo "=============================================================================="
echo "                    LOCAL-ONLY TEST RUNNER"
echo "=============================================================================="
echo "Mode: Local-only (MockConnector, synthetic data)"
echo "Quick mode: $([ "$QUICK_MODE" = true ] && echo "Yes (skipping slow tests)" || echo "No")"
echo "Test filter: ${TEST_FILTER:-None}"
echo "=============================================================================="
echo ""

# Build pytest command
PYTEST_CMD="python -m pytest tests/"

if [ "$QUICK_MODE" = true ]; then
    PYTEST_CMD="$PYTEST_CMD -m \"not slow\""
    echo -e "${YELLOW}Skipping slow tests...${NC}"
fi

if [ -n "$TEST_FILTER" ]; then
    PYTEST_CMD="$PYTEST_CMD $TEST_FILTER"
fi

PYTEST_CMD="$PYTEST_CMD -v --tb=short"

# Run tests
echo -e "${GREEN}Running tests...${NC}"
echo "Command: $PYTEST_CMD"
echo ""

# Run pytest
$PYTEST_CMD

exit_code=$?

echo ""
echo "=============================================================================="
if [ $exit_code -eq 0 ]; then
    echo -e "${GREEN}ALL TESTS PASSED${NC}"
else
    echo -e "${RED}SOME TESTS FAILED${NC} (exit code: $exit_code)"
fi
echo "=============================================================================="

exit $exit_code

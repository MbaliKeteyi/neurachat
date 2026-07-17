#!/bin/bash
# NeuraChat - Master Control Script
# Runs complete workflow: test -> fix -> commit -> push

set -e

echo "================================================================================"
echo "NeuraChat - Master Control Script"
echo "================================================================================"
echo ""

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/3] Running Tests..."
cd "$PROJECT_ROOT"
python3 execute_workflow.py

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ WORKFLOW COMPLETE"
    echo ""
    echo "Next steps:"
    echo "  1. Verify GitHub repository exists"
    echo "  2. Check: git log --oneline (should show commit)"
    echo "  3. Check: git remote -v (should show origin)"
    echo "  4. Monitor: GitHub Actions for CI/CD"
    echo ""
else
    echo ""
    echo "❌ WORKFLOW FAILED"
    echo "Check output above for details"
    exit 1
fi

#!/bin/bash

# Elasticsearch Fraud Detection Cleanup Script
# Usage: ./cleanup.sh [--include-indices]

echo "🧹 Elasticsearch Fraud Detection Cleanup Utility"
echo "================================================"

# Check if Python 3 is available
if ! command -v python3 &> /dev/null; then
    echo "❌ Error: python3 is not installed or not in PATH"
    exit 1
fi

# Check if cleanup script exists
if [ ! -f "cleanup_elasticsearch.py" ]; then
    echo "❌ Error: cleanup_elasticsearch.py not found in current directory"
    exit 1
fi

# Check if config file exists
if [ ! -f "config.yaml" ]; then
    echo "❌ Error: config.yaml not found in current directory"
    echo "Please ensure you're running this from the fraud_builder directory"
    exit 1
fi

# Run the cleanup script with any provided arguments
echo "Starting cleanup process..."
python3 cleanup_elasticsearch.py "$@"

echo ""
echo "Cleanup process completed."
echo ""
echo "💡 Tips:"
echo "   • To include data deletion: ./cleanup.sh --include-indices"
echo "   • To run setup again: python3 setup_elasticsearch.py"
echo "   • Check logs above for any issues"
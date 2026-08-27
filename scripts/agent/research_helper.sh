#!/bin/bash
# Research Helper Script for Vienna AI/ML Companies
# This script can be used to quickly start research into specific AI/ML company categories

# Basic search function
search_companies() {
    local query="$1"
    echo "Searching for: $query"
    python3 scripts/tools/agent_search.py -m "$query" --live
}

# Main research areas
echo "=== Research Commands for Vienna AI/ML Companies ==="
echo

echo "1. General Vienna AI companies:"
search_companies "Vienna machine learning companies"

echo

echo "2. Computer vision and sensor data specific:"
search_companies "Vienna AI companies computer vision sensor data"

echo

echo "3. Medical imaging focused companies:"
search_companies "Vienna AI companies medical imaging"

echo

echo "4. Remote AI/ML opportunities in EU:"
search_companies "Remote AI ML engineering jobs EU Poland Czech France Nordic"

echo

echo "5. Medical AI startups specifically:"
search_companies "Vienna AI company contextflow medical AI"

echo

echo "=== Notes ==="
echo "Use the results to expand: vienna_companies.md, leads.md, events.md"
echo "Remember to tag with Local, Remote, Exact Match, Simply AI Related"
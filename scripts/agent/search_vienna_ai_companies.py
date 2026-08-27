#!/usr/bin/env python3

"""
Script to search for additional Vienna-based AI/ML companies that might be hiring
"""

import subprocess
import json
import time
import sys
from pathlib import Path

def run_search(query, live=True):
    """Run a search using the agent search bridge"""
    cmd = [sys.executable, "scripts/tools/agent_search.py", "-m", query]
    if live:
        cmd.append("--live")
    cmd.append("--delay")
    cmd.append("3")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return json.loads(result.stdout)
    else:
        print(f"Error running search for '{query}': {result.stderr}")
        return None

def main():
    print("Starting comprehensive search for Vienna AI/ML companies...")
    
    # Search for additional AI/ML companies in Vienna
    queries = [
        "Vienna AI startups technology companies",
        "Vienna machine learning engineering jobs",
        "Vienna computer vision companies",
        "Vienna medical AI companies",
        "Vienna sensor data engineering companies",
        "Vienna AI research institutions",
        "Vienna AI funding startups",
        "Vienna deep learning companies",
        "Vienna artificial intelligence engineering firms"
    ]
    
    all_results = []
    
    for query in queries:
        print(f"Searching: {query}")
        results = run_search(query)
        if results:
            all_results.extend(results)
        time.sleep(5)  # Be respectful with rate limiting
    
    # Save results to a file
    output_file = Path("output/vienna_ai_companies_search.json")
    with open(output_file, 'w') as f:
        json.dump(all_results, f, indent=2)
    
    print(f"Search complete. Results saved to {output_file}")

if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""
Script to search for additional Vienna-based AI/ML companies using the DDG search bridge.
"""

import subprocess
import sys
import time
import json

def search_companies(query):
    """Use the agent search bridge to find companies."""
    try:
        # Run the search command
        cmd = [
            sys.executable,
            "scripts/tools/agent_search.py",
            "-m",
            query,
            "--live"
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return json.loads(result.stdout)
        else:
            print(f"Error in search: {result.stderr}")
            return None
    except Exception as e:
        print(f"Exception occurred: {e}")
        return None

def main():
    print("Searching for additional Vienna AI/ML companies...")
    
    # Company search terms
    search_terms = [
        "Vienna machine learning companies",
        "Vienna AI startups",
        "Vienna artificial intelligence firms",
        "Vienna computer vision companies",
        "Vienna deep learning startups",
        "Vienna data science companies Austria",
        "Vienna ML engineering companies",
        "Vienna AI research companies",
        "Vienna medical AI companies",
        "Vienna AI consulting firms",
        "Vienna AI for manufacturing",
        "Vienna AI for logistics",
        "Vienna AI for finance",
        "Vienna AI for healthcare",
        "Vienna AI for energy"
    ]
    
    found_companies = []
    
    for term in search_terms:
        print(f"Searching: {term}")
        results = search_companies(term)
        if results:
            for result in results[:2]:  # Limit to first 2 results per term
                found_companies.append({
                    'name': result['title'],
                    'url': result['url'],
                    'snippet': result['snippet']
                })
        time.sleep(3)  # Be respectful to the search API
    
    # Save results
    with open("output/search_results.json", "w") as f:
        json.dump(found_companies, f, indent=2)
    
    print(f"Found {len(found_companies)} companies")

if __name__ == "__main__":
    main()
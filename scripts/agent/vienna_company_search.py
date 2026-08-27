#!/usr/bin/env python3
"""
Script to search for Vienna-based ML/AI companies using DDG search bridge.
This is a helper script that follows the safe internet protocol.
"""
import subprocess
import json
import time
import sys
from typing import List, Dict, Any

def search_companies(query: str, delay: int = 3) -> List[Dict[str, Any]]:
    """
    Search for companies using the DDG search bridge
    
    Args:
        query: Search query
        delay: Delay between searches in seconds
        
    Returns:
        List of search results
    """
    try:
        # Run the agent search with JSON output
        result = subprocess.run([
            "./.venv/bin/python", 
            "scripts/tools/agent_search.py", 
            "-m", query, 
            "--live"
        ], capture_output=True, text=True, timeout=60)
        
        if result.returncode == 0:
            # Parse the JSON output
            search_results = json.loads(result.stdout)
            return search_results
        else:
            print(f"Error running search: {result.stderr}")
            return []
    except Exception as e:
        print(f"Exception during search: {e}")
        return []

def main():
    # Start logging the search process
    print("Starting Vienna ML/AI company research...")
    
    # Search for Vienna-based companies in ML/AI space
    queries = [
        "Vienna AI company careers",
        "Vienna machine learning jobs",
        "Vienna ML engineer positions",
        "Vienna tech companies AI",
        "Vienna startups ML",
        "Vienna data science companies"
    ]
    
    all_results = []
    for i, query in enumerate(queries):
        print(f"Running search {i+1}: {query}")
        results = search_companies(query)
        all_results.extend(results)
        # Add delay between searches to respect throttling
        if i < len(queries) - 1:  # Don't delay after the last query
            time.sleep(delay)
    
    # Process results and save to file
    companies = []
    for result in all_results:
        if 'url' in result and result['url']:
            companies.append({
                'name': result.get('title', 'Unknown'),
                'url': result['url'],
                'description': result.get('description', ''),
                'source': 'DDG search'
            })
    
    # Write to file
    with open('docs/networking/vienna_companies.md', 'w') as f:
        f.write("# Vienna ML/AI Companies Directory\n\n")
        f.write("Companies in Vienna that potentially hire ML engineers:\n\n")
        for company in companies:
            f.write(f"- **{company['name']}**\n")
            f.write(f"  - URL: {company['url']}\n")
            f.write(f"  - Source: {company['source']}\n")
            if company['description']:
                f.write(f"  - Description: {company['description']}\n")
            f.write("\n")
    
    print(f"Found {len(companies)} companies in Vienna")

if __name__ == "__main__":
    main()
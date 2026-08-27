#!/usr/bin/env python3

"""
Research script to explore additional Vienna-based companies for ML/AI opportunities
"""

import subprocess
import json
import time

def search_companies():
    # List of companies to further investigate
    companies = [
        "Soneo AI",
        "Piur Imaging GmbH", 
        "Ora Computing",
        "Seldon Consulting",
        "Adastra Corporation"
    ]
    
    search_results = []
    
    for company in companies:
        # Use the agent search bridge to search for company + job opportunities
        cmd = f".venv/bin/python scripts/tools/agent_search.py -m \"company {company} machine learning engineer jobs Vienna Austria\" --live --delay 3"
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                # Parse the JSON result
                try:
                    data = json.loads(result.stdout)
                    search_results.append({
                        'company': company,
                        'search_results': data
                    })
                except json.JSONDecodeError:
                    print(f"Failed to parse JSON for {company}")
            else:
                print(f"Error running search for {company}: {result.stderr}")
        except subprocess.TimeoutExpired:
            print(f"Timeout searching for {company}")
        except Exception as e:
            print(f"Error running agent search for {company}: {e}")
        
        time.sleep(5)  # Throttle requests

    return search_results

if __name__ == "__main__":
    results = search_companies()
    print("Search Results:")
    for result in results:
        print(f"Company: {result['company']}")
        print(json.dumps(result['search_results'], indent=2))
        print()
#!/usr/bin/env python3

"""
Research remote AI/ML job opportunities in EU countries including Poland, Czech Republic, France, and Nordic countries
with focus on computer vision, sensor data, and medical imaging fields.
"""

import subprocess
import json
import time

def search_remote_ai_jobs():
    # Queries specifically focused on remote ML/AI positions in EU countries
    search_queries = [
        "computer vision engineer remote EU Poland", 
        "sensor data ML engineer remote EU Czech Republic",
        "medical imaging AI engineer remote EU France",
        "computer vision engineer remote Nordic countries",
        "machine learning engineer remote EU medical imaging",
        "deep learning engineer remote EU sensor data processing"
    ]
    
    all_results = []
    
    print("Searching for remote AI/ML job opportunities in EU countries...")
    
    for query in search_queries:
        print(f"\nSearching for: {query}")
        
        cmd = f".venv/bin/python scripts/tools/agent_search.py -m \"{query}\" --live --max-results 5"
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                try:
                    data = json.loads(result.stdout)
                    all_results.append({
                        'query': query,
                        'search_results': data
                    })
                    print(f"Found {len(data.get('results', []))} results")
                except json.JSONDecodeError:
                    print(f"Failed to parse JSON for query: {query}")
            else:
                print(f"Error running search for {query}: {result.stderr}")
        except subprocess.TimeoutExpired:
            print(f"Timeout searching for query: {query}")
        except Exception as e:
            print(f"Error running agent search for {query}: {e}")
        
        time.sleep(3)  # Throttle requests
    
    return all_results

def search_company_positions():
    # Companies known to hire ML Engineers with focus on target domains
    companies = [
        "Siemens Healthineers",
        "GE Healthcare",
        "Philips Healthcare",
        "Medtronic",
        "Stryker",
        "Boston Scientific",
        "Johnson & Johnson",
        "Novartis",
        "Roche Diagnostics",
        "F. Hoffmann-La Roche",
        "ABB",
        "Ericsson",
        "Nokia",
        "Samsung Electronics",
        "Intel",
        "Honeywell",
        "Caterpillar",
        "Siemens",
        "Bosch",
        "Continental AG",
        "Volkswagen Group"
    ]
    
    results = []
    
    print("\nSearching for ML engineering positions at target companies...")
    
    for company in companies:
        query = f"{company} machine learning engineer computer vision sensor data medical imaging"
        print(f"\nSearching for: {company}")
        
        cmd = f".venv/bin/python scripts/tools/agent_search.py -m \"{query}\" --live --max-results 3"
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                try:
                    data = json.loads(result.stdout)
                    results.append({
                        'company': company,
                        'search_results': data
                    })
                    print(f"Found {len(data.get('results', []))} results for {company}")
                except json.JSONDecodeError:
                    print(f"Failed to parse JSON for company: {company}")
            else:
                print(f"Error running search for {company}: {result.stderr}")
        except subprocess.TimeoutExpired:
            print(f"Timeout searching for company: {company}")
        except Exception as e:
            print(f"Error running agent search for {company}: {e}")
        
        time.sleep(3)  # Throttle requests
    
    return results

if __name__ == "__main__":
    # Run searches
    job_results = search_remote_ai_jobs()
    company_results = search_company_positions()
    
    # Output results summary
    print("\n=== SEARCH SUMMARY ===")
    print(f"Job opportunity searches: {len(job_results)}")
    print(f"Company position searches: {len(company_results)}")
    
    total_results = sum(len(r['search_results'].get('results', [])) for r in job_results)
    print(f"Total job results: {total_results}")
    
    # Show first few results with snippet
    print("\n=== JOB OPPORTUNITIES ===")
    for idx, result in enumerate(job_results[:3]):  # Display first 3 searches
        print(f"\nQuery: {result['query']}")
        results = result['search_results'].get('results', [])
        for res in results[:2]:  # Show first 2 results per query
            print(f"  - {res.get('title', 'No title')}: {res.get('href', 'No URL')}")
    
    print("\n=== COMPANY POSITIONS ===")
    for idx, result in enumerate(company_results[:5]):  # Display first 5 companies
        print(f"\nCompany: {result['company']}")
        results = result['search_results'].get('results', [])
        for res in results[:1]:  # Show first result per company
            print(f"  - {res.get('title', 'No title')}: {res.get('href', 'No URL')}")
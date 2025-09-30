"""
    Founders Finder
    ----------------
    1) Wikipedia scraper via Wikidata (P112 "founder" Wikidata property using SPARQL queries)
    2) Wikipedia summary extractor (using MediaWiki API)
    3) OpenAI API Fallback
    ----------------
    Requirements:
        pip install
        - requests
        - beautifulsoup4
"""

import re
import time
import json
import requests
from bs4 import BeautifulSoup

USER_AGENT = "FounderScraper/1.0"
DELAY = 0.5 #Delay beetween http requests to be polite 

def get_wikidata_founder(company_name):
    """
    Search Wikidata for company and get founders (P112 property).
    Uses fuzzy search to handle variations in company names.
    """
    # Search for entities matching the company name
    try:
        search_url = "https://www.wikidata.org/w/api.php"
        params = {
            "action": "wbsearchentities",
            "search": company_name,
            "language": "en",
            "format": "json",
            "limit": 3  #  Top 3 results
        }
        
        response = requests.get(
            search_url,
            headers={"User-Agent": USER_AGENT},
            params=params,
            timeout=10
        )
        time.sleep(DELAY)
        
        if response.status_code != 200:
            return []
        
        results = response.json().get('search', [])
        
        for result in results:
            entity_id = result.get('id')
            if entity_id:
                founders = get_founders_by_entity_id(entity_id)
                if founders:
                    return founders
    except Exception as e:
        print(f"   ⚠ Wikidata error: {e}")
    return []

def get_founders_by_entity_id(entity_id):
    """
    Get founders for a specific Wikidata entity ID.
    """
    try:
        url = f"https://www.wikidata.org/wiki/Special:EntityData/{entity_id}.json"
        response = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=10
        )
        time.sleep(DELAY)
        
        if response.status_code != 200:
            return []
        
        data = response.json()
        entity_data = data.get('entities', {}).get(entity_id, {})
        claims = entity_data.get('claims', {})
        
        # P112 is the "founded by" property
        founder_claims = claims.get('P112', [])
        
        if not founder_claims:
            return []
        
        # Extract founder names
        founders = []
        for claim in founder_claims:
            try:
                founder_id = claim['mainsnak']['datavalue']['value']['id']
                # Get the founder's label
                founder_url = f"https://www.wikidata.org/wiki/Special:EntityData/{founder_id}.json"
                founder_response = requests.get(founder_url, headers={"User-Agent": USER_AGENT}, timeout=10)
                time.sleep(DELAY)
                
                if founder_response.status_code == 200:
                    founder_data = founder_response.json()
                    founder_entity = founder_data.get('entities', {}).get(founder_id, {})
                    founder_label = founder_entity.get('labels', {}).get('en', {}).get('value', '')
                    if founder_label:
                        founders.append(founder_label)
            except:
                continue
        
        return founders
    except:
        return []
    
def get_founders_wikipedia_summary(company_name):
    """
        Use MediaWiki API to get the summary of the Wikipedia page for the company, then
        return regex_extract_founders() to extract founder names via regex patterns.
    """

    #Step 1: Get the Wikipedia page
    try:
        response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "opensearch", "search": company_name, "limit": 1, "format": "json"},
            headers={"User-Agent": USER_AGENT},
            timeout=10
        )
        time.sleep(DELAY)
        
        if response.status_code != 200:
            return []

        results = response.json()
        if not results or len(results) < 2 or not results[1]:
            return []
        
        page_title = results[1][0]
        
    except:
        return []  

    #Step 2: Get the summary of the page
    try:
        response = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{page_title.replace(' ', '_')}",
            headers={"User-Agent": USER_AGENT},
            timeout=10
        )
        time.sleep(DELAY)
        
        if response.status_code != 200:
            return []
        
        summary = response.json().get("extract", "")
        
    except:
        return [] #return empty if any error occurs
    
    # Step 3: Extract founder names using patterns
    return regex_extract_founders(summary)                                                         

def get_founders_from_website(url):
    """
    Try to scrape founder info from the company website.
    Essentially same as get_wikipedia_summary, uses regex_extract_founders() to extract names.
    """
    if not url:
        return []
    
    # Add https:// if missing
    if not url.startswith("http"):
        url = "https://" + url
    
    base_url = url.rstrip('/')
    paths = ["", "/about", "/about-us", "/team", "/company"]
    
    for path in paths:
        try:
            response = requests.get(
                base_url + path,
                headers={"User-Agent": USER_AGENT},
                timeout=10,
                allow_redirects=True
            )
            time.sleep(DELAY)
            
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                text = soup.get_text(separator=' ', strip=True)
                founders = regex_extract_founders(text)
                if founders:
                    return founders
        except:
            continue
    
    return []

def regex_extract_founders(text):
    """
    Use regex patterns to extract founder names from text.
    """
    patterns = [
        r"founded by ([A-Z][a-z]+(?: [A-Z][a-z]+)*(?:(?:,| and) [A-Z][a-z]+(?: [A-Z][a-z]+)*)*)",
        r"co-?founded by ([A-Z][a-z]+(?: [A-Z][a-z]+)*(?:(?:,| and) [A-Z][a-z]+(?: [A-Z][a-z]+)*)*)",
    ]

    founders = set()
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            for name in re.split(r',|and|&', match):
                name = name.strip()
                if name:
                    founders.add(name)
    return list(founders)

def find_founders(company_name, url=None, use_ai=False):
    """Try each method until we find founders else return empty list."""
    
    print(f"🔍 {company_name}")
    
    # Method 1: Wikidata
    founders = get_wikidata_founder(company_name)
    if founders:
        print("Found via Wikidata")
        return founders
    
    # Method 2: Wikipedia Summary
    founders = get_founders_wikipedia_summary (company_name)
    if founders:
        print("Found via Wikipedia Summary")
        return founders
    
    # Method 3: Company website
    if url:
        founders = get_founders_from_website(url)
        if founders:
            print("Found via Company Website")
            return founders

    print("Not found")
    return []

def parse_companies_file():
    """
    Read companies.txt and extract company names and URLs
    Format: Company_name (url)
    """
    companies = []
    try:
        with open("companies.txt", 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                
                # Check for URL in parentheses
                match = re.match(r'^(.+?)\s*\((.+?)\)\s*$', line)
                company_name = match.group(1).strip()
                url = match.group(2).strip()
                companies.append((company_name, url))
    except FileNotFoundError:
        print("companies.txt file not found.")
        return []
    
    return companies

def main():
    companies = parse_companies_file()
    if not companies:
        return

    results = {}
    for company_name, url in companies:
        founders = find_founders(company_name, url)
        results[company_name] = founders

    #Save in json
    with open("founders.json", 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
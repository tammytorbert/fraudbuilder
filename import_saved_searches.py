#!/usr/bin/env python3
"""
Import Saved Searches for Banking Fraud Detection
Imports the corrected saved searches with KQL queries into Kibana using individual API calls.
"""

import os
import json
import requests

def main():
    print("📊 Importing Banking Fraud Detection Saved Searches")
    print("=" * 55)
    
    # Get Kibana connection details
    kibana_host = os.getenv('KIBANA_HOST')
    kibana_port = os.getenv('KIBANA_PORT', '443')
    kibana_scheme = os.getenv('KIBANA_SCHEME', 'https')
    kibana_username = os.getenv('KIBANA_USERNAME')
    kibana_password = os.getenv('KIBANA_PASSWORD')
    
    if not all([kibana_host, kibana_username, kibana_password]):
        print("❌ Missing Kibana connection details in environment variables")
        return False
    
    kibana_url = f"{kibana_scheme}://{kibana_host}:{kibana_port}"
    print(f"Connecting to Kibana at {kibana_url}")
    
    # Setup session
    session = requests.Session()
    session.auth = (kibana_username, kibana_password)
    session.headers.update({
        'Content-Type': 'application/json',
        'kbn-xsrf': 'true'
    })
    
    # Load saved searches
    try:
        with open('saved_searches/fraud_investigation_searches.json', 'r') as f:
            saved_searches = json.load(f)
    except FileNotFoundError:
        print("❌ Saved searches file not found")
        return False
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in saved searches file: {e}")
        return False
    
    print(f"📋 Found {len(saved_searches['objects'])} saved searches to import")
    
    # Import each saved search individually
    success_count = 0
    total_count = len(saved_searches['objects'])
    
    for search_obj in saved_searches['objects']:
        search_id = search_obj['id']
        search_title = search_obj['attributes']['title']
        
        try:
            # Create or update the saved search using PUT
            response = session.put(
                f"{kibana_url}/api/saved_objects/search/{search_id}",
                json={'attributes': search_obj['attributes']}
            )
            
            if response.status_code in [200, 201]:
                print(f"✅ Imported: {search_title}")
                success_count += 1
            else:
                print(f"❌ Failed to import {search_title}: {response.status_code}")
                try:
                    error_detail = response.json()
                    print(f"   Error: {error_detail.get('message', 'Unknown error')}")
                except:
                    print(f"   Response: {response.text[:100]}")
                
        except Exception as e:
            print(f"❌ Error importing {search_title}: {e}")
    
    print("\n" + "=" * 55)
    print(f"📊 Import Summary: {success_count}/{total_count} saved searches imported")
    
    if success_count == total_count:
        print("✅ All saved searches imported successfully!")
        print("\n🔍 Available Saved Searches:")
        for search_obj in saved_searches['objects']:
            title = search_obj['attributes']['title']
            desc = search_obj['attributes']['description']
            print(f"   • {title}: {desc}")
        
        print(f"\n🌐 Access them in Kibana: {kibana_url}/app/discover")
        print("💡 The searches now use proper KQL format and should work correctly!")
        return True
    elif success_count > 0:
        print("⚠️ Some saved searches imported successfully")
        print("\n🔍 Successfully Imported Saved Searches:")
        for search_obj in saved_searches['objects']:
            title = search_obj['attributes']['title']
            print(f"   • {title}")
        
        print(f"\n🌐 Access them in Kibana: {kibana_url}/app/discover")
        print("💡 The imported searches now use proper KQL format!")
        return True
    else:
        print("❌ No saved searches were imported successfully")
        return False

if __name__ == "__main__":
    main()
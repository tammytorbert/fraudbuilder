#!/usr/bin/env python3
"""
Kibana Setup Script for Banking Fraud Detection
Sets up index patterns and imports dashboards
"""

import os
import json
import requests
import sys
from urllib.parse import urljoin

class KibanaSetup:
    def __init__(self):
        # Get Kibana connection details from environment
        self.kibana_host = os.getenv('KIBANA_HOST')
        self.kibana_port = os.getenv('KIBANA_PORT', '443')
        self.kibana_scheme = os.getenv('KIBANA_SCHEME', 'https')
        self.kibana_username = os.getenv('KIBANA_USERNAME')
        self.kibana_password = os.getenv('KIBANA_PASSWORD')
        
        if not all([self.kibana_host, self.kibana_username, self.kibana_password]):
            print("Error: Missing Kibana environment variables")
            print("Required: KIBANA_HOST, KIBANA_USERNAME, KIBANA_PASSWORD")
            sys.exit(1)
        
        self.kibana_url = f"{self.kibana_scheme}://{self.kibana_host}:{self.kibana_port}"
        self.session = requests.Session()
        self.session.auth = (self.kibana_username, self.kibana_password)
        self.session.headers.update({
            'Content-Type': 'application/json',
            'kbn-xsrf': 'true'
        })
        
        print(f"Connecting to Kibana at {self.kibana_url}")

    def create_index_pattern(self):
        """Create the banking-transactions index pattern"""
        print("Creating index pattern for banking-transactions...")
        
        index_pattern = {
            "attributes": {
                "title": "banking-transactions*",
                "timeFieldName": "@timestamp",
                "fields": json.dumps([
                    {"name": "@timestamp", "type": "date", "searchable": True, "aggregatable": True},
                    {"name": "banking.is_fraud", "type": "boolean", "searchable": True, "aggregatable": True},
                    {"name": "banking.amount", "type": "number", "searchable": True, "aggregatable": True},
                    {"name": "banking.transaction_type", "type": "string", "searchable": True, "aggregatable": True},
                    {"name": "banking.customer_name", "type": "string", "searchable": True, "aggregatable": True},
                    {"name": "banking.account_number", "type": "string", "searchable": True, "aggregatable": True},
                    {"name": "banking.fraud_indicators", "type": "string", "searchable": True, "aggregatable": True},
                    {"name": "source.geo.location", "type": "geo_point", "searchable": True, "aggregatable": True},
                    {"name": "location.city", "type": "string", "searchable": True, "aggregatable": True},
                    {"name": "location.state", "type": "string", "searchable": True, "aggregatable": True},
                    {"name": "event.risk_score", "type": "number", "searchable": True, "aggregatable": True}
                ])
            }
        }
        
        try:
            # Check if index pattern already exists
            response = self.session.get(
                urljoin(self.kibana_url, "/api/saved_objects/index-pattern/banking-transactions")
            )
            
            if response.status_code == 200:
                print("Index pattern already exists, updating...")
                # Update existing
                response = self.session.put(
                    urljoin(self.kibana_url, "/api/saved_objects/index-pattern/banking-transactions"),
                    json=index_pattern
                )
            else:
                print("Creating new index pattern...")
                # Create new
                response = self.session.post(
                    urljoin(self.kibana_url, "/api/saved_objects/index-pattern/banking-transactions"),
                    json=index_pattern
                )
            
            if response.status_code in [200, 201]:
                print("✅ Index pattern created/updated successfully")
                return True
            else:
                print(f"❌ Failed to create index pattern: {response.status_code}")
                print(f"Response: {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Error creating index pattern: {e}")
            return False

    def import_dashboard(self):
        """Import the banking fraud dashboard"""
        print("Importing banking fraud dashboard...")
        
        try:
            # Read dashboard file
            with open('dashboards/banking_fraud_overview.json', 'r') as f:
                dashboard_data = json.load(f)
            
            # Import using the saved objects API
            response = self.session.post(
                urljoin(self.kibana_url, "/api/saved_objects/_import"),
                files={'file': ('dashboard.ndjson', json.dumps(dashboard_data), 'application/json')},
                headers={'kbn-xsrf': 'true'}  # Remove Content-Type for file upload
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get('success'):
                    print("✅ Dashboard imported successfully")
                    return True
                else:
                    print(f"❌ Dashboard import failed: {result}")
                    return False
            else:
                print(f"❌ Failed to import dashboard: {response.status_code}")
                print(f"Response: {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Error importing dashboard: {e}")
            return False

    def verify_setup(self):
        """Verify that everything is set up correctly"""
        print("Verifying Kibana setup...")
        
        try:
            # Check if index pattern exists and has data
            response = self.session.get(
                urljoin(self.kibana_url, "/api/saved_objects/index-pattern/banking-transactions")
            )
            
            if response.status_code == 200:
                print("✅ Index pattern exists")
                
                # Test a simple search
                search_response = self.session.post(
                    urljoin(self.kibana_url, "/api/console/proxy?path=banking-transactions/_search&method=POST"),
                    json={"size": 1}
                )
                
                if search_response.status_code == 200:
                    data = search_response.json()
                    total_docs = data.get('hits', {}).get('total', {}).get('value', 0)
                    print(f"✅ Index has {total_docs:,} documents")
                    return True
                else:
                    print("❌ Cannot search index")
                    return False
            else:
                print("❌ Index pattern not found")
                return False
                
        except Exception as e:
            print(f"❌ Error verifying setup: {e}")
            return False

    def run(self):
        """Run the complete Kibana setup"""
        print("=== Kibana Setup for Banking Fraud Detection ===")
        
        success = True
        
        # Create index pattern
        if not self.create_index_pattern():
            success = False
        
        # Import dashboard
        if not self.import_dashboard():
            success = False
        
        # Verify setup
        if not self.verify_setup():
            success = False
        
        if success:
            print("\n🎉 Kibana setup completed successfully!")
            print(f"📊 Access your dashboard at: {self.kibana_url}/app/dashboards")
            print("🔍 Index pattern: banking-transactions*")
        else:
            print("\n❌ Kibana setup encountered errors")
            sys.exit(1)

def main():
    setup = KibanaSetup()
    setup.run()

if __name__ == "__main__":
    main()
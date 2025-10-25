#!/usr/bin/env python3
"""
Elasticsearch Setup Script for Fraud Detection System
Deploys index templates, detection rules, ML jobs, dashboards, and saved searches
"""

import json
import os
import sys
import yaml
import requests
import re
from pathlib import Path
from elasticsearch import Elasticsearch
from elasticsearch.exceptions import RequestError, ConnectionError
import time

class ElasticsearchSetup:
    def __init__(self, config_path="config.yaml"):
        """Initialize with configuration"""
        self.config = self.load_config(config_path)
        self.es_config = self.config.get('elasticsearch', {})
        self.kibana_config = self.config.get('kibana', {})
        
        # Resolve environment variables in config
        self.es_config = self._resolve_env_vars(self.es_config)
        self.kibana_config = self._resolve_env_vars(self.kibana_config)
        
        # Build Elasticsearch connection URL
        es_host = self.es_config.get('host', 'localhost')
        es_port = self.es_config.get('port', '9200')
        es_scheme = self.es_config.get('scheme', 'http')
        es_url = f"{es_scheme}://{es_host}:{es_port}"
        
        # Initialize Elasticsearch client
        es_kwargs = {
            'hosts': [es_url],
            'request_timeout': 30
        }
        
        # Authentication setup
        if self.es_config.get('api_key'):
            es_kwargs['api_key'] = self.es_config['api_key']
        elif self.es_config.get('username') and self.es_config.get('password'):
            es_kwargs['basic_auth'] = (
                self.es_config['username'],
                self.es_config['password']
            )
        
        # SSL/TLS setup
        if self.es_config.get('ca_certs'):
            es_kwargs['ca_certs'] = self.es_config['ca_certs']
        
        verify_certs = self.es_config.get('verify_certs', 'true')
        es_kwargs['verify_certs'] = verify_certs.lower() == 'true' if isinstance(verify_certs, str) else verify_certs
        
        self.es = Elasticsearch(**es_kwargs)
        
        # Kibana configuration
        kibana_host = self.kibana_config.get('host', 'localhost')
        kibana_port = self.kibana_config.get('port', '5601')
        kibana_scheme = self.kibana_config.get('scheme', 'http')
        
        # Check if host already includes scheme (full URL)
        if kibana_host.startswith(('http://', 'https://')):
            self.kibana_host = kibana_host
        else:
            self.kibana_host = f"{kibana_scheme}://{kibana_host}:{kibana_port}"
        
        self.kibana_auth = (
            self.kibana_config.get('username'),
            self.kibana_config.get('password')
        ) if self.kibana_config.get('username') and self.kibana_config.get('password') else None
    
    def _resolve_env_vars(self, config_dict):
        """Resolve environment variables in config values"""
        if not isinstance(config_dict, dict):
            return config_dict
            
        resolved = {}
        for key, value in config_dict.items():
            if isinstance(value, str):
                # Pattern: ${VAR_NAME:default_value}
                pattern = r'\$\{([^:}]+):([^}]*)\}'
                match = re.search(pattern, value)
                if match:
                    env_var, default_val = match.groups()
                    resolved[key] = os.getenv(env_var, default_val)
                else:
                    resolved[key] = value
            elif isinstance(value, dict):
                resolved[key] = self._resolve_env_vars(value)
            else:
                resolved[key] = value
        return resolved
    
    def load_config(self, config_path):
        """Load configuration from YAML file"""
        try:
            with open(config_path, 'r') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            print(f"Configuration file {config_path} not found!")
            sys.exit(1)
    
    def check_elasticsearch_connection(self):
        """Check if Elasticsearch is accessible"""
        try:
            info = self.es.info()
            print(f"✓ Connected to Elasticsearch {info['version']['number']}")
            return True
        except ConnectionError:
            print("✗ Failed to connect to Elasticsearch")
            return False
    
    def setup_index_template(self):
        """Deploy index template"""
        print("\n📋 Setting up index template...")
        
        template_path = Path("elasticsearch/index_template.json")
        if not template_path.exists():
            print(f"✗ Template file not found: {template_path}")
            return False
        
        try:
            with open(template_path, 'r') as f:
                template = json.load(f)
            
            # Deploy template
            self.es.indices.put_index_template(
                name="banking-transactions-template",
                **template
            )
            print("✓ Index template deployed successfully")
            return True
            
        except Exception as e:
            print(f"✗ Failed to deploy index template: {e}")
            return False
    
    def setup_detection_rules(self):
        """Deploy detection rules to Elasticsearch Security"""
        print("\n🔍 Setting up detection rules...")
        
        rules_dir = Path("detection_rules")
        if not rules_dir.exists():
            print(f"✗ Detection rules directory not found: {rules_dir}")
            return False
        
        success_count = 0
        total_count = 0
        
        for rule_file in rules_dir.glob("*.json"):
            total_count += 1
            try:
                with open(rule_file, 'r') as f:
                    rule_data = json.load(f)
                
                # Extract rule content if it's wrapped in a "rule" object
                rule = rule_data.get('rule', rule_data)
                rule_id = rule.get('rule_id')
                
                # Check if rule already exists
                check_url = f"{self.kibana_host}/api/detection_engine/rules?rule_id={rule_id}"
                check_response = requests.get(
                    check_url,
                    headers={'kbn-xsrf': 'true'},
                    auth=self.kibana_auth,
                    timeout=30
                )
                
                if check_response.status_code == 200 and check_response.json():
                    print(f"⚠ Detection rule already exists: {rule_id}")
                    success_count += 1
                    continue
                
                # Deploy rule via Kibana API
                url = f"{self.kibana_host}/api/detection_engine/rules"
                headers = {
                    'Content-Type': 'application/json',
                    'kbn-xsrf': 'true'
                }
                
                response = requests.post(
                    url,
                    json=rule,
                    headers=headers,
                    auth=self.kibana_auth,
                    timeout=30
                )
                
                if response.status_code in [200, 201]:
                    print(f"✓ Deployed rule: {rule_file.name}")
                    success_count += 1
                else:
                    print(f"✗ Failed to deploy rule {rule_file.name}: {response.status_code}")
                    print(f"   Response: {response.text[:500]}")  # Show first 500 chars of error
                    
            except Exception as e:
                print(f"✗ Error deploying rule {rule_file.name}: {e}")
        
        print(f"📊 Detection rules: {success_count}/{total_count} deployed successfully")
        return success_count > 0
    
    def setup_ml_jobs(self):
        """Deploy machine learning jobs"""
        print("\n🤖 Setting up ML jobs...")
        
        ml_dir = Path("ml_jobs")
        if not ml_dir.exists():
            print(f"✗ ML jobs directory not found: {ml_dir}")
            return False
        
        success_count = 0
        total_count = 0
        
        for job_file in ml_dir.glob("*.json"):
            total_count += 1
            try:
                with open(job_file, 'r') as f:
                    job_config = json.load(f)
                
                job_id = job_config.get('job_id')
                if not job_id:
                    print(f"✗ No job_id found in {job_file.name}")
                    continue

                # Remove job_id from config to avoid duplication
                job_config_copy = job_config.copy()
                job_config_copy.pop('job_id', None)

                # Check if job already exists
                job_exists = False
                try:
                    self.es.ml.get_jobs(job_id=job_id)
                    job_exists = True
                    print(f"⚠ ML job already exists: {job_id}")
                except:
                    pass
                
                # Create ML job if it doesn't exist
                if not job_exists:
                    self.es.ml.put_job(job_id=job_id, **job_config_copy)
                    print(f"✓ Created ML job: {job_id}")
                
                # Handle datafeed if configured
                if 'datafeed_config' in job_config:
                    datafeed_config = job_config['datafeed_config'].copy()
                    datafeed_id = datafeed_config.get('datafeed_id', f"datafeed-{job_id}")
                    datafeed_config['job_id'] = job_id
                    
                    # Remove datafeed_id from config to avoid duplication
                    datafeed_config.pop('datafeed_id', None)
                    
                    # Check if datafeed already exists
                    datafeed_exists = False
                    try:
                        self.es.ml.get_datafeeds(datafeed_id=datafeed_id)
                        datafeed_exists = True
                        print(f"⚠ Datafeed already exists: {datafeed_id}")
                    except:
                        pass
                    
                    # Create datafeed if it doesn't exist
                    if not datafeed_exists:
                        self.es.ml.put_datafeed(
                            datafeed_id=datafeed_id,
                            **datafeed_config
                        )
                        print(f"✓ Created datafeed: {datafeed_id}")
                
                success_count += 1
                
            except Exception as e:
                print(f"✗ Error processing ML job {job_file.name}: {e}")
        
        print(f"📊 ML jobs: {success_count}/{total_count} deployed successfully")
        return success_count > 0
    
    def setup_dashboards(self):
        """Deploy Kibana dashboards"""
        print("\n📊 Setting up dashboards...")
        
        dashboards_dir = Path("dashboards")
        if not dashboards_dir.exists():
            print(f"✗ Dashboards directory not found: {dashboards_dir}")
            return False
        
        success_count = 0
        total_count = 0
        
        for dashboard_file in dashboards_dir.glob("*.json"):
            total_count += 1
            try:
                with open(dashboard_file, 'r') as f:
                    dashboard = json.load(f)
                
                # Import dashboard via Kibana API
                url = f"{self.kibana_host}/api/saved_objects/_import"
                headers = {'kbn-xsrf': 'true'}
                
                # Convert to NDJSON format (each object on a separate line)
                ndjson_content = ""
                if 'objects' in dashboard:
                    for obj in dashboard['objects']:
                        ndjson_content += json.dumps(obj) + "\n"
                else:
                    ndjson_content = json.dumps(dashboard) + "\n"
                
                # Create proper file upload with correct content type
                files = {
                    'file': (
                        'dashboard.ndjson',
                        ndjson_content
                    )
                }
                
                response = requests.post(
                    url,
                    files=files,
                    headers=headers,
                    auth=self.kibana_auth,
                    timeout=30
                )
                
                if response.status_code == 200:
                    print(f"✓ Imported dashboard: {dashboard_file.name}")
                    success_count += 1
                else:
                    print(f"✗ Failed to import dashboard {dashboard_file.name}: {response.status_code}")
                    print(f"   Response: {response.text[:500]}")  # Show first 500 chars of error
                    
            except Exception as e:
                print(f"✗ Error importing dashboard {dashboard_file.name}: {e}")
        
        print(f"📊 Dashboards: {success_count}/{total_count} imported successfully")
        return success_count > 0
    
    def setup_saved_searches(self):
        """Deploy saved searches"""
        print("\n🔍 Setting up saved searches...")
        
        searches_dir = Path("saved_searches")
        if not searches_dir.exists():
            print(f"✗ Saved searches directory not found: {searches_dir}")
            return False
        
        success_count = 0
        total_count = 0
        
        for search_file in searches_dir.glob("*.json"):
            total_count += 1
            try:
                with open(search_file, 'r') as f:
                    searches = json.load(f)
                
                # Import saved searches via Kibana API
                url = f"{self.kibana_host}/api/saved_objects/_import"
                headers = {'kbn-xsrf': 'true'}
                
                # Convert to NDJSON format (each object on a separate line)
                ndjson_content = ""
                if 'objects' in searches:
                    for obj in searches['objects']:
                        ndjson_content += json.dumps(obj) + "\n"
                else:
                    ndjson_content = json.dumps(searches) + "\n"
                
                # Create proper file upload with correct content type
                files = {
                    'file': (
                        'searches.ndjson',
                        ndjson_content
                    )
                }
                
                response = requests.post(
                    url,
                    files=files,
                    headers=headers,
                    auth=self.kibana_auth,
                    timeout=30
                )
                
                if response.status_code == 200:
                    print(f"✓ Imported saved searches: {search_file.name}")
                    success_count += 1
                else:
                    print(f"✗ Failed to import saved searches {search_file.name}: {response.status_code}")
                    print(f"   Response: {response.text[:500]}")  # Show first 500 chars of error
                    
            except Exception as e:
                print(f"✗ Error importing saved searches {search_file.name}: {e}")
        
        print(f"📊 Saved searches: {success_count}/{total_count} imported successfully")
        return success_count > 0
    
    def verify_setup(self):
        """Verify the setup is working"""
        print("\n✅ Verifying setup...")
        
        try:
            # Check if index template exists
            templates = self.es.indices.get_index_template(name="banking-transactions-template")
            if templates:
                print("✓ Index template is active")
            
            # Check ML jobs
            try:
                jobs = self.es.ml.get_jobs()
                job_count = len(jobs.get('jobs', []))
                print(f"✓ {job_count} ML jobs available")
            except:
                print("⚠ ML jobs check failed (ML might not be available)")
            
            return True
            
        except Exception as e:
            print(f"✗ Verification failed: {e}")
            return False
    
    def run_full_setup(self):
        """Run complete setup process"""
        print("🚀 Starting Elasticsearch Fraud Detection Setup")
        print("=" * 50)
        
        # Check connection
        if not self.check_elasticsearch_connection():
            print("\n❌ Setup failed: Cannot connect to Elasticsearch")
            return False
        
        # Setup components
        results = []
        results.append(self.setup_index_template())
        results.append(self.setup_ml_jobs())
        results.append(self.setup_detection_rules())
        results.append(self.setup_dashboards())
        results.append(self.setup_saved_searches())
        
        # Verify setup
        verification_result = self.verify_setup()
        
        # Summary
        print("\n" + "=" * 50)
        print("📋 Setup Summary:")
        print(f"   Index Template: {'✓' if results[0] else '✗'}")
        print(f"   ML Jobs: {'✓' if results[1] else '✗'}")
        print(f"   Detection Rules: {'✓' if results[2] else '✗'}")
        print(f"   Dashboards: {'✓' if results[3] else '✗'}")
        print(f"   Saved Searches: {'✓' if results[4] else '✗'}")
        print(f"   Verification: {'✓' if verification_result else '✗'}")
        
        success_count = sum(results)
        total_count = len(results)
        
        if success_count == total_count and verification_result:
            print("\n🎉 Setup completed successfully!")
            print("\nNext steps:")
            print("1. Run: python fraud_generator.py")
            print("2. Run: python elasticsearch_loader.py")
            print("3. Open Kibana to view dashboards and start fraud detection")
            return True
        else:
            print(f"\n⚠ Setup completed with issues ({success_count}/{total_count} components)")
            return False

def main():
    """Main function"""
    if len(sys.argv) > 1:
        config_path = sys.argv[1]
    else:
        config_path = "config.yaml"
    
    setup = ElasticsearchSetup(config_path)
    success = setup.run_full_setup()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
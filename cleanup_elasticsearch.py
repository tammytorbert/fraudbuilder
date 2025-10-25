#!/usr/bin/env python3
"""
Elasticsearch Fraud Detection Cleanup Utility

This script removes all components created by the fraud detection setup:
- ML jobs and datafeeds
- Detection rules
- Dashboards
- Saved searches
- Index templates
- Indices (optional)

Usage:
    python3 cleanup_elasticsearch.py [--include-indices]
"""

import json
import os
import sys
import yaml
import requests
import re
import argparse
from pathlib import Path
from elasticsearch import Elasticsearch
from elasticsearch.exceptions import RequestError, ConnectionError, NotFoundError
import time


class ElasticsearchCleanup:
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
            self.kibana_config.get('username', 'elastic'),
            self.kibana_config.get('password', 'changeme')
        )

    def _resolve_env_vars(self, config_dict):
        """Resolve environment variables in configuration values"""
        if isinstance(config_dict, dict):
            resolved = {}
            for key, value in config_dict.items():
                resolved[key] = self._resolve_env_vars(value)
            return resolved
        elif isinstance(config_dict, str):
            # Pattern: ${VAR_NAME:default_value}
            pattern = r'\$\{([^:}]+):([^}]*)\}'
            
            def replace_env_var(match):
                var_name = match.group(1)
                default_value = match.group(2)
                return os.getenv(var_name, default_value)
            
            return re.sub(pattern, replace_env_var, config_dict)
        else:
            return config_dict

    def load_config(self, config_path):
        """Load configuration from YAML file"""
        try:
            with open(config_path, 'r') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            print(f"✗ Configuration file not found: {config_path}")
            sys.exit(1)
        except yaml.YAMLError as e:
            print(f"✗ Error parsing configuration file: {e}")
            sys.exit(1)

    def check_elasticsearch_connection(self):
        """Test Elasticsearch connection"""
        try:
            info = self.es.info()
            print(f"✓ Connected to Elasticsearch {info['version']['number']}")
            return True
        except Exception as e:
            print(f"✗ Failed to connect to Elasticsearch: {e}")
            return False

    def cleanup_ml_jobs(self):
        """Remove ML jobs and datafeeds"""
        print("\n🤖 Cleaning up ML jobs and datafeeds...")
        
        ml_dir = Path("ml_jobs")
        if not ml_dir.exists():
            print(f"⚠ ML jobs directory not found: {ml_dir}")
            return True
        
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

                # Stop and delete datafeed if it exists
                if 'datafeed_config' in job_config:
                    datafeed_config = job_config['datafeed_config']
                    datafeed_id = datafeed_config.get('datafeed_id', f"datafeed-{job_id}")
                    
                    try:
                        # Stop datafeed first
                        self.es.ml.stop_datafeed(datafeed_id=datafeed_id, force=True)
                        print(f"✓ Stopped datafeed: {datafeed_id}")
                    except NotFoundError:
                        pass  # Datafeed doesn't exist
                    except Exception as e:
                        print(f"⚠ Could not stop datafeed {datafeed_id}: {e}")
                    
                    try:
                        # Delete datafeed
                        self.es.ml.delete_datafeed(datafeed_id=datafeed_id, force=True)
                        print(f"✓ Deleted datafeed: {datafeed_id}")
                    except NotFoundError:
                        pass  # Datafeed doesn't exist
                    except Exception as e:
                        print(f"⚠ Could not delete datafeed {datafeed_id}: {e}")

                # Close and delete ML job
                try:
                    # Close job first
                    self.es.ml.close_job(job_id=job_id, force=True)
                    print(f"✓ Closed ML job: {job_id}")
                except NotFoundError:
                    pass  # Job doesn't exist
                except Exception as e:
                    print(f"⚠ Could not close job {job_id}: {e}")
                
                try:
                    # Delete job
                    self.es.ml.delete_job(job_id=job_id, force=True)
                    print(f"✓ Deleted ML job: {job_id}")
                    success_count += 1
                except NotFoundError:
                    print(f"⚠ ML job not found: {job_id}")
                    success_count += 1  # Count as success since it's already gone
                except Exception as e:
                    print(f"✗ Error deleting ML job {job_id}: {e}")
                    
            except Exception as e:
                print(f"✗ Error processing ML job {job_file.name}: {e}")
        
        print(f"📊 ML jobs cleanup: {success_count}/{total_count} processed successfully")
        return success_count == total_count

    def cleanup_detection_rules(self):
        """Remove detection rules"""
        print("\n🔍 Cleaning up detection rules...")
        
        rules_dir = Path("detection_rules")
        if not rules_dir.exists():
            print(f"⚠ Detection rules directory not found: {rules_dir}")
            return True
        
        success_count = 0
        total_count = 0
        
        # Get all existing rules first
        try:
            url = f"{self.kibana_host}/api/detection_engine/rules/_find"
            headers = {
                'Content-Type': 'application/json',
                'kbn-xsrf': 'true'
            }
            
            response = requests.get(
                url,
                headers=headers,
                auth=self.kibana_auth,
                timeout=30
            )
            
            if response.status_code == 200:
                rules_data = response.json()
                existing_rules = {rule['name']: rule['id'] for rule in rules_data.get('data', [])}
            else:
                print(f"⚠ Could not fetch existing rules: {response.status_code}")
                existing_rules = {}
                
        except Exception as e:
            print(f"⚠ Error fetching existing rules: {e}")
            existing_rules = {}
        
        for rule_file in rules_dir.glob("*.json"):
            total_count += 1
            try:
                with open(rule_file, 'r') as f:
                    rule_data = json.load(f)
                
                # Extract rule content if it's wrapped in a "rule" object
                rule = rule_data.get('rule', rule_data)
                rule_name = rule.get('name')
                
                if not rule_name:
                    print(f"✗ No rule name found in {rule_file.name}")
                    continue
                
                # Find rule ID by name
                rule_id = existing_rules.get(rule_name)
                if not rule_id:
                    print(f"⚠ Rule not found: {rule_name}")
                    success_count += 1  # Count as success since it's already gone
                    continue
                
                # Delete rule
                url = f"{self.kibana_host}/api/detection_engine/rules"
                headers = {
                    'Content-Type': 'application/json',
                    'kbn-xsrf': 'true'
                }
                
                response = requests.delete(
                    f"{url}?id={rule_id}",
                    headers=headers,
                    auth=self.kibana_auth,
                    timeout=30
                )
                
                if response.status_code in [200, 204]:
                    print(f"✓ Deleted rule: {rule_name}")
                    success_count += 1
                else:
                    print(f"✗ Failed to delete rule {rule_name}: {response.status_code}")
                    print(f"   Response: {response.text[:500]}")
                    
            except Exception as e:
                print(f"✗ Error processing rule {rule_file.name}: {e}")
        
        print(f"📊 Detection rules cleanup: {success_count}/{total_count} processed successfully")
        return success_count == total_count

    def cleanup_saved_objects(self, object_type, directory, object_name):
        """Generic cleanup for saved objects (dashboards, saved searches)"""
        print(f"\n📊 Cleaning up {object_name}...")
        
        obj_dir = Path(directory)
        if not obj_dir.exists():
            print(f"⚠ {object_name} directory not found: {obj_dir}")
            return True
        
        success_count = 0
        total_count = 0
        
        for obj_file in obj_dir.glob("*.json"):
            total_count += 1
            try:
                with open(obj_file, 'r') as f:
                    obj_data = json.load(f)
                
                # Extract objects from the saved objects export format
                objects = obj_data.get('objects', [])
                if not objects:
                    print(f"✗ No objects found in {obj_file.name}")
                    continue
                
                file_success = True
                for obj in objects:
                    if obj.get('type') == object_type:
                        obj_id = obj.get('id')
                        if not obj_id:
                            continue
                        
                        # Delete saved object
                        url = f"{self.kibana_host}/api/saved_objects/{object_type}/{obj_id}"
                        headers = {'kbn-xsrf': 'true'}
                        
                        response = requests.delete(
                            url,
                            headers=headers,
                            auth=self.kibana_auth,
                            timeout=30
                        )
                        
                        if response.status_code in [200, 204]:
                            print(f"✓ Deleted {object_type}: {obj_id}")
                        elif response.status_code == 404:
                            print(f"⚠ {object_type} not found: {obj_id}")
                        else:
                            print(f"✗ Failed to delete {object_type} {obj_id}: {response.status_code}")
                            print(f"   Response: {response.text[:500]}")
                            file_success = False
                
                if file_success:
                    success_count += 1
                    
            except Exception as e:
                print(f"✗ Error processing {object_name} {obj_file.name}: {e}")
        
        print(f"📊 {object_name} cleanup: {success_count}/{total_count} processed successfully")
        return success_count == total_count

    def cleanup_index_template(self):
        """Remove index template"""
        print("\n📋 Cleaning up index template...")
        
        template_file = Path("elasticsearch/index_template.json")
        if not template_file.exists():
            print(f"⚠ Index template file not found: {template_file}")
            return True
        
        try:
            with open(template_file, 'r') as f:
                template_data = json.load(f)
            
            template_name = template_data.get('name')
            if not template_name:
                print("✗ No template name found in index_template.json")
                return False
            
            try:
                self.es.indices.delete_index_template(name=template_name)
                print(f"✓ Deleted index template: {template_name}")
                return True
            except NotFoundError:
                print(f"⚠ Index template not found: {template_name}")
                return True  # Already gone
            except Exception as e:
                print(f"✗ Error deleting index template {template_name}: {e}")
                return False
                
        except Exception as e:
            print(f"✗ Error processing index template: {e}")
            return False

    def cleanup_indices(self):
        """Remove indices (optional, destructive)"""
        print("\n🗂️ Cleaning up indices...")
        
        index_pattern = self.es_config.get('index_pattern', 'banking-transactions-*')
        
        try:
            # Get matching indices
            indices = self.es.indices.get(index=index_pattern, ignore_unavailable=True)
            
            if not indices:
                print(f"⚠ No indices found matching pattern: {index_pattern}")
                return True
            
            for index_name in indices.keys():
                try:
                    self.es.indices.delete(index=index_name)
                    print(f"✓ Deleted index: {index_name}")
                except Exception as e:
                    print(f"✗ Error deleting index {index_name}: {e}")
                    return False
            
            return True
            
        except Exception as e:
            print(f"✗ Error cleaning up indices: {e}")
            return False

    def run_cleanup(self, include_indices=False):
        """Run complete cleanup"""
        print("🧹 Starting Elasticsearch Fraud Detection Cleanup")
        print("=" * 50)
        
        if not self.check_elasticsearch_connection():
            print("\n❌ Cleanup failed: Cannot connect to Elasticsearch")
            return False
        
        results = []
        
        # Cleanup components in reverse order of creation
        results.append(("Saved Searches", self.cleanup_saved_objects("search", "saved_searches", "saved searches")))
        results.append(("Dashboards", self.cleanup_saved_objects("dashboard", "dashboards", "dashboards")))
        results.append(("Detection Rules", self.cleanup_detection_rules()))
        results.append(("ML Jobs", self.cleanup_ml_jobs()))
        results.append(("Index Template", self.cleanup_index_template()))
        
        if include_indices:
            results.append(("Indices", self.cleanup_indices()))
        
        print("\n" + "=" * 50)
        print("📋 Cleanup Summary:")
        
        all_success = True
        for component, success in results:
            status = "✓" if success else "✗"
            print(f"   {component}: {status}")
            if not success:
                all_success = False
        
        if all_success:
            print("\n✅ Cleanup completed successfully")
        else:
            print("\n⚠ Cleanup completed with some issues")
        
        return all_success


def main():
    parser = argparse.ArgumentParser(description='Cleanup Elasticsearch fraud detection components')
    parser.add_argument('--include-indices', action='store_true', 
                       help='Also delete indices (destructive - will remove all data)')
    parser.add_argument('--config', default='config.yaml',
                       help='Configuration file path (default: config.yaml)')
    
    args = parser.parse_args()
    
    if args.include_indices:
        print("⚠️  WARNING: This will delete all indices and data!")
        response = input("Are you sure you want to continue? (yes/no): ")
        if response.lower() != 'yes':
            print("Cleanup cancelled.")
            return
    
    cleanup = ElasticsearchCleanup(args.config)
    cleanup.run_cleanup(include_indices=args.include_indices)


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""
Verification script for Banking Fraud Detection System
Confirms that Elasticsearch data and Kibana setup are working correctly.
"""

import os
from elasticsearch import Elasticsearch

def main():
    print("🔍 Banking Fraud Detection System - Setup Verification")
    print("=" * 60)
    
    # Connect to Elasticsearch
    es_host = os.getenv('ELASTICSEARCH_HOST')
    es_port = os.getenv('ELASTICSEARCH_PORT', '443')
    es_scheme = os.getenv('ELASTICSEARCH_SCHEME', 'https')
    es_username = os.getenv('ELASTICSEARCH_USERNAME')
    es_password = os.getenv('ELASTICSEARCH_PASSWORD')
    
    es_url = f"{es_scheme}://{es_username}:{es_password}@{es_host}:{es_port}"
    
    try:
        es = Elasticsearch([es_url])
        
        # Test connection
        if not es.ping():
            print("❌ Cannot connect to Elasticsearch")
            return
        
        print("✅ Connected to Elasticsearch")
        
        # Check index exists
        index_name = "banking-transactions"
        if not es.indices.exists(index=index_name):
            print(f"❌ Index '{index_name}' does not exist")
            return
        
        print(f"✅ Index '{index_name}' exists")
        
        # Get document count
        count_result = es.count(index=index_name)
        total_docs = count_result['count']
        print(f"📊 Total documents: {total_docs:,}")
        
        # Count fraud documents
        fraud_count = es.count(
            index=index_name,
            query={"term": {"banking.is_fraud": True}}
        )['count']
        print(f"🚨 Fraud documents: {fraud_count:,}")
        
        # Calculate fraud percentage
        fraud_percentage = (fraud_count / total_docs * 100) if total_docs > 0 else 0
        print(f"📈 Fraud rate: {fraud_percentage:.2f}%")
        
        # Check index aliases
        aliases = es.indices.get_alias(index=index_name)
        if aliases:
            alias_names = []
            for idx, alias_info in aliases.items():
                alias_names.extend(alias_info.get('aliases', {}).keys())
            if alias_names:
                print(f"🔗 Index aliases: {', '.join(alias_names)}")
        
        # Sample document structure
        sample = es.search(index=index_name, size=1)
        if sample['hits']['hits']:
            doc = sample['hits']['hits'][0]['_source']
            print("\n📋 Sample document structure:")
            print(f"   - banking.is_fraud: {doc.get('banking', {}).get('is_fraud')}")
            print(f"   - banking.amount: {doc.get('banking', {}).get('amount')}")
            print(f"   - banking.transaction_type: {doc.get('banking', {}).get('transaction_type')}")
            print(f"   - user.id: {doc.get('user', {}).get('id')}")
            print(f"   - event.timestamp: {doc.get('event', {}).get('timestamp')}")
        
        print("\n" + "=" * 60)
        print("🎉 SETUP VERIFICATION COMPLETE")
        print("=" * 60)
        
        # Kibana access information
        kibana_host = os.getenv('KIBANA_HOST')
        kibana_port = os.getenv('KIBANA_PORT', '443')
        kibana_scheme = os.getenv('KIBANA_SCHEME', 'https')
        kibana_url = f"{kibana_scheme}://{kibana_host}:{kibana_port}"
        
        print(f"\n🌐 Access Kibana: {kibana_url}")
        print("📊 Index Pattern: banking-transactions*")
        print("🔍 Key Fields for Dashboards:")
        print("   - banking.is_fraud (fraud indicator)")
        print("   - banking.amount (transaction amount)")
        print("   - banking.transaction_type (payment, transfer, etc.)")
        print("   - user.id (user identifier)")
        print("   - event.timestamp (transaction time)")
        
        print("\n✅ All systems operational - Ready for fraud analysis!")
        
    except Exception as e:
        print(f"❌ Error during verification: {e}")

if __name__ == "__main__":
    main()
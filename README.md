# Banking Fraud Detection Data Generator

A comprehensive application for generating realistic banking transaction data with embedded fraud patterns for testing Elastic Security fraud detection capabilities.

## Overview

This application generates:
- 1000 banking accounts with realistic customer profiles
- 6 months of transaction data (configurable)
- Normal banking activities (deposits, withdrawals, purchases, credits)
- Fraud patterns in 1-5% of accounts
- ECS-compliant data format for Elasticsearch
- Detection rules, ML jobs, dashboards, and saved searches

## Features

### Data Generation
- **Realistic Account Profiles**: Generated customer names, account numbers, and demographics
- **Normal Transaction Patterns**: Typical banking activities with realistic amounts and frequencies
- **Fraud Simulation**: Multiple fraud patterns including:
  - Rapid succession transactions
  - Unusual transaction amounts
  - Off-hours activity
  - Geographic anomalies
  - Suspicious vendors

### Elasticsearch Integration
- **ECS Compliance**: All data follows Elastic Common Schema format
- **Index Templates**: Pre-configured mappings for optimal search performance
- **Bulk Import Ready**: NDJSON format for efficient data loading

### Security Analytics
- **Detection Rules**: Pre-built rules for common fraud patterns
- **Machine Learning Jobs**: Anomaly detection configurations
- **Dashboards**: Visualization for fraud monitoring
- **Saved Searches**: Common investigation queries

## Quick Start Guide

Follow these steps in order to set up the complete fraud detection system:

### Step 1: Prerequisites
Ensure you have:
- Python 3.7+ installed
- Elasticsearch 8.x or 9.x running (with security enabled/disabled as needed)
- Kibana 8.x or 9.x running and accessible
- Network access to your Elasticsearch and Kibana instances

### Step 2: Installation
```bash
# Navigate to the fraud_builder directory
cd fraud_builder

# Install Python dependencies
pip install -r requirements.txt
```

### Step 3: Configuration
Edit `config.yaml` to match your environment:
```yaml
elasticsearch:
  host: "${ELASTICSEARCH_HOST:localhost}"
  port: "${ELASTICSEARCH_PORT:9200}"
  scheme: "${ELASTICSEARCH_SCHEME:http}"
  username: "${ELASTICSEARCH_USERNAME:elastic}"
  password: "${ELASTICSEARCH_PASSWORD:changeme}"
  api_key: "${ELASTICSEARCH_API_KEY:}"  # Alternative to username/password
  verify_certs: "${ELASTICSEARCH_VERIFY_CERTS:true}"

kibana:
  host: "${KIBANA_HOST:localhost}"
  port: "${KIBANA_PORT:5601}"
  scheme: "${KIBANA_SCHEME:http}"
  username: "${KIBANA_USERNAME:elastic}"
  password: "${KIBANA_PASSWORD:changeme}"
```

**Option 1: Use defaults (for local development)**
- No changes needed - the config uses sensible defaults

**Option 2: Set environment variables (recommended for production)**
```bash
export ELASTICSEARCH_HOST="your-es-host.com"
export ELASTICSEARCH_USERNAME="your-username"
export ELASTICSEARCH_PASSWORD="your-password"
```

**Option 3: Edit config.yaml directly**
- Replace `${VAR_NAME:default}` with actual values

### Step 4: Deploy Elasticsearch Components
**This must be done BEFORE generating data**
```bash
python setup_elasticsearch.py
```
This script will:
- ✅ Create index templates
- ✅ Deploy detection rules
- ✅ Set up ML jobs
- ✅ Import dashboards
- ✅ Import saved searches
- ✅ Verify the setup

### Step 5: Generate Fraud Data
```bash
python fraud_generator.py
```
This will create:
- `banking_transactions.ndjson` - Transaction data ready for Elasticsearch
- Summary report of generated accounts and transactions

### Step 6: Load Data into Elasticsearch
```bash
python elasticsearch_loader.py
```
This will:
- Bulk load all transaction data
- Create index aliases
- Verify data was loaded correctly

### Step 7: Start Fraud Detection
1. Open Kibana in your browser
2. Navigate to **Security > Dashboards**
3. Open "Banking Fraud Detection Overview"
4. Navigate to **Security > Rules** to see active detection rules
5. Check **Machine Learning > Anomaly Detection** for ML jobs

## Alternative: Manual Setup

If you prefer manual setup or the automated script fails:

### Manual Elasticsearch Setup
```bash
# Create index template
curl -X PUT "localhost:9200/_index_template/banking-transactions-template" \
  -H 'Content-Type: application/json' \
  -d @elasticsearch/index_template.json

# Load data manually
curl -X POST "localhost:9200/banking-transactions/_bulk" \
  -H 'Content-Type: application/x-ndjson' \
  --data-binary @banking_transactions.ndjson
```

### Manual Kibana Setup
1. Import dashboards via **Stack Management > Saved Objects > Import**
2. Import saved searches the same way
3. Manually create detection rules using the JSON files in `detection_rules/`
4. Set up ML jobs using configurations in `ml_jobs/`

## Advanced Configuration

The `config.yaml` file allows extensive customization:

```yaml
# Account and transaction settings
accounts:
  count: 1000                    # Number of accounts to generate
  fraud_percentage: 0.03         # 3% of accounts will have fraud

# Transaction settings
transactions:
  months_of_data: 6             # Generate 6 months of data
  transactions_per_day: 15      # Average transactions per account per day
  
# Fraud patterns
fraud_patterns:
  rapid_succession_probability: 0.4
  unusual_amount_probability: 0.3
  off_hours_probability: 0.2
  geographic_anomaly_probability: 0.1

# Geographic settings
geography:
  primary_countries: ["United States", "Canada", "United Kingdom"]
  fraud_countries: ["Nigeria", "Romania", "Russia", "China"]

# Elasticsearch connection with environment variable support
elasticsearch:
  host: "${ELASTICSEARCH_HOST:localhost}"
  port: "${ELASTICSEARCH_PORT:9200}"
  scheme: "${ELASTICSEARCH_SCHEME:http}"
  username: "${ELASTICSEARCH_USERNAME:elastic}"
  password: "${ELASTICSEARCH_PASSWORD:changeme}"
  api_key: "${ELASTICSEARCH_API_KEY:}"
  ca_certs: "${ELASTICSEARCH_CA_CERTS:}"
  verify_certs: "${ELASTICSEARCH_VERIFY_CERTS:true}"
  index_name: "banking-transactions"
  index_pattern: "banking-transactions-*"

# Kibana connection
kibana:
  host: "${KIBANA_HOST:localhost}"
  port: "${KIBANA_PORT:5601}"
  scheme: "${KIBANA_SCHEME:http}"
  username: "${KIBANA_USERNAME:elastic}"
  password: "${KIBANA_PASSWORD:changeme}"
```

### Environment Variables

You can override connection settings using environment variables:

```bash
# Elasticsearch connection
export ELASTICSEARCH_HOST="your-es-host.com"
export ELASTICSEARCH_PORT="9200"
export ELASTICSEARCH_SCHEME="https"
export ELASTICSEARCH_USERNAME="your-username"
export ELASTICSEARCH_PASSWORD="your-password"
export ELASTICSEARCH_API_KEY="your-api-key"  # Alternative to username/password
export ELASTICSEARCH_CA_CERTS="/path/to/ca.crt"
export ELASTICSEARCH_VERIFY_CERTS="true"

# Kibana connection
export KIBANA_HOST="your-kibana-host.com"
export KIBANA_PORT="5601"
export KIBANA_SCHEME="https"
export KIBANA_USERNAME="your-username"
export KIBANA_PASSWORD="your-password"
```

The format `${VAR_NAME:default_value}` allows fallback to default values when environment variables are not set.

## Generated Files and Components

After running the complete setup, you'll have:

### Data Files
- `banking_transactions.ndjson` - Transaction data for Elasticsearch (ECS format)
- `accounts_summary.json` - Summary of generated accounts and fraud patterns

### Elasticsearch Components
- `elasticsearch/index_template.json` - Index template with ECS mappings
- `detection_rules/` - 4 detection rules for common fraud patterns
- `ml_jobs/` - 2 ML job configurations for anomaly detection
- `dashboards/` - Banking fraud overview dashboard
- `saved_searches/` - 7 pre-configured investigation queries

## Transaction Schema (ECS Format)

Each transaction follows Elastic Common Schema and includes:

```json
{
  "@timestamp": "2024-01-15T14:30:00Z",
  "banking": {
    "account_number": "ACC-789012345",
    "customer_name": "John Smith",
    "transaction_type": "purchase",
    "amount": 125.50,
    "vendor": "Amazon",
    "is_fraud": false,
    "fraud_indicators": []
  },
  "event": {
    "category": ["network"],
    "type": ["connection"],
    "risk_score": 25
  },
  "user": {
    "id": "user-12345",
    "name": "John Smith"
  },
  "source": {
    "geo": {
      "city_name": "New York",
      "country_name": "United States",
      "location": {"lat": 40.7128, "lon": -74.0060}
    }
  }
}
```

## Fraud Patterns Implemented

The system generates sophisticated fraud scenarios:

1. **Rapid Succession Fraud** (40% of fraud cases)
   - Multiple transactions within minutes
   - Triggers velocity-based detection rules

2. **Amount Anomalies** (30% of fraud cases)
   - Unusually large transactions (>$5000)
   - Micro-transactions for testing limits

3. **Temporal Anomalies** (20% of fraud cases)
   - Transactions between 11 PM - 5 AM
   - Weekend and holiday activity

4. **Geographic Anomalies** (10% of fraud cases)
   - Transactions from high-risk countries
   - Impossible travel scenarios

5. **Vendor Anomalies** (Cross-cutting)
   - Suspicious merchants (Cash Advance, Cryptocurrency)
   - Unknown or offshore vendors

## Detection Capabilities

### Detection Rules
- **Rapid Succession Transactions**: >5 transactions in 10 minutes
- **Unusual Transaction Amounts**: Transactions >$5000 or <$1
- **Off-Hours Activity**: Transactions between 11 PM - 5 AM
- **Geographic Anomalies**: Transactions from high-risk countries

### Machine Learning Jobs
- **Transaction Amount Anomaly**: Detects unusual spending patterns
- **Transaction Frequency Anomaly**: Identifies abnormal transaction velocity

### Dashboards and Visualizations
- Fraud vs Normal transaction ratios
- Geographic distribution of transactions
- Transaction amount distributions
- Time-based fraud patterns
- Account risk scoring

## Elasticsearch Version Compatibility

This fraud detection system is compatible with both **Elasticsearch 8.x and 9.x**:

- **API Compatibility**: All Elasticsearch Python client API calls used are compatible across both versions
- **Feature Support**: Machine Learning jobs, detection rules, and dashboards work identically
- **Index Templates**: Uses the modern `_index_template` API available in both versions
- **Security**: Supports both basic authentication and API key authentication methods

### Version-Specific Notes

- **Elasticsearch 8.x**: Fully tested and supported
- **Elasticsearch 9.x**: Compatible with all features, using the same API endpoints
- **Client Library**: Uses `elasticsearch>=8.0.0,<10.0.0` for broad compatibility

## Troubleshooting

### Common Issues

**Connection Errors:**
- Verify Elasticsearch is running on the configured host/port
- Check authentication credentials in `config.yaml`
- Ensure network connectivity to Elasticsearch/Kibana

**Data Loading Issues:**
- Run `setup_elasticsearch.py` before generating data
- Check Elasticsearch disk space and cluster health
- Verify index template was created successfully

**Missing Dashboards:**
- Ensure Kibana is accessible
- Check that saved objects were imported correctly
- Verify user has appropriate Kibana permissions

### Getting Help

1. Check the console output for detailed error messages
2. Verify all prerequisites are met
3. Test Elasticsearch connectivity manually
4. Review the generated log files for debugging information

## License

This project is for educational and testing purposes only. Use responsibly and in compliance with your organization's security policies.
#!/usr/bin/env python3
"""
Banking Fraud Detection Data Generator

Generates realistic banking transaction data with embedded fraud patterns
for testing Elastic Security fraud detection capabilities.
"""

import json
import os
import random
import yaml
import argparse
from datetime import datetime, timedelta
from typing import List, Dict, Any, Tuple
from faker import Faker
import uuid
from dataclasses import dataclass, asdict
import pandas as pd
import numpy as np
from tqdm import tqdm
from decimal import Decimal

# Initialize Faker for different locales
fake = Faker(['en_US', 'en_CA', 'en_GB'])

class CustomJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder to handle non-serializable types."""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        elif isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

@dataclass
class BankingAccount:
    """Represents a banking account with customer information."""
    account_number: str
    customer_name: str
    customer_id: str
    email: str
    phone: str
    address: Dict[str, str]
    account_type: str
    opening_date: str
    is_fraud_account: bool = False
    fraud_patterns: List[str] = None

@dataclass
class Transaction:
    """Represents a banking transaction in ECS format."""
    timestamp: str
    account_number: str
    customer_name: str
    customer_id: str
    transaction_id: str
    transaction_type: str
    amount: float
    currency: str
    vendor: str
    location: Dict[str, str]
    description: str
    is_fraud: bool = False
    fraud_indicators: List[str] = None
    
    # ECS fields
    event: Dict[str, Any] = None
    user: Dict[str, Any] = None
    source: Dict[str, Any] = None
    destination: Dict[str, Any] = None
    network: Dict[str, Any] = None

class FraudGenerator:
    """Main class for generating banking fraud detection data."""
    
    def __init__(self, config_path: str = "config.yaml"):
        """Initialize the fraud generator with configuration."""
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.accounts: List[BankingAccount] = []
        self.transactions: List[Transaction] = []
        
        # Calculate fraud account count
        fraud_percentage = random.uniform(
            self.config['accounts']['fraud_percentage_min'],
            self.config['accounts']['fraud_percentage_max']
        )
        self.fraud_account_count = int(
            self.config['accounts']['total_count'] * fraud_percentage / 100
        )
        
        print(f"Generating {self.config['accounts']['total_count']} accounts")
        print(f"Fraud accounts: {self.fraud_account_count} ({fraud_percentage:.1f}%)")
    
    def generate_account_number(self) -> str:
        """Generate a realistic bank account number."""
        # Format: BANK(4)-BRANCH(4)-ACCOUNT(8)
        bank_code = random.randint(1000, 9999)
        branch_code = random.randint(1000, 9999)
        account_code = random.randint(10000000, 99999999)
        return f"{bank_code}-{branch_code}-{account_code}"
    
    def generate_address(self) -> Dict[str, str]:
        """Generate a realistic address."""
        state = random.choice(self.config['locations']['us_states'])
        return {
            "street": fake.street_address(),
            "city": fake.city(),
            "state": state,
            "postal_code": fake.zipcode(),
            "country": "United States"
        }
    
    def generate_accounts(self) -> None:
        """Generate banking accounts with customer profiles."""
        print("Generating banking accounts...")
        
        # Determine which accounts will be fraud accounts
        fraud_account_indices = set(random.sample(
            range(self.config['accounts']['total_count']), 
            self.fraud_account_count
        ))
        
        # Percentage of fraud accounts that will show no fraud activity
        no_activity_pct = float(self.config['accounts'].get('fraud_no_activity_percentage', 0))
        no_activity_prob = max(0.0, min(1.0, no_activity_pct / 100.0))
        
        for i in tqdm(range(self.config['accounts']['total_count'])):
            is_fraud = i in fraud_account_indices
            
            # Generate fraud patterns for fraud accounts
            fraud_patterns = []
            if is_fraud:
                # Some fraud accounts will have no fraud activity in the period
                if random.random() < no_activity_prob:
                    fraud_patterns = []
                else:
                    available_patterns = self.config['transactions']['fraud_accounts']['fraud_patterns']
                    fraud_patterns = random.sample(
                        available_patterns, 
                        random.randint(1, min(3, len(available_patterns)))
                    )
            
            account = BankingAccount(
                account_number=self.generate_account_number(),
                customer_name=fake.name(),
                customer_id=str(uuid.uuid4()),
                email=fake.email(),
                phone=fake.phone_number(),
                address=self.generate_address(),
                account_type=random.choice(["checking", "savings", "business"]),
                opening_date=fake.date_between(start_date='-5y', end_date='-1y').isoformat(),
                is_fraud_account=is_fraud,
                fraud_patterns=fraud_patterns
            )
            
            self.accounts.append(account)
    
    def get_transaction_amount(self, transaction_type: str, is_fraud: bool = False, 
                             fraud_pattern: str = None) -> float:
        """Generate transaction amount based on type and fraud indicators."""
        if is_fraud and fraud_pattern == "unusual_amounts":
            if random.choice([True, False]):
                # Large amounts
                return round(random.uniform(
                    self.config['amounts']['fraud']['large_amounts']['min'],
                    self.config['amounts']['fraud']['large_amounts']['max']
                ), 2)
            else:
                # Micro amounts
                return round(random.uniform(
                    self.config['amounts']['fraud']['micro_amounts']['min'],
                    self.config['amounts']['fraud']['micro_amounts']['max']
                ), 2)
        
        # Normal amounts
        amount_config = self.config['amounts']['normal'][transaction_type]
        return round(random.uniform(amount_config['min'], amount_config['max']), 2)
    
    def get_vendor(self, transaction_type: str, is_fraud: bool = False) -> str:
        """Get vendor name based on transaction type and fraud status.
        Banks (deposit/withdrawal) vs Retailers (purchase/credit/refund).
        """
        bank_types = {"deposit", "withdrawal"}
        if transaction_type in bank_types:
            if is_fraud and random.random() < 0.3:
                return random.choice(self.config['vendors']['banks']['suspicious'])
            return random.choice(self.config['vendors']['banks']['normal'])
        else:
            list_key = 'suspicious' if (is_fraud and random.random() < 0.3) else 'normal'
            vendor_list = self.config['vendors']['retailers'][list_key]
            if transaction_type == "refund":
                weights_cfg = (
                    self.config.get('transactions', {})
                    .get('vendor_weights', {})
                    .get('refund', {})
                    .get('retailers', {})
                    .get(list_key, {})
                )
                if weights_cfg:
                    weights = [weights_cfg.get(v, 1) for v in vendor_list]
                    return random.choices(vendor_list, weights=weights, k=1)[0]
            return random.choice(vendor_list)

    def get_location(self, is_fraud: bool = False, fraud_pattern: str = None) -> Dict[str, str]:
        """Generate transaction location."""
        if is_fraud and fraud_pattern == "geographic_anomaly":
            # Suspicious location
            country = random.choice(self.config['locations']['fraud_countries'])
            return {
                "city": fake.city(),
                "state": "",
                "country": country,
                "coordinates": {
                    "lat": fake.latitude(),
                    "lon": fake.longitude()
                }
            }
        
        # Normal US location
        state = random.choice(self.config['locations']['us_states'])
        return {
            "city": fake.city(),
            "state": state,
            "country": "United States",
            "coordinates": {
                "lat": fake.latitude(),
                "lon": fake.longitude()
            }
        }
    
    def generate_transaction_time(self, base_date: datetime, is_fraud: bool = False, 
                                fraud_pattern: str = None) -> datetime:
        """Generate transaction timestamp."""
        if is_fraud and fraud_pattern == "off_hours":
            # Generate off-hours transaction (late night/early morning)
            hour = random.choice(list(range(0, 6)) + list(range(23, 24)))
            minute = random.randint(0, 59)
            return base_date.replace(hour=hour, minute=minute, second=random.randint(0, 59))
        
        # Normal business hours (6 AM to 11 PM)
        hour = random.randint(6, 23)
        minute = random.randint(0, 59)
        return base_date.replace(hour=hour, minute=minute, second=random.randint(0, 59))
    
    def create_ecs_transaction(self, account: BankingAccount, transaction_type: str,
                             amount: float, vendor: str, location: Dict[str, str],
                             timestamp: datetime, is_fraud: bool = False,
                             fraud_indicators: List[str] = None) -> Transaction:
        """Create a transaction in ECS format."""
        transaction_id = str(uuid.uuid4())
        
        # Create ECS-compliant structure
        event = {
            "category": ["financial"],
            "type": ["transaction"],
            "dataset": "banking.transaction",
            "action": transaction_type,
            "outcome": "success",
            "severity": 3 if is_fraud else 1,
            "risk_score": random.randint(70, 100) if is_fraud else random.randint(1, 30)
        }
        
        user = {
            "id": account.customer_id,
            "name": account.customer_name,
            "email": account.email,
            "phone": account.phone
        }
        
        source = {
            "geo": {
                "city_name": location["city"],
                "region_name": location["state"],
                "country_name": location["country"],
                "location": location.get("coordinates", {})
            }
        }
        
        description = f"{transaction_type.title()} - {vendor}"
        if transaction_type == "purchase":
            description = f"Purchase at {vendor}"
        elif transaction_type == "withdrawal":
            description = f"ATM Withdrawal - {vendor}"
        elif transaction_type == "deposit":
            description = f"Deposit - {vendor}"
        elif transaction_type == "credit":
            description = f"Credit - {vendor}"
        elif transaction_type == "refund":
            description = f"Refund - {vendor}"
        
        return Transaction(
            timestamp=timestamp.isoformat(),
            account_number=account.account_number,
            customer_name=account.customer_name,
            customer_id=account.customer_id,
            transaction_id=transaction_id,
            transaction_type=transaction_type,
            amount=amount,
            currency="USD",
            vendor=vendor,
            location=location,
            description=description,
            is_fraud=is_fraud,
            fraud_indicators=fraud_indicators or [],
            event=event,
            user=user,
            source=source
        )
    
    def generate_transactions(self) -> None:
        """Generate transactions for all accounts."""
        print("Generating transactions...")
        
        start_date = datetime.fromisoformat(self.config['time_range']['start_date'])
        end_date = datetime.fromisoformat(self.config['time_range']['end_date'])
        
        for account in tqdm(self.accounts):
            if account.is_fraud_account:
                self._generate_fraud_transactions(account, start_date, end_date)
            else:
                self._generate_normal_transactions(account, start_date, end_date)
    
    def _generate_normal_transactions(self, account: BankingAccount, 
                                    start_date: datetime, end_date: datetime) -> None:
        """Generate normal transactions for an account."""
        current_date = start_date
        
        while current_date <= end_date:
            # Generate 1-50 transactions per month
            monthly_transactions = random.randint(
                self.config['transactions']['normal_accounts']['min_transactions_per_month'],
                self.config['transactions']['normal_accounts']['max_transactions_per_month']
            )
            
            for _ in range(monthly_transactions):
                # Random day in the month
                day_offset = random.randint(0, min(30, (end_date - current_date).days))
                transaction_date = current_date + timedelta(days=day_offset)
                
                if transaction_date > end_date:
                    break
                
                # Choose transaction type (weighted if configured)
                weights_cfg = self.config['transactions']['normal_accounts'].get('transaction_type_weights')
                if weights_cfg:
                    types = list(weights_cfg.keys())
                    weights = list(weights_cfg.values())
                    transaction_type = random.choices(types, weights=weights, k=1)[0]
                else:
                    transaction_type = random.choice(
                        self.config['transactions']['normal_accounts']['transaction_types']
                    )
                amount = self.get_transaction_amount(transaction_type)
                vendor = self.get_vendor(transaction_type)
                location = self.get_location()
                timestamp = self.generate_transaction_time(transaction_date)
                
                transaction = self.create_ecs_transaction(
                    account, transaction_type, amount, vendor, location, timestamp
                )
                self.transactions.append(transaction)
            
            # Move to next month
            if current_date.month == 12:
                current_date = current_date.replace(year=current_date.year + 1, month=1)
            else:
                current_date = current_date.replace(month=current_date.month + 1)
    
    def _generate_fraud_transactions(self, account: BankingAccount, 
                                   start_date: datetime, end_date: datetime) -> None:
        """Generate fraud transactions for an account."""
        # First generate normal transactions
        self._generate_normal_transactions(account, start_date, end_date)
        
        # Then add fraud transactions based on patterns
        for pattern in account.fraud_patterns:
            self._generate_fraud_pattern(account, pattern, start_date, end_date)
    
    def _generate_fraud_pattern(self, account: BankingAccount, pattern: str,
                              start_date: datetime, end_date: datetime) -> None:
        """Generate specific fraud pattern transactions."""
        fraud_start = start_date + timedelta(days=random.randint(30, 150))
        
        if pattern == "rapid_succession":
            # Generate 5-15 transactions within 1-2 hours
            base_time = self.generate_transaction_time(fraud_start, True, pattern)
            transaction_count = random.randint(5, 15)
            
            for i in range(transaction_count):
                timestamp = base_time + timedelta(minutes=random.randint(1, 120))
                transaction_type = random.choice(["withdrawal", "purchase"])
                amount = self.get_transaction_amount(transaction_type, True, pattern)
                vendor = self.get_vendor(transaction_type, True)
                location = self.get_location(True, pattern)
                
                transaction = self.create_ecs_transaction(
                    account, transaction_type, amount, vendor, location, timestamp,
                    is_fraud=True, fraud_indicators=[pattern, "high_frequency"]
                )
                self.transactions.append(transaction)
        
        elif pattern == "unusual_amounts":
            # Generate 2-5 transactions with unusual amounts
            for _ in range(random.randint(2, 5)):
                fraud_date = fraud_start + timedelta(days=random.randint(0, 30))
                timestamp = self.generate_transaction_time(fraud_date, True, pattern)
                transaction_type = random.choice(["withdrawal", "purchase"])
                amount = self.get_transaction_amount(transaction_type, True, pattern)
                vendor = self.get_vendor(transaction_type, True)
                location = self.get_location(True, pattern)
                
                indicators = [pattern]
                if amount > 10000:
                    indicators.append("large_amount")
                elif amount < 5:
                    indicators.append("micro_amount")
                
                transaction = self.create_ecs_transaction(
                    account, transaction_type, amount, vendor, location, timestamp,
                    is_fraud=True, fraud_indicators=indicators
                )
                self.transactions.append(transaction)
        
        elif pattern == "off_hours":
            # Generate 3-8 off-hours transactions
            for _ in range(random.randint(3, 8)):
                fraud_date = fraud_start + timedelta(days=random.randint(0, 60))
                timestamp = self.generate_transaction_time(fraud_date, True, pattern)
                transaction_type = random.choice(["withdrawal", "purchase"])
                amount = self.get_transaction_amount(transaction_type, True, pattern)
                vendor = self.get_vendor(transaction_type, True)
                location = self.get_location(True, pattern)
                
                transaction = self.create_ecs_transaction(
                    account, transaction_type, amount, vendor, location, timestamp,
                    is_fraud=True, fraud_indicators=[pattern, "temporal_anomaly"]
                )
                self.transactions.append(transaction)
        
        elif pattern == "geographic_anomaly":
            # Generate 2-6 transactions from suspicious locations
            for _ in range(random.randint(2, 6)):
                fraud_date = fraud_start + timedelta(days=random.randint(0, 45))
                timestamp = self.generate_transaction_time(fraud_date, True, pattern)
                transaction_type = random.choice(["withdrawal", "purchase"])
                amount = self.get_transaction_amount(transaction_type, True, pattern)
                vendor = self.get_vendor(transaction_type, True)
                location = self.get_location(True, pattern)
                
                transaction = self.create_ecs_transaction(
                    account, transaction_type, amount, vendor, location, timestamp,
                    is_fraud=True, fraud_indicators=[pattern, "geographic_anomaly"]
                )
                self.transactions.append(transaction)
    
    def export_to_ndjson(self, filename: str = None) -> None:
        """Export transactions to NDJSON format for Elasticsearch."""
        # Normalize filename: use config default when None/empty/non-string
        if not isinstance(filename, str) or not filename:
            filename = str(self.config.get('output', {}).get('output_file', 'banking_transactions.ndjson'))
        
        # Chunking settings
        split_enabled = bool(self.config['output'].get('split_enabled', False))
        max_mb = int(self.config['output'].get('max_file_size_mb', 100))
        max_bytes = max_mb * 1024 * 1024
        
        total = len(self.transactions)
        if not split_enabled:
            print(f"Exporting {total} transactions to {filename}...")
            # Ensure parent directory exists
            parent_dir = os.path.dirname(filename)
            if parent_dir and not os.path.exists(parent_dir):
                os.makedirs(parent_dir, exist_ok=True)
            with open(filename, 'w') as f:
                for transaction in tqdm(self.transactions):
                    doc = {
                        "@timestamp": transaction.timestamp,
                        "banking": {
                            "account_number": transaction.account_number,
                            "customer_name": transaction.customer_name,
                            "customer_id": transaction.customer_id,
                            "transaction_id": transaction.transaction_id,
                            "transaction_type": transaction.transaction_type,
                            "amount": transaction.amount,
                            "currency": transaction.currency,
                            "vendor": transaction.vendor,
                            "description": transaction.description,
                            "is_fraud": transaction.is_fraud,
                            "fraud_indicators": transaction.fraud_indicators
                        },
                        "event": transaction.event,
                        "user": transaction.user,
                        "source": transaction.source,
                        "location": transaction.location
                    }
                    f.write(json.dumps(doc, cls=CustomJSONEncoder) + '\n')
            print(f"Export complete: {filename}")
            return
        
        # Split export into multiple files not exceeding max_bytes
        base_dir = os.path.dirname(filename) or '.'
        if not os.path.exists(base_dir):
            os.makedirs(base_dir, exist_ok=True)
        base_name, ext = os.path.splitext(os.path.basename(filename))
        part_idx = 1
        current_bytes = 0
        current_count = 0
        files_written = []
        
        def make_part_path(idx: int) -> str:
            return os.path.join(base_dir, f"{base_name}-part-{idx:05d}{ext}")
        
        part_path = make_part_path(part_idx)
        print(f"Exporting {total} transactions into chunked files (<= {max_mb}MB each)...")
        f = open(part_path, 'w')
        files_written.append(part_path)
        
        try:
            for transaction in tqdm(self.transactions):
                doc = {
                    "@timestamp": transaction.timestamp,
                    "banking": {
                        "account_number": transaction.account_number,
                        "customer_name": transaction.customer_name,
                        "customer_id": transaction.customer_id,
                        "transaction_id": transaction.transaction_id,
                        "transaction_type": transaction.transaction_type,
                        "amount": transaction.amount,
                        "currency": transaction.currency,
                        "vendor": transaction.vendor,
                        "description": transaction.description,
                        "is_fraud": transaction.is_fraud,
                        "fraud_indicators": transaction.fraud_indicators
                    },
                    "event": transaction.event,
                    "user": transaction.user,
                    "source": transaction.source,
                    "location": transaction.location
                }
                line = json.dumps(doc, cls=CustomJSONEncoder) + '\n'
                line_bytes = len(line.encode('utf-8'))
                # If writing this line would exceed max_bytes, roll to next file
                if current_bytes > 0 and current_bytes + line_bytes > max_bytes:
                    f.close()
                    part_idx += 1
                    part_path = make_part_path(part_idx)
                    f = open(part_path, 'w')
                    files_written.append(part_path)
                    current_bytes = 0
                    current_count = 0
                f.write(line)
                current_bytes += line_bytes
                current_count += 1
        finally:
            f.close()
        
        print(f"Export complete: wrote {len(files_written)} files")
        for p in files_written:
            try:
                size_mb = os.path.getsize(p) / (1024 * 1024)
                print(f"  {p}  ({size_mb:.2f} MB)")
            except Exception:
                print(f"  {p}")
    
    def generate_summary_report(self) -> None:
        """Generate a summary report of the generated data."""
        total_transactions = len(self.transactions)
        fraud_transactions = sum(1 for t in self.transactions if t.is_fraud)
        normal_transactions = total_transactions - fraud_transactions
        
        # Count fraud accounts with no fraud patterns (implies no fraud transactions added)
        fraud_accounts_no_patterns = sum(
            1 for a in self.accounts if a.is_fraud_account and len(a.fraud_patterns) == 0
        )
        
        print("\n" + "="*50)
        print("FRAUD DETECTION DATA GENERATION SUMMARY")
        print("="*50)
        print(f"Total Accounts: {len(self.accounts)}")
        print(f"Fraud Accounts: {self.fraud_account_count}")
        print(f"Normal Accounts: {len(self.accounts) - self.fraud_account_count}")
        print(f"\nTotal Transactions: {total_transactions:,}")
        print(f"Fraud Transactions: {fraud_transactions:,} ({fraud_transactions/total_transactions*100:.1f}%)")
        print(f"Normal Transactions: {normal_transactions:,} ({normal_transactions/total_transactions*100:.1f}%)")
        print(f"Fraud Accounts With No Activity: {fraud_accounts_no_patterns}")
        
        # Fraud pattern breakdown
        pattern_counts = {}
        for transaction in self.transactions:
            if transaction.is_fraud:
                for indicator in transaction.fraud_indicators:
                    pattern_counts[indicator] = pattern_counts.get(indicator, 0) + 1
        
        print(f"\nFraud Pattern Distribution:")
        for pattern, count in sorted(pattern_counts.items()):
            print(f"  {pattern}: {count}")
        print("="*50)
    
    def run(self, output_file: str = None) -> None:
        """Run the complete fraud data generation process."""
        print("Starting Banking Fraud Detection Data Generation...")
        
        # Generate accounts
        self.generate_accounts()
        
        # Generate transactions
        self.generate_transactions()
        
        # Export data
        self.export_to_ndjson(output_file)
        
        # Generate summary
        self.generate_summary_report()
        
        print("\nData generation complete!")

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description=(
            "Generate realistic banking transaction data with embedded fraud patterns "
            "for testing Elastic Security detection pipelines."
        ),
        epilog=(
            "Examples:\n"
            "  python fraud_generator.py\n"
            "  python fraud_generator.py --config config.yaml --output fraud.ndjson\n\n"
            "Notes:\n"
            "  - Edit config.yaml to control account counts, time range, fraud patterns, vendors, and output settings.\n"
            "  - Output is NDJSON (one JSON document per line), suitable for Elasticsearch bulk ingestion."
        ),
    )
    parser.add_argument('--config', '-c', default='config.yaml',
                        help='Path to configuration YAML file (default: config.yaml)')
    parser.add_argument('--output', '-o',
                        help='Override output NDJSON path (default: from config.yaml)')
    args = parser.parse_args()

    generator = FraudGenerator(args.config)
    generator.run(output_file=args.output)

if __name__ == "__main__":
    main()
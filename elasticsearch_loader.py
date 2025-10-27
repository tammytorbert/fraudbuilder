#!/usr/bin/env python3
"""
Elasticsearch Loader for Banking Fraud Detection Data

Loads generated banking transaction data into Elasticsearch with proper
index templates and configurations.
"""

import json
import yaml
import re
import os
import sys
import argparse
import multiprocessing
import glob
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk, parallel_bulk
from tqdm import tqdm

class ElasticsearchLoader:
    """Handles loading data into Elasticsearch."""
    
    def __init__(self, config_path: str = "config.yaml"):
        """Initialize the Elasticsearch loader with optimized settings."""
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        # Get and resolve Elasticsearch config
        self.es_config = self._resolve_env_vars(self.config.get('elasticsearch', {}))
        
        # Build Elasticsearch connection URL
        es_host = self.es_config.get('host', 'localhost')
        es_port = self.es_config.get('port', '9200')
        es_scheme = self.es_config.get('scheme', 'http')
        es_url = f"{es_scheme}://{es_host}:{es_port}"
        
        # Initialize Elasticsearch client with performance optimizations
        es_kwargs = {
            'hosts': [es_url],
            'request_timeout': 60,  # Increased timeout for bulk operations
            'max_retries': 3,
            'retry_on_timeout': True,
            # Connection pool settings for better performance
            'connections_per_node': 25,  # Maximum number of connections
            # HTTP compression for better network performance
            'http_compress': True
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
        
        # Test connection
        try:
            if not self.es.ping():
                raise ConnectionError("Could not connect to Elasticsearch")
            info = self.es.info()
            print(f"Connected to Elasticsearch {info['version']['number']} at {es_url}")
        except Exception as e:
            print(f"Error connecting to Elasticsearch: {e}")
            sys.exit(1)
    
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
    
    def _discover_data_files(self, path: str) -> list:
        """Discover data files from a path (file or directory).
        
        Args:
            path: Path to a file or directory
            
        Returns:
            list: List of file paths to process
        """
        path_obj = Path(path)
        
        if not path_obj.exists():
            print(f"Path not found: {path}")
            sys.exit(1)
        
        if path_obj.is_file():
            # Single file
            return [str(path_obj)]
        elif path_obj.is_dir():
            # Directory - find all JSON/NDJSON files
            data_files = []
            
            # Common data file extensions
            extensions = ['*.json', '*.ndjson', '*.jsonl']
            
            for ext in extensions:
                pattern = path_obj / ext
                files = glob.glob(str(pattern))
                data_files.extend(files)
            
            # Also check subdirectories (one level deep)
            for ext in extensions:
                pattern = path_obj / '*' / ext
                files = glob.glob(str(pattern))
                data_files.extend(files)
            
            if not data_files:
                print(f"No data files found in directory: {path}")
                print("Looking for files with extensions: .json, .ndjson, .jsonl")
                sys.exit(1)
            
            # Sort files for consistent processing order
            data_files.sort()
            print(f"Found {len(data_files)} data files in directory: {path}")
            for file in data_files:
                print(f"  - {file}")
            
            return data_files
        else:
            print(f"Invalid path type: {path}")
            sys.exit(1)
    
    def _get_file_info(self, file_path: str) -> dict:
        """Get information about a data file.
        
        Args:
            file_path: Path to the data file
            
        Returns:
            dict: File information including size, line count estimate
        """
        file_size = os.path.getsize(file_path)
        
        # Estimate line count by sampling
        line_count_estimate = 0
        if file_size > 0:
            sample_size = min(1024 * 1024, file_size)  # Sample up to 1MB
            with open(file_path, 'r') as f:
                sample = f.read(sample_size)
                lines_in_sample = sample.count('\n')
                if lines_in_sample > 0:
                    line_count_estimate = int((file_size / sample_size) * lines_in_sample)
        
        return {
            'path': file_path,
            'size_bytes': file_size,
            'size_mb': file_size / (1024 * 1024),
            'estimated_lines': line_count_estimate
        }
    
    def create_index_template(self) -> None:
        """Create the index template for banking transactions."""
        template_path = "elasticsearch/index_template.json"
        
        if not os.path.exists(template_path):
            print(f"Error: Index template file not found: {template_path}")
            return
        
        with open(template_path, 'r') as f:
            template = json.load(f)
        
        template_name = "banking-transactions-loader"
        
        try:
            # Delete any existing conflicting templates
            existing_templates = ["banking-transactions", "banking-transactions-template", template_name]
            for tmpl_name in existing_templates:
                try:
                    if self.es.indices.exists_index_template(name=tmpl_name):
                        self.es.indices.delete_index_template(name=tmpl_name)
                        print(f"Deleted existing index template: {tmpl_name}")
                except Exception:
                    pass  # Ignore errors when deleting
            
            # Create new template
            self.es.indices.put_index_template(name=template_name, **template)
            print(f"Created index template: {template_name}")
            
        except Exception as e:
            print(f"Error creating index template: {e}")
            sys.exit(1)
    
    def _optimize_index_for_bulk_loading(self, index_name: str) -> None:
        """Optimize index settings for bulk loading performance."""
        try:
            # Temporarily disable refresh and replicas for faster bulk loading
            bulk_settings = {
                "index": {
                    "refresh_interval": "-1",  # Disable refresh during bulk loading
                    "number_of_replicas": "0"  # Disable replicas during bulk loading
                }
            }
            
            if self.es.indices.exists(index=index_name):
                self.es.indices.put_settings(index=index_name, settings=bulk_settings)
                print("Optimized index settings for bulk loading")
        except Exception as e:
            print(f"Warning: Could not optimize index settings: {e}")
    
    def _restore_index_settings(self, index_name: str) -> None:
        """Restore normal index settings after bulk loading."""
        try:
            # Restore normal settings
            normal_settings = {
                "index": {
                    "refresh_interval": "1s",  # Restore normal refresh
                    "number_of_replicas": "1"  # Restore replicas
                }
            }
            
            if self.es.indices.exists(index=index_name):
                self.es.indices.put_settings(index=index_name, settings=normal_settings)
                print("Restored normal index settings")
        except Exception as e:
            print(f"Warning: Could not restore index settings: {e}")

    def load_data(self, data_path: str = None) -> dict:
        """Load data from NDJSON file(s) into Elasticsearch with optimized performance.
        
        Args:
            data_path: Path to a single file or directory containing data files
        
        Returns:
            dict: Information about the loaded documents including counts and sample documents
        """
        if not data_path:
            data_path = self.config['output']['output_file']
        
        # Discover all data files to process
        data_files = self._discover_data_files(data_path)
        
        if len(data_files) == 1:
            print(f"Processing single file: {data_files[0]}")
            return self._load_single_file(data_files[0])
        else:
            print(f"Processing {len(data_files)} files from directory/pattern")
            return self._load_multiple_files(data_files)
    
    def _load_single_file(self, data_file: str) -> dict:
        """Load data from a single NDJSON file into Elasticsearch.
        
        Args:
            data_file: Path to the data file
            
        Returns:
            dict: Information about the loaded documents
        """
        index_name = f"{self.config['elasticsearch']['index_name']}-{self._get_date_suffix()}"
        print(f"Loading data from {data_file} into index {index_name}...")
        
        # Optimize index for bulk loading
        self._optimize_index_for_bulk_loading(index_name)
        
        # Get file size for progress estimation
        file_size = os.path.getsize(data_file)
        
        def memory_efficient_doc_generator():
            """Memory-efficient document generator with streaming and chunked reading."""
            processed_bytes = 0
            doc_count = 0
            chunk_size = 1024 * 1024  # 1MB chunks for reading
            
            # Use larger buffer for very large files
            buffer_size = 8192 * 32 if file_size > 100 * 1024 * 1024 else 8192 * 16
            
            with open(data_file, 'r', buffering=buffer_size) as f:
                buffer = ""
                line_num = 0
                
                while True:
                    # Read in chunks to avoid loading entire file into memory
                    chunk = f.read(chunk_size)
                    if not chunk:
                        # Process any remaining data in buffer
                        if buffer.strip():
                            line_num += 1
                            try:
                                doc = json.loads(buffer.strip())
                                doc_count += 1
                                yield {
                                    "_index": index_name,
                                    "_source": doc
                                }
                            except json.JSONDecodeError as e:
                                print(f"Error parsing final line {line_num}: {e}")
                        break
                    
                    processed_bytes += len(chunk.encode('utf-8'))
                    buffer += chunk
                    
                    # Process complete lines from buffer
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        line = line.strip()
                        line_num += 1
                        
                        if not line:  # Skip empty lines
                            continue
                            
                        try:
                            doc = json.loads(line)
                            doc_count += 1
                            yield {
                                "_index": index_name,
                                "_source": doc
                            }
                            
                            # Update progress every 1000 docs for better performance
                            if doc_count % 1000 == 0:
                                progress = (processed_bytes / file_size) * 100
                                pbar.set_postfix({
                                    'docs': f"{doc_count:,}",
                                    'progress': f"{progress:.1f}%",
                                    'memory': 'streaming'
                                })
                                
                        except json.JSONDecodeError as e:
                            print(f"Error parsing line {line_num}: {e}")
                            continue
        
        try:
            batch_size = self.config['output']['batch_size']
            
            # Track loaded documents for verification
            loaded_docs = []
            fraud_count = 0
            total_loaded = 0
            
            # Determine if we should use parallel processing based on file size
            use_parallel = file_size > 50 * 1024 * 1024  # Use parallel for files > 50MB
            
            if use_parallel:
                # Parallel bulk loading for large files
                print("Using parallel processing for large dataset...")
                thread_count = min(4, multiprocessing.cpu_count())  # Limit to 4 threads
                
                # Create a list to store documents for tracking
                docs_to_load = list(memory_efficient_doc_generator())
                
                with tqdm(desc="Loading documents", unit="docs") as pbar:
                    success_count = 0
                    error_count = 0
                    
                    for success, info in parallel_bulk(
                        self.es,
                        docs_to_load,
                        index=index_name,
                        chunk_size=batch_size,
                        max_chunk_bytes=100*1024*1024,  # 100MB chunks
                        request_timeout=120,  # Increased timeout
                        thread_count=thread_count,
                        queue_size=thread_count * 2
                    ):
                        if success:
                            success_count += 1
                            total_loaded += 1
                            pbar.update(1)
                            
                            # Track sample documents and fraud count
                            if len(loaded_docs) < 5:
                                doc_source = docs_to_load[success_count - 1]['_source']
                                loaded_docs.append(doc_source)
                                if doc_source.get('banking', {}).get('is_fraud', False):
                                    fraud_count += 1
                            elif docs_to_load[success_count - 1]['_source'].get('banking', {}).get('is_fraud', False):
                                fraud_count += 1
                        else:
                            error_count += 1
                            print(f"Failed to index document: {info}")
            else:
                # Standard bulk loading for smaller files
                # Create a list to store documents for tracking
                docs_to_load = list(memory_efficient_doc_generator())
                
                with tqdm(desc="Loading documents", unit="docs") as pbar:
                    success_count = 0
                    error_count = 0
                    
                    try:
                        bulk_result = bulk(
                            self.es,
                            docs_to_load,
                            index=index_name,
                            chunk_size=batch_size,
                            max_chunk_bytes=100*1024*1024,  # 100MB chunks
                            request_timeout=120,  # Increased timeout
                            initial_backoff=2,
                            max_backoff=600,
                            yield_ok=True  # Yield successful operations too
                        )
                        
                        # Handle the result properly - it should be a generator
                        for result_item in bulk_result:
                            # Check if result_item is a tuple (success, info) or just a single value
                            if isinstance(result_item, tuple) and len(result_item) == 2:
                                success, info = result_item
                                if success:
                                    success_count += 1
                                    total_loaded += 1
                                    pbar.update(1)
                                    
                                    # Track sample documents and fraud count
                                    if len(loaded_docs) < 5 and success_count <= len(docs_to_load):
                                        doc_source = docs_to_load[success_count - 1]['_source']
                                        loaded_docs.append(doc_source)
                                        if doc_source.get('banking', {}).get('is_fraud', False):
                                            fraud_count += 1
                                    elif success_count <= len(docs_to_load) and docs_to_load[success_count - 1]['_source'].get('banking', {}).get('is_fraud', False):
                                        fraud_count += 1
                                else:
                                    error_count += 1
                                    print(f"Failed to index document: {info}")
                            else:
                                # Handle case where result is not a tuple
                                print(f"Unexpected result format: {result_item}")
                                success_count += 1
                                total_loaded += 1
                                pbar.update(1)
                                
                                # Track documents for unexpected format case
                                if len(loaded_docs) < 5 and success_count <= len(docs_to_load):
                                    doc_source = docs_to_load[success_count - 1]['_source']
                                    loaded_docs.append(doc_source)
                                    if doc_source.get('banking', {}).get('is_fraud', False):
                                        fraud_count += 1
                                elif success_count <= len(docs_to_load) and docs_to_load[success_count - 1]['_source'].get('banking', {}).get('is_fraud', False):
                                    fraud_count += 1
                                
                    except Exception as e:
                        print(f"Error during bulk loading: {e}")
                        # Fallback: try without yield_ok
                        try:
                            result = bulk(
                                self.es,
                                docs_to_load,
                                index=index_name,
                                chunk_size=batch_size,
                                max_chunk_bytes=100*1024*1024,
                                request_timeout=120,
                                initial_backoff=2,
                                max_backoff=600
                            )
                            success_count = result[0] if isinstance(result, tuple) else result
                            total_loaded = success_count
                            pbar.update(success_count)
                            
                            # Track documents for fallback case
                            for i, doc_info in enumerate(docs_to_load[:min(5, len(docs_to_load))]):
                                doc_source = doc_info['_source']
                                loaded_docs.append(doc_source)
                                if doc_source.get('banking', {}).get('is_fraud', False):
                                    fraud_count += 1
                            
                            # Count remaining fraud documents
                            for doc_info in docs_to_load[5:]:
                                if doc_info['_source'].get('banking', {}).get('is_fraud', False):
                                    fraud_count += 1
                                    
                        except Exception as fallback_error:
                            print(f"Fallback bulk loading also failed: {fallback_error}")
                            raise
            
            # Restore normal index settings
            self._restore_index_settings(index_name)
            
            # Refresh index for immediate availability
            print("Refreshing index...")
            self.es.indices.refresh(index=index_name)
            
            # Get final document count
            count_result = self.es.count(index=index_name)
            doc_count = count_result['count']
            
            print(f"Successfully loaded {doc_count:,} documents into {index_name}")
            if error_count > 0:
                print(f"Encountered {error_count} errors during loading")
            
            # Return tracking information for verification
            return {
                'total_loaded': total_loaded,
                'fraud_count': fraud_count,
                'sample_docs': loaded_docs,
                'index_name': index_name
            }
            
        except Exception as e:
            # Ensure we restore settings even if there's an error
            try:
                self._restore_index_settings(index_name)
            except:
                pass
            print(f"Error loading data: {e}")
            sys.exit(1)
    
    def _load_multiple_files(self, data_files: list) -> dict:
        """Load data from multiple NDJSON files into Elasticsearch.
        
        Args:
            data_files: List of file paths to process
            
        Returns:
            dict: Aggregated information about all loaded documents
        """
        index_name = f"{self.config['elasticsearch']['index_name']}-{self._get_date_suffix()}"
        print(f"Loading data from {len(data_files)} files into index {index_name}...")
        
        # Optimize index for bulk loading
        self._optimize_index_for_bulk_loading(index_name)
        
        # Get file information for progress tracking
        file_infos = []
        total_size = 0
        total_estimated_docs = 0
        
        for file_path in data_files:
            info = self._get_file_info(file_path)
            file_infos.append(info)
            total_size += info['size_bytes']
            total_estimated_docs += info['estimated_lines']
        
        print(f"Total data size: {total_size / (1024*1024):.1f} MB")
        print(f"Estimated documents: {total_estimated_docs:,}")
        
        # Aggregate tracking variables
        total_loaded = 0
        total_fraud_count = 0
        all_sample_docs = []
        total_error_count = 0
        
        # Process each file
        with tqdm(desc="Processing files", total=len(data_files), unit="files") as file_pbar:
            for i, (file_path, file_info) in enumerate(zip(data_files, file_infos)):
                file_pbar.set_postfix({'current': Path(file_path).name})
                
                try:
                    # Load single file and get results
                    file_result = self._load_file_to_index(file_path, index_name, file_info)
                    
                    # Aggregate results
                    total_loaded += file_result['total_loaded']
                    total_fraud_count += file_result['fraud_count']
                    
                    # Collect sample documents (limit to 10 total)
                    if len(all_sample_docs) < 10:
                        remaining_slots = 10 - len(all_sample_docs)
                        all_sample_docs.extend(file_result['sample_docs'][:remaining_slots])
                    
                    total_error_count += file_result.get('error_count', 0)
                    
                    print(f"  File {i+1}/{len(data_files)}: {file_result['total_loaded']:,} docs loaded")
                    
                except Exception as e:
                    print(f"  Error processing {file_path}: {e}")
                    total_error_count += 1
                    continue
                
                file_pbar.update(1)
        
        # Restore normal index settings
        self._restore_index_settings(index_name)
        
        # Refresh index for immediate availability
        print("Refreshing index...")
        self.es.indices.refresh(index=index_name)
        
        # Get final document count
        count_result = self.es.count(index=index_name)
        final_doc_count = count_result['count']
        
        print(f"Successfully loaded {final_doc_count:,} documents into {index_name}")
        if total_error_count > 0:
            print(f"Encountered {total_error_count} errors during processing")
        
        # Return aggregated tracking information
        return {
            'total_loaded': total_loaded,
            'fraud_count': total_fraud_count,
            'sample_docs': all_sample_docs,
            'index_name': index_name,
            'files_processed': len(data_files),
            'error_count': total_error_count
        }
    
    def _load_file_to_index(self, data_file: str, index_name: str, file_info: dict) -> dict:
        """Load a single file into the specified index.
        
        Args:
            data_file: Path to the data file
            index_name: Target index name
            file_info: File information from _get_file_info
            
        Returns:
            dict: Information about the loaded documents from this file
        """
        file_size = file_info['size_bytes']
        
        def memory_efficient_doc_generator():
            """Memory-efficient document generator with streaming and chunked reading."""
            processed_bytes = 0
            doc_count = 0
            chunk_size = 1024 * 1024  # 1MB chunks for reading
            
            # Use larger buffer for very large files
            buffer_size = 8192 * 32 if file_size > 100 * 1024 * 1024 else 8192 * 16
            
            with open(data_file, 'r', buffering=buffer_size) as f:
                buffer = ""
                line_num = 0
                
                while True:
                    # Read in chunks to avoid loading entire file into memory
                    chunk = f.read(chunk_size)
                    if not chunk:
                        # Process any remaining data in buffer
                        if buffer.strip():
                            line_num += 1
                            try:
                                doc = json.loads(buffer.strip())
                                doc_count += 1
                                yield {
                                    "_index": index_name,
                                    "_source": doc
                                }
                            except json.JSONDecodeError as e:
                                print(f"Error parsing final line {line_num} in {data_file}: {e}")
                        break
                    
                    processed_bytes += len(chunk.encode('utf-8'))
                    buffer += chunk
                    
                    # Process complete lines from buffer
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        line = line.strip()
                        line_num += 1
                        
                        if not line:  # Skip empty lines
                            continue
                            
                        try:
                            doc = json.loads(line)
                            doc_count += 1
                            yield {
                                "_index": index_name,
                                "_source": doc
                            }
                            
                        except json.JSONDecodeError as e:
                            print(f"Error parsing line {line_num} in {data_file}: {e}")
                            continue
        
        try:
            batch_size = self.config['output']['batch_size']
            
            # Track loaded documents for verification
            loaded_docs = []
            fraud_count = 0
            total_loaded = 0
            error_count = 0
            
            # Create a list to store documents for tracking
            docs_to_load = list(memory_efficient_doc_generator())
            
            if not docs_to_load:
                print(f"No valid documents found in {data_file}")
                return {
                    'total_loaded': 0,
                    'fraud_count': 0,
                    'sample_docs': [],
                    'error_count': 0
                }
            
            # Use standard bulk loading for individual files in multi-file mode
            try:
                result = bulk(
                    self.es,
                    docs_to_load,
                    index=index_name,
                    chunk_size=batch_size,
                    max_chunk_bytes=100*1024*1024,
                    request_timeout=120,
                    initial_backoff=2,
                    max_backoff=600
                )
                success_count = result[0] if isinstance(result, tuple) else result
                total_loaded = success_count
                
                # Track sample documents and fraud count
                for i, doc_info in enumerate(docs_to_load[:min(5, len(docs_to_load))]):
                    doc_source = doc_info['_source']
                    loaded_docs.append(doc_source)
                    if doc_source.get('banking', {}).get('is_fraud', False):
                        fraud_count += 1
                
                # Count remaining fraud documents
                for doc_info in docs_to_load[5:]:
                    if doc_info['_source'].get('banking', {}).get('is_fraud', False):
                        fraud_count += 1
                        
            except Exception as e:
                print(f"Error loading {data_file}: {e}")
                error_count += 1
                return {
                    'total_loaded': 0,
                    'fraud_count': 0,
                    'sample_docs': [],
                    'error_count': error_count
                }
            
            return {
                'total_loaded': total_loaded,
                'fraud_count': fraud_count,
                'sample_docs': loaded_docs,
                'error_count': error_count
            }
            
        except Exception as e:
            print(f"Error processing {data_file}: {e}")
            return {
                'total_loaded': 0,
                'fraud_count': 0,
                'sample_docs': [],
                'error_count': 1
            }
    
    def _get_date_suffix(self) -> str:
        """Get date suffix for index name."""
        from datetime import datetime
        return datetime.now().strftime("%Y.%m")
    
    def create_index_alias(self) -> None:
        """Create an alias for the index."""
        index_pattern = f"{self.config['elasticsearch']['index_name']}-*"
        alias_name = self.config['elasticsearch']['index_name']
        
        try:
            # Remove existing alias if it exists
            if self.es.indices.exists_alias(name=alias_name):
                try:
                    self.es.indices.delete_alias(index="_all", name=alias_name)
                except Exception:
                    pass  # Alias might not exist or already deleted
            
            # Create new alias
            self.es.indices.put_alias(index=index_pattern, name=alias_name)
            print(f"Created alias {alias_name} -> {index_pattern}")
            
        except Exception as e:
            print(f"Error creating alias: {e}")
    
    def verify_data(self, load_info: dict = None) -> None:
        """Verify the loaded data using tracking information from the load operation."""
        
        if load_info:
            # Use tracking information from the load operation
            total_count = load_info['total_loaded']
            fraud_count = load_info['fraud_count']
            sample_docs = load_info['sample_docs']
            index_name = load_info['index_name']
            
            print("\n" + "="*50)
            print("DATA VERIFICATION SUMMARY")
            print("="*50)
            print(f"Total documents loaded: {total_count:,}")
            fraud_pct = fraud_count/total_count*100 if total_count > 0 else 0
            normal_pct = (total_count-fraud_count)/total_count*100 if total_count > 0 else 0
            print(f"Fraud transactions: {fraud_count:,} ({fraud_pct:.1f}%)")
            print(f"Normal transactions: {total_count-fraud_count:,} ({normal_pct:.1f}%)")
            
            print(f"\nSample documents from this load:")
            for doc in sample_docs:
                print(f"  {doc['@timestamp']} - {doc['banking']['transaction_type']} - ${doc['banking']['amount']:.2f} - Fraud: {doc['banking']['is_fraud']}")
            
            print("="*50)
            
        else:
            # Fallback to querying the index (original behavior)
            index_name = self.config['elasticsearch']['index_name']
            
            try:
                # Get total count
                total_result = self.es.count(index=index_name)
                total_count = total_result['count']
                
                # Get fraud transaction count
                fraud_query = {
                    "query": {
                        "term": {
                            "is_fraud": True
                        }
                    }
                }
                fraud_result = self.es.count(index=index_name, query=fraud_query["query"])
                fraud_count = fraud_result['count']
                
                # Get sample documents
                sample_result = self.es.search(
                    index=index_name,
                    size=5,
                    sort=[{"@timestamp": {"order": "desc"}}]
                )
                
                print("\n" + "="*50)
                print("DATA VERIFICATION SUMMARY")
                print("="*50)
                print(f"Total documents: {total_count:,}")
                print(f"Fraud transactions: {fraud_count:,} ({fraud_count/total_count*100:.1f}%)")
                print(f"Normal transactions: {total_count-fraud_count:,} ({(total_count-fraud_count)/total_count*100:.1f}%)")
                
                print(f"\nSample documents:")
                for hit in sample_result['hits']['hits']:
                    doc = hit['_source']
                    print(f"  {doc['@timestamp']} - {doc['banking']['transaction_type']} - ${doc['banking']['amount']:.2f} - Fraud: {doc['banking']['is_fraud']}")
                
                print("="*50)
                
            except Exception as e:
                print(f"Error verifying data: {e}")
    
    def run(self, data_path: str = None) -> None:
        """Run the complete loading process."""
        print("Starting Elasticsearch data loading...")
        
        # Create index template
        self.create_index_template()
        
        # Load data and capture tracking information
        load_info = self.load_data(data_path)
        
        # Create alias
        self.create_index_alias()
        
        # Verify data using tracking information
        self.verify_data(load_info)
        
        print("\nData loading complete!")

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Load banking fraud detection data into Elasticsearch",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Load a single file
  python elasticsearch_loader.py --data-path /path/to/data.ndjson
  
  # Load all files from a directory
  python elasticsearch_loader.py --data-path /path/to/data/directory/
  
  # Use custom config
  python elasticsearch_loader.py --data-path /path/to/data/ --config custom_config.yaml
        """
    )
    parser.add_argument(
        "--data-path", 
        help="Path to NDJSON data file or directory containing data files"
    )
    parser.add_argument(
        "--data-file", 
        help="(Deprecated) Use --data-path instead. Path to NDJSON data file"
    )
    parser.add_argument(
        "--config", 
        default="config.yaml", 
        help="Path to config file"
    )
    
    args = parser.parse_args()
    
    # Handle backward compatibility
    data_input = args.data_path or args.data_file
    
    if args.data_file and args.data_path:
        print("Warning: Both --data-file and --data-path specified. Using --data-path.")
        data_input = args.data_path
    elif args.data_file:
        print("Warning: --data-file is deprecated. Use --data-path instead.")
        data_input = args.data_file
    
    loader = ElasticsearchLoader(config_path=args.config)
    loader.run(data_path=data_input)

if __name__ == "__main__":
    main()
"""Environment validation on startup."""

import os
import sys
from typing import List, Dict, Any
from pathlib import Path


class EnvironmentValidator:
    """Validates environment configuration before test execution."""
    
    REQUIRED_VARS = [
        # BASE_URL is NOT required here — it lives in config.*.yaml (api.base_url)
        # and is resolved by config_loader.py at startup.
        'OPENAI_API_KEY'
    ]
    
    OPTIONAL_VARS = {
        'API_TOKEN': None,
        'TEST_ENV': 'dev',
        'LOG_LEVEL': 'INFO',
        'PYTEST_WORKERS': '4',
        'TEST_TIMEOUT': '30'
    }
    
    @staticmethod
    def validate() -> Dict[str, Any]:
        """
        Validate environment configuration.
        
        Returns:
            Dict with validation results
        
        Raises:
            ValueError: If critical environment variables are missing
        """
        errors = []
        warnings = []
        
        # Check required variables
        for var in EnvironmentValidator.REQUIRED_VARS:
            value = os.getenv(var)
            if not value:
                errors.append(f"Missing required environment variable: {var}")
        
        # Check optional variables and set defaults
        for var, default in EnvironmentValidator.OPTIONAL_VARS.items():
            value = os.getenv(var)
            if not value and default:
                warnings.append(f"Optional variable {var} not set, using default: {default}")
                os.environ[var] = default
        
        # Validate file paths
        spec_path = os.getenv('OPENAPI_SPEC_PATH')
        if spec_path and not Path(spec_path).exists():
            warnings.append(f"OpenAPI spec file not found: {spec_path}")
        
        # Validate numeric values
        try:
            timeout = int(os.getenv('TEST_TIMEOUT', '30'))
            if timeout <= 0:
                errors.append("TEST_TIMEOUT must be positive")
        except ValueError:
            errors.append("TEST_TIMEOUT must be a valid integer")
        
        # Validate test environment
        test_env = os.getenv('TEST_ENV', 'dev')
        if test_env not in ['dev', 'staging', 'prod']:
            warnings.append(f"Unusual TEST_ENV value: {test_env} (expected: dev, staging, prod)")
        
        # Report results
        if errors:
            print("\n" + "="*80)
            print("❌ ENVIRONMENT VALIDATION FAILED")
            print("="*80)
            for error in errors:
                print(f"  ❌ {error}")
            print("\nPlease check your .env file and environment variables.")
            print("="*80 + "\n")
            raise ValueError("Environment validation failed")
        
        if warnings:
            print("\n" + "="*80)
            print("⚠️  ENVIRONMENT VALIDATION WARNINGS")
            print("="*80)
            for warning in warnings:
                print(f"  ⚠️  {warning}")
            print("="*80 + "\n")
        
        return {
            'valid': True,
            'errors': errors,
            'warnings': warnings
        }
    
    @staticmethod
    def print_config():
        """Print current configuration (without sensitive data)."""
        print("\n" + "="*80)
        print("🔧 CURRENT CONFIGURATION")
        print("="*80)
        
        config_vars = [
            # BASE_URL is not shown here — it comes from config.*.yaml, not from env
            'TEST_ENV',
            'LOG_LEVEL',
            'PYTEST_WORKERS',
            'TEST_TIMEOUT',
            'OPENAPI_SPEC_PATH'
        ]
        
        for var in config_vars:
            value = os.getenv(var, 'not set')
            print(f"  {var:25} = {value}")
        
        # Sensitive vars (show only if set)
        sensitive_vars = ['API_TOKEN', 'OPENAI_API_KEY', 'ADMIN_TOKEN']
        for var in sensitive_vars:
            value = os.getenv(var)
            display = '***SET***' if value else 'not set'
            print(f"  {var:25} = {display}")
        
        print("="*80 + "\n")


# Auto-validate on import (can be disabled with env var)
if not os.getenv('SKIP_ENV_VALIDATION'):
    try:
        EnvironmentValidator.validate()
    except ValueError as e:
        # Don't fail import, just warn
        print(f"Warning: {e}")

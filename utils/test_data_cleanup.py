"""Test data cleanup strategies."""

import time
from typing import List, Dict, Any, Optional, Callable
from utils.api_client import APIClient
import logging


logger = logging.getLogger(__name__)


class TestDataCleaner:
    """Manages test data cleanup strategies."""
    
    def __init__(self, api_client: APIClient):
        """Initialize cleaner with API client."""
        self.api_client = api_client
        self.resources = []
    
    def track_resource(
        self,
        resource_type: str,
        resource_id: str,
        delete_endpoint: str,
        cleanup_order: int = 0
    ):
        """
        Track resource for cleanup.
        
        Args:
            resource_type: Type of resource (user, pet, order, etc.)
            resource_id: Unique identifier
            delete_endpoint: Endpoint to delete resource
            cleanup_order: Order priority (higher = deleted first)
        """
        self.resources.append({
            'type': resource_type,
            'id': resource_id,
            'endpoint': delete_endpoint,
            'order': cleanup_order,
            'created_at': time.time()
        })
    
    def cleanup_all(self, ignore_errors: bool = True):
        """
        Cleanup all tracked resources.
        
        Args:
            ignore_errors: Continue cleanup even if deletion fails
        """
        # Sort by cleanup order (descending) then by creation time (descending)
        # This ensures children are deleted before parents
        sorted_resources = sorted(
            self.resources,
            key=lambda r: (r['order'], r['created_at']),
            reverse=True
        )
        
        for resource in sorted_resources:
            try:
                response = self.api_client.delete(resource['endpoint'])
                
                if response.status_code in [200, 204]:
                    logger.info(f"Cleaned up {resource['type']} {resource['id']}")
                elif response.status_code == 404:
                    logger.debug(f"{resource['type']} {resource['id']} already deleted")
                else:
                    logger.warning(
                        f"Failed to cleanup {resource['type']} {resource['id']}: "
                        f"status {response.status_code}"
                    )
                    if not ignore_errors:
                        raise Exception(f"Cleanup failed for {resource['id']}")
                        
            except Exception as e:
                logger.error(f"Error cleaning up {resource['type']} {resource['id']}: {e}")
                if not ignore_errors:
                    raise
        
        self.resources.clear()
    
    def cleanup_by_type(self, resource_type: str):
        """Cleanup all resources of specific type."""
        to_cleanup = [r for r in self.resources if r['type'] == resource_type]
        
        for resource in to_cleanup:
            try:
                self.api_client.delete(resource['endpoint'])
                self.resources.remove(resource)
                logger.info(f"Cleaned up {resource_type} {resource['id']}")
            except Exception as e:
                logger.error(f"Error cleaning up {resource_type} {resource['id']}: {e}")
    
    def cleanup_older_than(self, seconds: int):
        """Cleanup resources older than specified seconds."""
        now = time.time()
        to_cleanup = [r for r in self.resources if now - r['created_at'] > seconds]
        
        for resource in to_cleanup:
            try:
                self.api_client.delete(resource['endpoint'])
                self.resources.remove(resource)
                logger.info(f"Cleaned up old {resource['type']} {resource['id']}")
            except Exception as e:
                logger.error(f"Error cleaning up old {resource['type']} {resource['id']}: {e}")


class BulkCleaner:
    """Bulk cleanup operations for test data."""
    
    @staticmethod
    def cleanup_by_prefix(
        api_client: APIClient,
        list_endpoint: str,
        delete_endpoint_template: str,
        prefix: str = "test_",
        id_field: str = "id",
        name_field: str = "name"
    ):
        """
        Cleanup resources matching name prefix.
        
        Args:
            api_client: API client instance
            list_endpoint: Endpoint to list resources
            delete_endpoint_template: Template for delete endpoint (e.g., /users/{id})
            prefix: Name prefix to match
            id_field: Field containing resource ID
            name_field: Field containing resource name
        """
        # Get all resources
        response = api_client.get(list_endpoint)
        
        if response.status_code != 200:
            logger.error(f"Failed to list resources: {response.status_code}")
            return
        
        data = response.json()
        items = data.get('items') or data.get('results') or data.get('data') or data
        
        if not isinstance(items, list):
            logger.error(f"Unexpected response format: {type(items)}")
            return
        
        # Delete matching resources
        deleted_count = 0
        for item in items:
            if isinstance(item, dict):
                name = item.get(name_field, '')
                if name.startswith(prefix):
                    resource_id = item.get(id_field)
                    if resource_id:
                        delete_endpoint = delete_endpoint_template.format(id=resource_id)
                        try:
                            api_client.delete(delete_endpoint)
                            deleted_count += 1
                            logger.info(f"Deleted test resource: {name} ({resource_id})")
                        except Exception as e:
                            logger.error(f"Failed to delete {resource_id}: {e}")
        
        logger.info(f"Bulk cleanup complete: {deleted_count} resources deleted")
    
    @staticmethod
    def cleanup_by_age(
        api_client: APIClient,
        list_endpoint: str,
        delete_endpoint_template: str,
        max_age_hours: int = 24,
        id_field: str = "id",
        created_field: str = "created_at"
    ):
        """
        Cleanup resources older than specified age.
        
        Args:
            api_client: API client instance
            list_endpoint: Endpoint to list resources
            delete_endpoint_template: Delete endpoint template
            max_age_hours: Maximum age in hours
            id_field: Field containing resource ID
            created_field: Field containing creation timestamp
        """
        from datetime import datetime, timedelta
        
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        
        response = api_client.get(list_endpoint)
        if response.status_code != 200:
            return
        
        data = response.json()
        items = data.get('items') or data.get('results') or data
        
        deleted_count = 0
        for item in items:
            if isinstance(item, dict):
                created_at_str = item.get(created_field)
                if created_at_str:
                    try:
                        created_at = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
                        if created_at < cutoff_time:
                            resource_id = item.get(id_field)
                            delete_endpoint = delete_endpoint_template.format(id=resource_id)
                            api_client.delete(delete_endpoint)
                            deleted_count += 1
                    except Exception as e:
                        logger.error(f"Error processing resource: {e}")
        
        logger.info(f"Age-based cleanup: {deleted_count} old resources deleted")


# ============================================================================
# pytest Fixtures
# ============================================================================

import pytest


@pytest.fixture
def test_data_cleaner(api_client):
    """Fixture providing test data cleaner with auto-cleanup."""
    cleaner = TestDataCleaner(api_client)
    yield cleaner
    # Auto cleanup after test
    cleaner.cleanup_all()


@pytest.fixture(scope="session")
def bulk_cleaner(api_client_session):
    """Session-scoped bulk cleaner for test data."""
    yield BulkCleaner()
    # Can be used for final cleanup after all tests

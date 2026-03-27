"""Test helper utilities for common testing operations."""

import time
from typing import Callable, Any, Optional, Dict, List
import requests
from requests import Response
import logging


logger = logging.getLogger(__name__)


# ============================================================================
# Assertion Helpers
# ============================================================================

def assert_valid_response(
    response: Response,
    expected_status: int = 200,
    schema: Optional[Dict] = None
):
    """
    Assert response is valid with expected status.
    
    Args:
        response: Response object
        expected_status: Expected HTTP status code
        schema: Optional JSON schema to validate against
    
    Raises:
        AssertionError: If response is invalid
    """
    assert response.status_code == expected_status, (
        f"Expected status {expected_status}, got {response.status_code}. "
        f"Response: {response.text}"
    )
    
    # Validate JSON response
    try:
        data = response.json()
    except Exception as e:
        raise AssertionError(f"Response is not valid JSON: {e}")
    
    # Validate against schema if provided
    if schema:
        validate_schema(data, schema)


def assert_error_response(
    response: Response,
    expected_status: int,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None
):
    """
    Assert response is an error with expected details.
    
    Args:
        response: Response object
        expected_status: Expected error status code
        error_code: Optional expected error code
        error_message: Optional expected error message (partial match)
    
    Raises:
        AssertionError: If response doesn't match expectations
    """
    assert response.status_code == expected_status, (
        f"Expected error status {expected_status}, got {response.status_code}"
    )
    
    try:
        error_data = response.json()
    except Exception:
        raise AssertionError("Error response is not valid JSON")
    
    # Check for error field
    assert 'error' in error_data or 'message' in error_data, (
        f"Response missing error/message field: {error_data}"
    )
    
    # Validate error code if provided
    if error_code:
        actual_code = error_data.get('code') or error_data.get('error_code')
        assert actual_code == error_code, (
            f"Expected error code '{error_code}', got '{actual_code}'"
        )
    
    # Validate error message if provided
    if error_message:
        actual_message = error_data.get('message') or error_data.get('error')
        assert error_message in str(actual_message), (
            f"Expected error message containing '{error_message}', "
            f"got '{actual_message}'"
        )


def assert_response_time(response: Response, max_time_ms: int):
    """
    Assert response time is within acceptable range.
    
    Args:
        response: Response object
        max_time_ms: Maximum acceptable response time in milliseconds
    
    Raises:
        AssertionError: If response time exceeds max_time_ms
    """
    elapsed_ms = response.elapsed.total_seconds() * 1000
    assert elapsed_ms <= max_time_ms, (
        f"Response time {elapsed_ms:.0f}ms exceeds maximum {max_time_ms}ms"
    )


def assert_json_contains(actual: Dict, expected: Dict):
    """
    Assert actual JSON contains all expected fields and values.
    
    Args:
        actual: Actual JSON data
        expected: Expected fields and values
    
    Raises:
        AssertionError: If expected fields/values not found
    """
    for key, value in expected.items():
        assert key in actual, f"Missing field '{key}' in response"
        
        if isinstance(value, dict) and isinstance(actual[key], dict):
            assert_json_contains(actual[key], value)
        else:
            assert actual[key] == value, (
                f"Field '{key}': expected {value}, got {actual[key]}"
            )


def assert_list_contains(actual: List, expected_item: Dict, key: str = 'id'):
    """
    Assert list contains item matching expected values.
    
    Args:
        actual: List of items
        expected_item: Expected item fields
        key: Key to match items by
    
    Raises:
        AssertionError: If item not found in list
    """
    matching_items = [
        item for item in actual 
        if item.get(key) == expected_item.get(key)
    ]
    
    assert len(matching_items) > 0, (
        f"No item found with {key}={expected_item.get(key)}"
    )
    
    # Verify all expected fields match
    for item in matching_items:
        for k, v in expected_item.items():
            assert item.get(k) == v, (
                f"Item {key}={expected_item.get(key)}: "
                f"field '{k}' expected {v}, got {item.get(k)}"
            )


# ============================================================================
# Common Utilities
# ============================================================================

def wait_for_condition(
    condition: Callable[[], bool],
    timeout: int = 30,
    interval: float = 0.5,
    error_message: str = "Condition not met within timeout"
) -> bool:
    """
    Wait for condition to become true.
    
    Args:
        condition: Callable that returns True when condition is met
        timeout: Maximum time to wait in seconds
        interval: Check interval in seconds
        error_message: Error message if timeout is reached
    
    Returns:
        True if condition met
    
    Raises:
        TimeoutError: If condition not met within timeout
    """
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        try:
            if condition():
                return True
        except Exception as e:
            logger.debug(f"Condition check failed: {e}")
        
        time.sleep(interval)
    
    raise TimeoutError(error_message)


def retry_request(
    request_func: Callable[[], Response],
    max_attempts: int = 3,
    retry_status_codes: List[int] = None,
    delay: float = 1.0
) -> Response:
    """
    Retry request on failure.
    
    Args:
        request_func: Function that makes the request
        max_attempts: Maximum retry attempts
        retry_status_codes: Status codes to retry on (default: [429, 500, 502, 503])
        delay: Delay between retries in seconds
    
    Returns:
        Response object
    
    Raises:
        Exception: If all retries fail
    """
    if retry_status_codes is None:
        retry_status_codes = [429, 500, 502, 503, 504]
    
    last_exception = None
    
    for attempt in range(max_attempts):
        try:
            response = request_func()
            
            if response.status_code not in retry_status_codes:
                return response
            
            logger.warning(
                f"Request returned {response.status_code}, "
                f"retrying ({attempt + 1}/{max_attempts})"
            )
            
        except Exception as e:
            last_exception = e
            logger.warning(
                f"Request failed: {e}, "
                f"retrying ({attempt + 1}/{max_attempts})"
            )
        
        if attempt < max_attempts - 1:
            time.sleep(delay * (attempt + 1))  # Exponential backoff
    
    if last_exception:
        raise last_exception
    else:
        raise Exception(f"Request failed after {max_attempts} attempts")


def poll_until_status(
    get_resource_func: Callable[[], Response],
    expected_status: str,
    timeout: int = 60,
    interval: float = 2.0,
    status_field: str = 'status'
) -> Dict:
    """
    Poll resource until it reaches expected status.
    
    Args:
        get_resource_func: Function to get resource
        expected_status: Expected status value
        timeout: Maximum time to wait in seconds
        interval: Poll interval in seconds
        status_field: Field name containing status
    
    Returns:
        Resource data when expected status reached
    
    Raises:
        TimeoutError: If status not reached within timeout
    """
    def check_status():
        response = get_resource_func()
        if response.status_code == 200:
            data = response.json()
            return data.get(status_field) == expected_status
        return False
    
    wait_for_condition(
        check_status,
        timeout=timeout,
        interval=interval,
        error_message=f"Resource did not reach status '{expected_status}' within {timeout}s"
    )
    
    # Return final state
    response = get_resource_func()
    return response.json()


# ============================================================================
# Response Validators
# ============================================================================

def validate_schema(data: Any, schema: Dict):
    """
    Validate data against JSON schema.
    
    Args:
        data: Data to validate
        schema: JSON schema definition
    
    Raises:
        AssertionError: If validation fails
    """
    # Simple schema validation (can be enhanced with jsonschema library)
    if 'type' in schema:
        expected_type = schema['type']
        type_map = {
            'object': dict,
            'array': list,
            'string': str,
            'number': (int, float),
            'integer': int,
            'boolean': bool,
            'null': type(None)
        }
        
        python_type = type_map.get(expected_type)
        assert isinstance(data, python_type), (
            f"Expected type {expected_type}, got {type(data).__name__}"
        )
    
    if 'required' in schema and isinstance(data, dict):
        for field in schema['required']:
            assert field in data, f"Missing required field: {field}"
    
    if 'properties' in schema and isinstance(data, dict):
        for field, field_schema in schema['properties'].items():
            if field in data:
                validate_schema(data[field], field_schema)


def validate_response_schema(response: Response, schema: Dict):
    """
    Validate response body against schema.
    
    Args:
        response: Response object
        schema: JSON schema definition
    
    Raises:
        AssertionError: If validation fails
    """
    assert response.status_code == 200, (
        f"Expected status 200, got {response.status_code}"
    )
    
    data = response.json()
    validate_schema(data, schema)


def validate_pagination(
    response: Response,
    expected_page_size: Optional[int] = None,
    has_next: Optional[bool] = None
):
    """
    Validate pagination in response.
    
    Args:
        response: Response object
        expected_page_size: Expected page size
        has_next: Whether next page should exist
    
    Raises:
        AssertionError: If pagination is invalid
    """
    data = response.json()
    
    assert 'items' in data or 'results' in data or 'data' in data, (
        "Response missing items/results/data field"
    )
    
    items = data.get('items') or data.get('results') or data.get('data')
    
    if expected_page_size is not None:
        assert len(items) <= expected_page_size, (
            f"Page size {len(items)} exceeds expected {expected_page_size}"
        )
    
    if has_next is not None:
        has_next_page = data.get('has_next') or bool(data.get('next_page'))
        assert has_next_page == has_next, (
            f"Expected has_next={has_next}, got {has_next_page}"
        )


# ============================================================================
# Data Helpers
# ============================================================================

def extract_field(response: Response, field_path: str) -> Any:
    """
    Extract field from response using dot notation.
    
    Args:
        response: Response object
        field_path: Field path (e.g., 'data.user.id')
    
    Returns:
        Field value
    
    Example:
        user_id = extract_field(response, 'data.user.id')
    """
    data = response.json()
    
    for key in field_path.split('.'):
        if isinstance(data, dict):
            data = data.get(key)
        elif isinstance(data, list) and key.isdigit():
            data = data[int(key)]
        else:
            raise KeyError(f"Cannot access '{key}' in {type(data)}")
    
    return data


def compare_responses(response1: Response, response2: Response, ignore_fields: List[str] = None):
    """
    Compare two responses, optionally ignoring certain fields.
    
    Args:
        response1: First response
        response2: Second response
        ignore_fields: Fields to ignore in comparison
    
    Raises:
        AssertionError: If responses differ
    """
    if ignore_fields is None:
        ignore_fields = []
    
    data1 = response1.json()
    data2 = response2.json()
    
    def remove_ignored(obj, ignore):
        if isinstance(obj, dict):
            return {k: remove_ignored(v, ignore) for k, v in obj.items() if k not in ignore}
        elif isinstance(obj, list):
            return [remove_ignored(item, ignore) for item in obj]
        else:
            return obj
    
    data1_cleaned = remove_ignored(data1, ignore_fields)
    data2_cleaned = remove_ignored(data2, ignore_fields)
    
    assert data1_cleaned == data2_cleaned, (
        f"Responses differ:\n"
        f"Response 1: {data1_cleaned}\n"
        f"Response 2: {data2_cleaned}"
    )

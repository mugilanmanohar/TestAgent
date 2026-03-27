"""Enhanced error handling with retry logic and circuit breaker."""

import time
import logging
from typing import Callable, Any, Optional, Type
from functools import wraps
from enum import Enum


logger = logging.getLogger(__name__)


class FailureCategory(str, Enum):
    """Categorizes failures for better analysis."""
    INFRASTRUCTURE = "infrastructure"  # Network, timeout, connection
    VALIDATION = "validation"          # Schema, contract validation
    TEST_BUG = "test_bug"              # Bug in test code
    API_BUG = "api_bug"                # Bug in API
    CONFIGURATION = "configuration"     # Config issues
    TRANSIENT = "transient"            # Temporary issues (retry)
    UNKNOWN = "unknown"


class RetryConfig:
    """Configuration for retry behavior."""
    
    def __init__(
        self,
        max_attempts: int = 3,
        initial_delay: float = 1.0,
        max_delay: float = 30.0,
        exponential_base: float = 2.0,
        jitter: bool = True
    ):
        """
        Initialize retry configuration.
        
        Args:
            max_attempts: Maximum number of retry attempts
            initial_delay: Initial delay in seconds
            max_delay: Maximum delay between retries
            exponential_base: Base for exponential backoff
            jitter: Whether to add random jitter to delays
        """
        self.max_attempts = max_attempts
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter


def retry_with_backoff(
    config: RetryConfig = None,
    retryable_exceptions: tuple = (Exception,),
    on_retry: Optional[Callable] = None
):
    """
    Decorator for retrying functions with exponential backoff.
    
    Args:
        config: Retry configuration
        retryable_exceptions: Tuple of exception types to retry
        on_retry: Optional callback called on each retry
    
    Returns:
        Decorated function
    """
    if config is None:
        config = RetryConfig()
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(1, config.max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                
                except retryable_exceptions as e:
                    last_exception = e
                    
                    if attempt == config.max_attempts:
                        logger.error(
                            f"{func.__name__} failed after {config.max_attempts} attempts: {str(e)}"
                        )
                        raise
                    
                    # Calculate delay with exponential backoff
                    delay = min(
                        config.initial_delay * (config.exponential_base ** (attempt - 1)),
                        config.max_delay
                    )
                    
                    # Add jitter if enabled
                    if config.jitter:
                        import random
                        delay *= (0.5 + random.random())
                    
                    logger.warning(
                        f"{func.__name__} attempt {attempt}/{config.max_attempts} failed: {str(e)}. "
                        f"Retrying in {delay:.2f}s..."
                    )
                    
                    # Call retry callback if provided
                    if on_retry:
                        on_retry(attempt, e, delay)
                    
                    time.sleep(delay)
                
                except Exception as e:
                    # Non-retryable exception
                    logger.error(f"{func.__name__} failed with non-retryable error: {str(e)}")
                    raise
            
            # Should never reach here, but just in case
            raise last_exception
        
        return wrapper
    return decorator


class CircuitBreaker:
    """Circuit breaker pattern for preventing cascading failures."""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        expected_exception: Type[Exception] = Exception
    ):
        """
        Initialize circuit breaker.
        
        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Time in seconds before attempting recovery
            expected_exception: Exception type that triggers circuit
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
    
    def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Call function with circuit breaker protection.
        
        Args:
            func: Function to call
            *args: Positional arguments
            **kwargs: Keyword arguments
        
        Returns:
            Function result
        
        Raises:
            Exception if circuit is open
        """
        if self.state == "OPEN":
            if self._should_attempt_reset():
                self.state = "HALF_OPEN"
                logger.info(f"Circuit breaker entering HALF_OPEN state")
            else:
                raise Exception(
                    f"Circuit breaker is OPEN. "
                    f"Too many failures ({self.failure_count}). "
                    f"Try again after recovery timeout."
                )
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        
        except self.expected_exception as e:
            self._on_failure()
            raise
    
    def _on_success(self):
        """Handle successful call."""
        if self.state == "HALF_OPEN":
            logger.info(f"Circuit breaker reset to CLOSED state")
        
        self.failure_count = 0
        self.state = "CLOSED"
    
    def _on_failure(self):
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"
            logger.warning(
                f"Circuit breaker opened after {self.failure_count} failures"
            )
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self.last_failure_time is None:
            return False
        
        return (time.time() - self.last_failure_time) >= self.recovery_timeout
    
    def reset(self):
        """Manually reset circuit breaker."""
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"
        logger.info("Circuit breaker manually reset")


def categorize_exception(exception: Exception) -> FailureCategory:
    """
    Categorize exception into failure type.
    
    Args:
        exception: Exception to categorize
    
    Returns:
        Failure category
    """
    import requests
    
    exception_name = type(exception).__name__
    exception_msg = str(exception).lower()
    
    # Infrastructure failures
    if isinstance(exception, (
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
        ConnectionError,
        TimeoutError
    )):
        return FailureCategory.INFRASTRUCTURE
    
    # Validation failures
    if 'validation' in exception_msg or 'schema' in exception_msg:
        return FailureCategory.VALIDATION
    
    # Configuration failures
    if 'config' in exception_msg or 'setting' in exception_msg:
        return FailureCategory.CONFIGURATION
    
    # HTTP status code based categorization
    if isinstance(exception, requests.exceptions.HTTPError):
        status_code = exception.response.status_code
        
        if 500 <= status_code < 600:
            return FailureCategory.API_BUG
        elif status_code == 429:  # Rate limit
            return FailureCategory.TRANSIENT
        elif 400 <= status_code < 500:
            return FailureCategory.TEST_BUG  # Likely test issue
    
    return FailureCategory.UNKNOWN


def get_error_context(exception: Exception) -> dict:
    """
    Get detailed context about an error.
    
    Args:
        exception: Exception to analyze
    
    Returns:
        Dictionary with error context
    """
    import traceback
    
    context = {
        'type': type(exception).__name__,
        'message': str(exception),
        'category': categorize_exception(exception).value,
        'traceback': traceback.format_exc(),
        'retryable': is_retryable(exception)
    }
    
    # Add HTTP-specific context
    if hasattr(exception, 'response'):
        response = exception.response
        context['http'] = {
            'status_code': response.status_code,
            'reason': response.reason,
            'url': response.url,
            'headers': dict(response.headers),
            'body': response.text[:500] if hasattr(response, 'text') else None
        }
    
    return context


def is_retryable(exception: Exception) -> bool:
    """
    Determine if an exception is retryable.
    
    Args:
        exception: Exception to check
    
    Returns:
        True if retryable, False otherwise
    """
    category = categorize_exception(exception)
    
    # Infrastructure and transient failures are retryable
    return category in [FailureCategory.INFRASTRUCTURE, FailureCategory.TRANSIENT]

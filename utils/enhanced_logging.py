"""Enhanced logging with correlation IDs and structured context."""

import logging
import json
import time
from typing import Dict, Any, Optional
from contextvars import ContextVar
from datetime import datetime


# Context variable for correlation ID (thread-safe)
correlation_id_var: ContextVar[Optional[str]] = ContextVar('correlation_id', default=None)
request_context_var: ContextVar[Dict[str, Any]] = ContextVar('request_context', default={})


class StructuredFormatter(logging.Formatter):
    """Formatter that outputs structured JSON logs."""
    
    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON."""
        log_data = {
            'timestamp': datetime.fromtimestamp(record.created).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # Add correlation ID if available
        correlation_id = correlation_id_var.get()
        if correlation_id:
            log_data['correlation_id'] = correlation_id
        
        # Add request context if available
        context = request_context_var.get()
        if context:
            log_data['context'] = context
        
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = {
                'type': record.exc_info[0].__name__,
                'message': str(record.exc_info[1]),
                'traceback': self.formatException(record.exc_info)
            }
        
        # Add extra fields
        if hasattr(record, 'extra_fields'):
            log_data.update(record.extra_fields)
        
        return json.dumps(log_data)


class CorrelationIDFilter(logging.Filter):
    """Filter that adds correlation ID to log records."""
    
    def filter(self, record: logging.LogRecord) -> bool:
        """Add correlation ID to record."""
        record.correlation_id = correlation_id_var.get() or 'N/A'
        return True


class TimingLogger:
    """Context manager for logging execution timing."""
    
    def __init__(self, logger: logging.Logger, operation: str, level: int = logging.INFO):
        """
        Initialize timing logger.
        
        Args:
            logger: Logger instance
            operation: Description of the operation
            level: Log level
        """
        self.logger = logger
        self.operation = operation
        self.level = level
        self.start_time = None
        self.end_time = None
    
    def __enter__(self):
        """Start timing."""
        self.start_time = time.time()
        self.logger.log(self.level, f"Starting: {self.operation}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """End timing and log duration."""
        self.end_time = time.time()
        duration = self.end_time - self.start_time
        
        if exc_type is None:
            self.logger.log(
                self.level,
                f"Completed: {self.operation} (duration: {duration:.2f}s)"
            )
        else:
            self.logger.error(
                f"Failed: {self.operation} after {duration:.2f}s - {exc_val}"
            )
        
        return False  # Don't suppress exceptions
    
    @property
    def duration(self) -> float:
        """Get duration in seconds."""
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0


class ContextLogger:
    """Logger with automatic context management."""
    
    def __init__(self, logger: logging.Logger):
        """
        Initialize context logger.
        
        Args:
            logger: Base logger instance
        """
        self.logger = logger
    
    def set_correlation_id(self, correlation_id: str):
        """Set correlation ID for current context."""
        correlation_id_var.set(correlation_id)
    
    def set_context(self, **kwargs):
        """Set context fields for logging."""
        current_context = request_context_var.get() or {}
        current_context.update(kwargs)
        request_context_var.set(current_context)
    
    def clear_context(self):
        """Clear all context."""
        correlation_id_var.set(None)
        request_context_var.set({})
    
    def log_with_context(self, level: int, message: str, **extra_fields):
        """
        Log message with extra context fields.
        
        Args:
            level: Log level
            message: Log message
            **extra_fields: Additional fields to include
        """
        # Create log record with extra fields
        extra = {'extra_fields': extra_fields}
        self.logger.log(level, message, extra=extra)
    
    def info(self, message: str, **extra_fields):
        """Log info message with context."""
        self.log_with_context(logging.INFO, message, **extra_fields)
    
    def debug(self, message: str, **extra_fields):
        """Log debug message with context."""
        self.log_with_context(logging.DEBUG, message, **extra_fields)
    
    def warning(self, message: str, **extra_fields):
        """Log warning message with context."""
        self.log_with_context(logging.WARNING, message, **extra_fields)
    
    def error(self, message: str, **extra_fields):
        """Log error message with context."""
        self.log_with_context(logging.ERROR, message, **extra_fields)
    
    def log_api_request(
        self,
        method: str,
        url: str,
        headers: Dict[str, str] = None,
        payload: Any = None,
        duration: float = None
    ):
        """
        Log API request details.
        
        Args:
            method: HTTP method
            url: Request URL
            headers: Request headers
            payload: Request payload
            duration: Request duration in seconds
        """
        self.info(
            f"API Request: {method} {url}",
            method=method,
            url=url,
            headers=headers,
            payload=payload if isinstance(payload, dict) else str(payload)[:200],
            duration=duration
        )
    
    def log_api_response(
        self,
        status_code: int,
        url: str,
        headers: Dict[str, str] = None,
        body: Any = None,
        duration: float = None
    ):
        """
        Log API response details.
        
        Args:
            status_code: HTTP status code
            url: Request URL
            headers: Response headers
            body: Response body
            duration: Response time in seconds
        """
        level = logging.INFO if 200 <= status_code < 300 else logging.WARNING
        
        self.log_with_context(
            level,
            f"API Response: {status_code} from {url}",
            status_code=status_code,
            url=url,
            headers=headers,
            body=body if isinstance(body, dict) else str(body)[:200],
            duration=duration
        )
    
    def log_test_execution(
        self,
        test_id: str,
        test_name: str,
        status: str,
        duration: float = None,
        error: str = None
    ):
        """
        Log test execution result.
        
        Args:
            test_id: Test case ID
            test_name: Test name
            status: Test status (passed/failed/skipped)
            duration: Test duration
            error: Error message if failed
        """
        level = logging.INFO if status == 'passed' else logging.ERROR
        
        self.log_with_context(
            level,
            f"Test {status.upper()}: {test_name}",
            test_id=test_id,
            test_name=test_name,
            status=status,
            duration=duration,
            error=error
        )


def setup_logging(
    log_level: str = "INFO",
    log_file: str = None,
    enable_json: bool = False,
    enable_correlation: bool = True
) -> ContextLogger:
    """
    Setup logging configuration.
    
    Args:
        log_level: Logging level
        log_file: Optional log file path
        enable_json: Whether to use JSON formatter
        enable_correlation: Whether to enable correlation ID tracking
    
    Returns:
        Configured ContextLogger instance
    """
    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # Remove existing handlers
    root_logger.handlers.clear()
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, log_level.upper()))
    
    if enable_json:
        console_formatter = StructuredFormatter()
    else:
        console_formatter = logging.Formatter(
            '%(asctime)s [%(levelname)8s] [%(correlation_id)s] [%(name)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    
    console_handler.setFormatter(console_formatter)
    
    if enable_correlation:
        console_handler.addFilter(CorrelationIDFilter())
    
    root_logger.addHandler(console_handler)
    
    # File handler if specified
    if log_file:
        from pathlib import Path
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)  # More verbose in file
        
        if enable_json:
            file_formatter = StructuredFormatter()
        else:
            file_formatter = logging.Formatter(
                '%(asctime)s [%(levelname)8s] [%(correlation_id)s] [%(name)s] (%(filename)s:%(lineno)d) %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        
        file_handler.setFormatter(file_formatter)
        
        if enable_correlation:
            file_handler.addFilter(CorrelationIDFilter())
        
        root_logger.addHandler(file_handler)
    
    # Return context logger
    return ContextLogger(root_logger)

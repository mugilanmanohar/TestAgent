"""Performance testing utilities for API load testing."""

import time
from typing import Callable, Dict, Any, List, Optional
from dataclasses import dataclass
from statistics import mean, median, stdev
import pytest
from utils.api_client import APIClient


@dataclass
class PerformanceMetrics:
    """Performance test metrics."""
    total_requests: int
    successful_requests: int
    failed_requests: int
    avg_response_time_ms: float
    median_response_time_ms: float
    min_response_time_ms: float
    max_response_time_ms: float
    std_dev_ms: float
    requests_per_second: float
    p95_response_time_ms: float
    p99_response_time_ms: float
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'total_requests': self.total_requests,
            'successful_requests': self.successful_requests,
            'failed_requests': self.failed_requests,
            'success_rate': f"{(self.successful_requests / self.total_requests * 100):.2f}%",
            'avg_response_time_ms': round(self.avg_response_time_ms, 2),
            'median_response_time_ms': round(self.median_response_time_ms, 2),
            'min_response_time_ms': round(self.min_response_time_ms, 2),
            'max_response_time_ms': round(self.max_response_time_ms, 2),
            'std_dev_ms': round(self.std_dev_ms, 2),
            'requests_per_second': round(self.requests_per_second, 2),
            'p95_response_time_ms': round(self.p95_response_time_ms, 2),
            'p99_response_time_ms': round(self.p99_response_time_ms, 2)
        }


class PerformanceTester:
    """Performance testing utility."""
    
    @staticmethod
    def load_test(
        request_func: Callable[[], Any],
        num_requests: int = 100,
        max_time_ms: Optional[int] = None,
        min_rps: Optional[float] = None
    ) -> PerformanceMetrics:
        """
        Run load test on endpoint.
        
        Args:
            request_func: Function that makes the request
            num_requests: Number of requests to make
            max_time_ms: Maximum acceptable average response time
            min_rps: Minimum acceptable requests per second
        
        Returns:
            Performance metrics
        """
        response_times = []
        successful = 0
        failed = 0
        
        start_time = time.time()
        
        for _ in range(num_requests):
            req_start = time.time()
            try:
                response = request_func()
                req_duration = (time.time() - req_start) * 1000
                response_times.append(req_duration)
                
                if hasattr(response, 'status_code') and 200 <= response.status_code < 300:
                    successful += 1
                else:
                    failed += 1
            except Exception as e:
                failed += 1
                print(f"Request failed: {e}")
        
        total_duration = time.time() - start_time
        
        # Calculate metrics
        sorted_times = sorted(response_times)
        p95_index = int(len(sorted_times) * 0.95)
        p99_index = int(len(sorted_times) * 0.99)
        
        metrics = PerformanceMetrics(
            total_requests=num_requests,
            successful_requests=successful,
            failed_requests=failed,
            avg_response_time_ms=mean(response_times) if response_times else 0,
            median_response_time_ms=median(response_times) if response_times else 0,
            min_response_time_ms=min(response_times) if response_times else 0,
            max_response_time_ms=max(response_times) if response_times else 0,
            std_dev_ms=stdev(response_times) if len(response_times) > 1 else 0,
            requests_per_second=num_requests / total_duration if total_duration > 0 else 0,
            p95_response_time_ms=sorted_times[p95_index] if sorted_times else 0,
            p99_response_time_ms=sorted_times[p99_index] if sorted_times else 0
        )
        
        # Validate thresholds
        if max_time_ms and metrics.avg_response_time_ms > max_time_ms:
            raise AssertionError(
                f"Average response time {metrics.avg_response_time_ms:.0f}ms "
                f"exceeds maximum {max_time_ms}ms"
            )
        
        if min_rps and metrics.requests_per_second < min_rps:
            raise AssertionError(
                f"Requests per second {metrics.requests_per_second:.2f} "
                f"below minimum {min_rps}"
            )
        
        return metrics
    
    @staticmethod
    def benchmark_endpoint(
        api_client: APIClient,
        endpoint: str,
        method: str = "GET",
        json_data: Optional[Dict] = None,
        num_requests: int = 50
    ) -> PerformanceMetrics:
        """
        Benchmark specific endpoint.
        
        Args:
            api_client: API client instance
            endpoint: Endpoint to benchmark
            method: HTTP method
            json_data: Request body for POST/PUT
            num_requests: Number of requests
        
        Returns:
            Performance metrics
        """
        def make_request():
            if method == "GET":
                return api_client.get(endpoint)
            elif method == "POST":
                return api_client.post(endpoint, json=json_data)
            elif method == "PUT":
                return api_client.put(endpoint, json=json_data)
            elif method == "DELETE":
                return api_client.delete(endpoint)
            else:
                raise ValueError(f"Unsupported method: {method}")
        
        return PerformanceTester.load_test(make_request, num_requests)


# ============================================================================
# pytest Fixtures
# ============================================================================

@pytest.fixture
def performance_tester():
    """Fixture providing performance tester."""
    return PerformanceTester()


@pytest.fixture
def assert_performance():
    """
    Fixture for performance assertions.
    
    Usage:
        def test_fast_endpoint(api_client, assert_performance):
            response = api_client.get('/health')
            assert_performance(response, max_time_ms=100)
    """
    def _assert(response, max_time_ms: int):
        elapsed_ms = response.elapsed.total_seconds() * 1000
        assert elapsed_ms <= max_time_ms, (
            f"Response time {elapsed_ms:.0f}ms exceeds maximum {max_time_ms}ms"
        )
    
    return _assert

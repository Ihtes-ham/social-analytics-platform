# analytics/performance.py
import time
import logging
from functools import wraps
from django.db import connection, reset_queries
from django.core.cache import cache

logger = logging.getLogger(__name__)


def query_debugger(func):
    """Decorator to debug database queries"""

    @wraps(func)
    def inner_func(*args, **kwargs):
        reset_queries()

        start_queries = len(connection.queries)
        start_time = time.perf_counter()

        result = func(*args, **kwargs)

        end_time = time.perf_counter()
        end_queries = len(connection.queries)

        logger.info(f"Function: {func.__name__}")
        logger.info(f"Number of Queries: {end_queries - start_queries}")
        logger.info(f"Finished in: {(end_time - start_time):.2f}s")

        return result

    return inner_func


class PerformanceMonitor:
    """Monitor performance of key operations"""

    @staticmethod
    def track_operation(operation_name: str):
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                start_time = time.time()
                result = func(*args, **kwargs)
                execution_time = time.time() - start_time

                # Log slow operations
                if execution_time > 1.0:  # More than 1 second
                    logger.warning(f"SLOW OPERATION: {operation_name} took {execution_time:.2f}s")

                # Track performance metrics in cache
                cache_key = f"perf:{operation_name}"
                history = cache.get(cache_key, [])
                history.append(execution_time)
                # Keep only last 100 measurements
                history = history[-100:]
                cache.set(cache_key, history, 3600)

                return result

            return wrapper

        return decorator

    @staticmethod
    def get_performance_stats(operation_name: str):
        """Get performance statistics for an operation"""
        history = cache.get(f"perf:{operation_name}", [])
        if not history:
            return None

        return {
            'operation': operation_name,
            'count': len(history),
            'avg_time': sum(history) / len(history),
            'max_time': max(history),
            'min_time': min(history),
            'p95_time': sorted(history)[int(len(history) * 0.95)],
        }


def optimize_dataframe_operations(df):
    """Optimize pandas DataFrame operations for better performance"""
    if df.empty:
        return df

    # Optimize memory usage
    for col in df.columns:
        if df[col].dtype == 'object':
            # Convert object columns to category if they have low cardinality
            if df[col].nunique() / len(df) < 0.5:
                df[col] = df[col].astype('category')
        elif df[col].dtype in ['int64', 'float64']:
            # Downcast numeric columns
            df[col] = pd.to_numeric(df[col], downcast='integer' if 'int' in str(df[col].dtype) else 'float')

    return df
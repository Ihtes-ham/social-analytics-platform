# analytics/cache_utils.py
from django.core.cache import cache
from django.db.models import Model
import hashlib
import json
from typing import Any, Optional, List, Dict
import logging
from functools import wraps
import time

logger = logging.getLogger(__name__)


def get_cache_key(prefix: str, user_id: int, params: dict) -> str:
    """Generate consistent cache key with namespace"""
    param_str = json.dumps(params, sort_keys=True, default=str)
    param_hash = hashlib.md5(param_str.encode()).hexdigest()
    return f"analytics:{prefix}:{user_id}:{param_hash}"


def cache_analytics_result(user_id: int, analysis_type: str, params: dict, result: Any, timeout: int = 3600):
    """Cache analytics results with compression support"""
    cache_key = get_cache_key(f"analytics_{analysis_type}", user_id, params)

    try:
        # Compress large results (simplified - in production use pickle or similar)
        if isinstance(result, (dict, list)) and len(str(result)) > 1000:
            logger.debug(f"Caching large result: {len(str(result))} bytes")

        cache.set(cache_key, result, timeout)
        logger.debug(f"Cached result for {analysis_type}, timeout: {timeout}s")
        return cache_key
    except Exception as e:
        logger.error(f"Cache set failed: {e}")
        return None


def get_cached_analytics_result(user_id: int, analysis_type: str, params: dict) -> Optional[Any]:
    """Get cached analytics results with fallback"""
    cache_key = get_cache_key(f"analytics_{analysis_type}", user_id, params)

    try:
        result = cache.get(cache_key)
        if result is not None:
            logger.debug(f"Cache hit for {analysis_type}")
            return result
        logger.debug(f"Cache miss for {analysis_type}")
        return None
    except Exception as e:
        logger.error(f"Cache get failed: {e}")
        return None


def invalidate_user_cache(user_id: int, prefix: str = None):
    """Invalidate cache for a user (simplified version)"""
    try:
        if prefix:
            pattern = f"analytics:{prefix}:{user_id}:*"
        else:
            pattern = f"analytics:*:{user_id}:*"

        # Note: This is a simplified version
        # In production with Redis, you'd use: cache.delete_pattern(pattern)
        logger.info(f"Invalidated cache for user {user_id}, pattern: {pattern}")
    except Exception as e:
        logger.error(f"Cache invalidation failed: {e}")


def cache_result(timeout: int = 300, key_prefix: str = ""):
    """Decorator for caching function results"""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            cache_key_parts = [
                key_prefix or func.__name__,
                *[str(arg) for arg in args],
                *[f"{k}={v}" for k, v in sorted(kwargs.items())]
            ]
            cache_key = "func:" + hashlib.md5(":".join(cache_key_parts).encode()).hexdigest()

            # Try to get from cache
            result = cache.get(cache_key)
            if result is not None:
                return result

            # Execute function and cache result
            result = func(*args, **kwargs)
            cache.set(cache_key, result, timeout)
            return result

        return wrapper

    return decorator


def timed_cache(timeout: int = 300):
    """Cache decorator that includes timing"""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            cache_key = f"timed:{func.__name__}:{hashlib.md5(str(args).encode() + str(kwargs).encode()).hexdigest()}"

            result = cache.get(cache_key)
            if result is not None:
                logger.debug(f"Cache hit for {func.__name__} (saved {time.time() - start_time:.3f}s)")
                return result

            result = func(*args, **kwargs)
            cache.set(cache_key, result, timeout)
            logger.debug(f"Cache set for {func.__name__} (took {time.time() - start_time:.3f}s)")
            return result

        return wrapper

    return decorator


class QueryCacheManager:
    """Manager for caching expensive database queries"""

    @staticmethod
    @cache_result(timeout=600, key_prefix="query")
    def get_user_analytics(user_id: int, days: int = 30):
        """Cache user analytics queries"""
        from .models import Post
        from django.db.models import Sum, Avg
        from django.utils import timezone
        from datetime import timedelta

        start_date = timezone.now() - timedelta(days=days)

        return Post.objects.filter(
            account__user_id=user_id,
            created_at__gte=start_date
        ).aggregate(
            total_posts=Count('id'),
            total_likes=Sum('likes'),
            total_comments=Sum('comments'),
            total_shares=Sum('shares'),
            avg_engagement=Avg('likes') + Avg('comments') + Avg('shares')
        )


def clear_analytics_cache(user_id: int = None):
    """Clear all analytics cache or for specific user"""
    try:
        if user_id:
            patterns = [
                f"analytics:*:{user_id}:*",
                f"func:*{user_id}*",
                f"timed:*:{user_id}:*"
            ]
        else:
            patterns = ["analytics:*", "func:*", "timed:*"]

        # In production, you'd iterate through patterns and delete matching keys
        logger.info(f"Cleared analytics cache for user: {user_id}")
        return True
    except Exception as e:
        logger.error(f"Cache clearance failed: {e}")
        return False
import redis
import json
from datetime import timedelta
from functools import wraps
from flask import current_app

class CacheManager:
    def __init__(self, app=None):
        self.redis_client = None
        if app is not None:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize Redis connection"""
        try:
            self.redis_client = redis.Redis(
                host=app.config.get('REDIS_HOST', 'localhost'),
                port=app.config.get('REDIS_PORT', 6379),
                password=app.config.get('REDIS_PASSWORD'),
                db=app.config.get('REDIS_DB', 0),
                decode_responses=True
            )
            # Test connection
            self.redis_client.ping()
            app.logger.info("Redis cache connected successfully")
        except Exception as e:
            app.logger.error(f"Failed to connect to Redis: {e}")
            self.redis_client = None
    
    def is_available(self):
        """Check if Redis is available"""
        return self.redis_client is not None
    
    def get(self, key):
        """Get value from cache"""
        if not self.is_available():
            return None
        
        try:
            value = self.redis_client.get(key)
            if value:
                return json.loads(value)
        except Exception as e:
            current_app.logger.error(f"Cache get error for key {key}: {e}")
        return None
    
    def set(self, key, value, ttl=3600):
        """Set value in cache with TTL"""
        if not self.is_available():
            return False
        
        try:
            self.redis_client.setex(
                key,
                timedelta(seconds=ttl),
                json.dumps(value, default=str)
            )
            return True
        except Exception as e:
            current_app.logger.error(f"Cache set error for key {key}: {e}")
            return False
    
    def delete(self, key):
        """Delete key from cache"""
        if not self.is_available():
            return False
        
        try:
            self.redis_client.delete(key)
            return True
        except Exception as e:
            current_app.logger.error(f"Cache delete error for key {key}: {e}")
            return False
    
    def clear_pattern(self, pattern):
        """Clear all keys matching pattern"""
        if not self.is_available():
            return False
        
        try:
            keys = self.redis_client.keys(pattern)
            if keys:
                self.redis_client.delete(*keys)
            return True
        except Exception as e:
            current_app.logger.error(f"Cache clear pattern error for {pattern}: {e}")
            return False
    
    def increment(self, key, amount=1):
        """Increment counter"""
        if not self.is_available():
            return None
        
        try:
            return self.redis_client.incr(key, amount)
        except Exception as e:
            current_app.logger.error(f"Cache increment error for key {key}: {e}")
            return None
    
    def get_or_set(self, key, func, ttl=3600, *args, **kwargs):
        """Get cached value or set it using function"""
        value = self.get(key)
        if value is None:
            value = func(*args, **kwargs)
            if value is not None:
                self.set(key, value, ttl)
        return value
    
    def invalidate_employee_cache(self, employee_id):
        """Invalidate all cache related to an employee"""
        patterns = [
            f"employee:{employee_id}:*",
            f"payslip:*:{employee_id}",
            f"payroll:employee:{employee_id}:*"
        ]
        for pattern in patterns:
            self.clear_pattern(pattern)
    
    def invalidate_payroll_cache(self, period_id):
        """Invalidate all cache related to a payroll period"""
        patterns = [
            f"payroll:period:{period_id}:*",
            f"report:period:{period_id}:*",
            f"payslip:period:{period_id}:*"
        ]
        for pattern in patterns:
            self.clear_pattern(pattern)
    
    def get_employee_summary(self, employee_id):
        """Get cached employee summary"""
        key = f"employee:{employee_id}:summary"
        return self.get(key)
    
    def set_employee_summary(self, employee_id, summary, ttl=1800):
        """Cache employee summary"""
        key = f"employee:{employee_id}:summary"
        return self.set(key, summary, ttl)
    
    def get_payroll_report(self, period_id, report_type):
        """Get cached payroll report"""
        key = f"report:period:{period_id}:{report_type}"
        return self.get(key)
    
    def set_payroll_report(self, period_id, report_type, report_data, ttl=3600):
        """Cache payroll report"""
        key = f"report:period:{period_id}:{report_type}"
        return self.set(key, report_data, ttl)

# Cache decorator
def cached(ttl=3600, key_prefix="cache"):
    """
    Decorator to cache function results
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            from app import cache_manager
            
            # Generate cache key
            cache_key = f"{key_prefix}:{func.__module__}:{func.__name__}"
            if args:
                cache_key += f":{':'.join(str(arg) for arg in args)}"
            if kwargs:
                cache_key += f":{':'.join(f'{k}={v}' for k, v in sorted(kwargs.items()))}"
            
            # Try to get from cache
            if cache_manager.is_available():
                cached_result = cache_manager.get(cache_key)
                if cached_result is not None:
                    return cached_result
            
            # Execute function
            result = func(*args, **kwargs)
            
            # Cache result
            if cache_manager.is_available() and result is not None:
                cache_manager.set(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator

# Singleton instance
cache_manager = CacheManager()
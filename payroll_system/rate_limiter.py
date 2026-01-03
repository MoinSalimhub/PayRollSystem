from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import current_user
import redis

def get_limiter_key():
    """
    Get rate limit key based on user authentication
    """
    if current_user.is_authenticated:
        return f"user:{current_user.id}"
    return get_remote_address()

def setup_rate_limiter(app):
    """
    Setup rate limiting for the application
    """
    limiter = Limiter(
        app=app,
        key_func=get_limiter_key,
        default_limits=[app.config.get('RATELIMIT_DEFAULT', '200 per day')],
        storage_uri=app.config.get('RATELIMIT_STORAGE_URL', 'memory://'),
        strategy="fixed-window",
        on_breach=_rate_limit_exceeded
    )
    
    return limiter

def _rate_limit_exceeded(request_limit):
    """
    Custom handler for rate limit exceeded
    """
    from flask import jsonify, make_response
    
    response = make_response(
        jsonify({
            'error': 'Rate limit exceeded',
            'message': f'Too many requests. Limit: {request_limit.limit}',
            'retry_after': request_limit.reset_at
        }),
        429
    )
    response.headers['Retry-After'] = request_limit.reset_at
    response.headers['X-RateLimit-Limit'] = request_limit.limit
    response.headers['X-RateLimit-Remaining'] = 0
    response.headers['X-RateLimit-Reset'] = request_limit.reset_at
    
    return response

# Rate limit decorators
def api_rate_limit(limit="100 per hour"):
    """
    Decorator for API rate limiting
    """
    from flask_limiter import Limiter
    from flask import current_app
    
    def decorator(func):
        if not hasattr(current_app, 'limiter'):
            return func
        
        return current_app.limiter.limit(limit)(func)
    return decorator

def admin_rate_limit(limit="1000 per day"):
    """
    Higher rate limit for admin users
    """
    def decorator(func):
        from functools import wraps
        
        @wraps(func)
        def wrapper(*args, **kwargs):
            from flask_login import current_user
            
            if current_user.is_authenticated and current_user.is_admin():
                # Admin users get higher limits
                current_app.limiter.limit("1000 per day")(func)
            else:
                current_app.limiter.limit("100 per day")(func)
            
            return func(*args, **kwargs)
        return wrapper
    return decorator

class RateLimitManager:
    def __init__(self, app=None):
        self.limiter = None
        if app:
            self.init_app(app)
    
    def init_app(self, app):
        self.limiter = setup_rate_limiter(app)
    
    def get_rate_limit_info(self, endpoint):
        """
        Get rate limit information for an endpoint
        """
        if not self.limiter:
            return None
        
        limits = self.limiter.limit_manager.limit_for_route(endpoint)
        if limits:
            return {
                'limit': limits[0].limit,
                'window': limits[0].get_expiry(),
                'scope': limits[0].scope
            }
        return None
    
    def get_user_limits(self, user_id):
        """
        Get rate limit information for a specific user
        """
        if not self.limiter:
            return None
        
        # This would require custom implementation based on storage
        # For Redis, we can check keys
        try:
            import redis
            redis_client = redis.from_url(current_app.config['RATELIMIT_STORAGE_URL'])
            
            pattern = f"LIMITER/*/user:{user_id}/*"
            keys = redis_client.keys(pattern)
            
            return {
                'active_limits': len(keys),
                'keys': keys[:10]  # First 10 keys only
            }
        except Exception as e:
            current_app.logger.error(f"Error getting user limits: {e}")
            return None
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Rate limits are counted per client IP address, in memory.
limiter = Limiter(key_func=get_remote_address, default_limits=[], storage_uri='memory://')

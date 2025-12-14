"""
AmoCRM API Client
Модуль для работы с AmoCRM через session cookies
"""

from .auth import get_session, authorize, is_session_valid
from .api import AmoCRMAPI

__all__ = [
    'get_session',
    'authorize', 
    'is_session_valid',
    'AmoCRMAPI'
]

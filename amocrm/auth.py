"""
🔐 Модуль авторизации AmoCRM
Управление сессией через cookies с автообновлением
"""

import requests
import time
from threading import Lock
from typing import Optional

import sys
sys.path.insert(0, '..')
from config import BASE_URL, LOGIN, PASSWORD, SESSION_TIMEOUT


# ===== ГЛОБАЛЬНОЕ СОСТОЯНИЕ СЕССИИ =====

_session: Optional[requests.Session] = None
_last_auth_time: float = 0
_session_lock = Lock()


def is_session_valid() -> bool:
    """Проверяет, валидна ли текущая сессия"""
    global _session, _last_auth_time
    
    if _session is None:
        return False
    
    elapsed = time.time() - _last_auth_time
    return elapsed < SESSION_TIMEOUT


def authorize(force: bool = False) -> Optional[requests.Session]:
    """
    Авторизуется в AmoCRM и возвращает сессию.
    
    Args:
        force: Принудительная переавторизация
        
    Returns:
        requests.Session или None при ошибке
    """
    global _session, _last_auth_time
    
    # Быстрая проверка без блокировки
    if not force and is_session_valid():
        return _session
    
    with _session_lock:
        # Повторная проверка после получения блокировки
        if not force and is_session_valid():
            return _session
        
        print("🔐 Авторизация в AmoCRM...")
        
        if not LOGIN or not PASSWORD:
            print("❌ Не заданы LOGIN и PASSWORD")
            return None
        
        # Создаём новую сессию
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        
        try:
            # 1. Получаем CSRF токен
            r = session.get(f"{BASE_URL}/", timeout=10)
            csrf_token = session.cookies.get('csrf_token')
            
            if not csrf_token:
                print("❌ Не удалось получить CSRF токен")
                return None
            
            # 2. Авторизуемся
            auth_data = {
                "csrf_token": csrf_token,
                "username": LOGIN,
                "password": PASSWORD,
                "temporary_auth": "N"
            }
            
            auth_headers = {
                "Content-Type": "application/json",
                "X-Requested-With": "XMLHttpRequest",
                "Origin": BASE_URL,
                "Referer": f"{BASE_URL}/"
            }
            
            r = session.post(
                f"{BASE_URL}/oauth2/authorize",
                json=auth_data,
                headers=auth_headers,
                timeout=10
            )
            
            if r.status_code == 200:
                print("✅ Авторизация успешна!")
                _session = session
                _last_auth_time = time.time()
                return session
            else:
                print(f"❌ Ошибка авторизации: {r.status_code}")
                return None
                
        except requests.RequestException as e:
            print(f"❌ Ошибка сети при авторизации: {e}")
            return None


def get_session() -> Optional[requests.Session]:
    """
    Возвращает текущую сессию, автоматически обновляя при необходимости.
    
    Returns:
        Валидная сессия или None
    """
    if is_session_valid():
        return _session
    return authorize()


def invalidate_session():
    """Принудительно инвалидирует сессию (например, при 401)"""
    global _session, _last_auth_time
    
    with _session_lock:
        _session = None
        _last_auth_time = 0


def get_session_info() -> dict:
    """Возвращает информацию о текущей сессии"""
    global _session, _last_auth_time
    
    if _session is None:
        return {
            "active": False,
            "age_seconds": None,
            "expires_in": None
        }
    
    age = int(time.time() - _last_auth_time)
    expires_in = max(0, SESSION_TIMEOUT - age)
    
    return {
        "active": True,
        "age_seconds": age,
        "expires_in": expires_in,
        "base_url": BASE_URL
    }


def check_credentials(login: str, password: str) -> bool:
    """
    Проверяет логин и пароль (для Telegram бота).
    
    Args:
        login: Email пользователя
        password: Пароль
        
    Returns:
        True если credentials верные
    """
    return login == LOGIN and password == PASSWORD


# ===== ТЕСТ =====

if __name__ == "__main__":
    print("=== Тест авторизации ===")
    
    session = authorize()
    
    if session:
        print(f"\nИнфо о сессии: {get_session_info()}")
        
        # Тестовый запрос
        r = session.get(
            f"{BASE_URL}/api/v4/account",
            headers={"X-Requested-With": "XMLHttpRequest"},
            timeout=10
        )
        
        if r.status_code == 200:
            data = r.json()
            print(f"Аккаунт: {data.get('name')}")
            print(f"ID: {data.get('id')}")
        else:
            print(f"Ошибка запроса: {r.status_code}")
    else:
        print("Авторизация не удалась")

#!/usr/bin/env python3
"""
🚀 AmoCRM Light Client — Точка входа
Лёгкий клиент для работы со сделками AmoCRM

Использование:
    python app.py          # Продакшен режим с hacker console
    python app.py --dev    # Режим разработки с debug=True
"""

import sys
import os

# Добавляем текущую директорию в путь для импортов
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask
from config import BASE_URL, LOGIN, PASSWORD, EMPLOYEES_FILE, validate_config
from routes import api_bp


def create_app(dev_mode=False):
    """
    Создаёт и настраивает Flask приложение.
    
    Args:
        dev_mode: Режим разработки (debug=True, без hacker console)
    """
    app = Flask(__name__)
    
    # Регистрируем blueprint с роутами
    app.register_blueprint(api_bp)
    
    # В dev режиме не используем hacker console
    if not dev_mode:
        from hacker_console import setup_flask_logging
        app = setup_flask_logging(app)
    
    return app


def ensure_employees_file():
    """Создаёт файл сотрудников если его нет"""
    if not os.path.exists(EMPLOYEES_FILE):
        import json
        with open(EMPLOYEES_FILE, 'w', encoding='utf-8') as f:
            json.dump([], f)


def main():
    """Главная функция запуска"""
    
    # Проверяем аргументы
    dev_mode = '--dev' in sys.argv or '-d' in sys.argv
    
    # Проверяем конфигурацию
    errors = validate_config()
    if errors:
        print("⚠️  ОШИБКИ КОНФИГУРАЦИИ:")
        for e in errors:
            print(f"   - {e}")
        print("\nУкажите переменные окружения AMOCRM_LOGIN и AMOCRM_PASSWORD")
        print("или заполните config.json")
        print()
    
    # Создаём файл сотрудников
    ensure_employees_file()
    
    # Создаём приложение
    app = create_app(dev_mode=dev_mode)
    
    # Параметры запуска
    host = '127.0.0.1'
    port = 5000
    
    if dev_mode:
        # Режим разработки — стандартный вывод Flask
        print("=" * 60)
        print("🔧 DEV MODE — Flask debug enabled")
        print("=" * 60)
        print(f"🌐 URL: http://{host}:{port}")
        print(f"🔗 AmoCRM: {BASE_URL}")
        print("=" * 60)
        print()
        
        app.run(
            host=host,
            port=port,
            debug=True,
            use_reloader=True
        )
    else:
        # Продакшен режим — hacker console
        from hacker_console import show_startup_sequence, show_shutdown_sequence
        
        try:
            show_startup_sequence(host=host, port=port, base_url=BASE_URL)
            
            # Запускаем без reloader чтобы не дублировать startup
            app.run(
                host=host,
                port=port,
                debug=False,
                use_reloader=False,
                threaded=True
            )
            
        except KeyboardInterrupt:
            pass
        finally:
            show_shutdown_sequence()


if __name__ == '__main__':
    main()

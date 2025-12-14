"""
📡 AmoCRM API Client
Все методы для работы с AmoCRM (чтение и запись)
"""

import time
import random
import string
from typing import Optional, Dict, List, Any

import requests

import sys
sys.path.insert(0, '..')
from config import BASE_URL, EntityType, ContactField, PhoneType, EmailType
from .auth import get_session, authorize, invalidate_session


class AmoCRMError(Exception):
    """Базовая ошибка AmoCRM API"""
    pass


class AuthError(AmoCRMError):
    """Ошибка авторизации"""
    pass


class AmoCRMAPI:
    """
    Клиент для работы с AmoCRM API.
    
    Использование:
        api = AmoCRMAPI()
        lead = api.get_lead(12345)
        api.update_lead(12345, {"name": "Новое название"})
    """
    
    def __init__(self):
        self.base_url = BASE_URL
    
    def _get_session(self) -> requests.Session:
        """Получает сессию, кидает исключение если не удалось"""
        session = get_session()
        if not session:
            raise AuthError("Не удалось получить сессию AmoCRM")
        return session
    
    def _request(
        self, 
        method: str, 
        endpoint: str, 
        data: Optional[Dict] = None,
        json_data: Optional[Dict] = None,
        params: Optional[Dict] = None,
        headers: Optional[Dict] = None,
        retry_on_401: bool = True
    ) -> requests.Response:
        """
        Выполняет HTTP запрос с обработкой ошибок.
        
        Args:
            method: HTTP метод (GET, POST, PATCH, DELETE)
            endpoint: Путь API (например /api/v4/leads)
            data: Form data
            json_data: JSON data
            params: Query параметры
            headers: Дополнительные заголовки
            retry_on_401: Переавторизоваться при 401
            
        Returns:
            Response объект
        """
        session = self._get_session()
        
        url = f"{self.base_url}{endpoint}"
        
        default_headers = {"X-Requested-With": "XMLHttpRequest"}
        if headers:
            default_headers.update(headers)
        
        try:
            response = session.request(
                method=method,
                url=url,
                data=data,
                json=json_data,
                params=params,
                headers=default_headers,
                timeout=15
            )
            
            # При 401 пробуем переавторизоваться
            if response.status_code == 401 and retry_on_401:
                invalidate_session()
                new_session = authorize(force=True)
                if new_session:
                    return self._request(
                        method, endpoint, data, json_data, 
                        params, headers, retry_on_401=False
                    )
            
            return response
            
        except requests.RequestException as e:
            raise AmoCRMError(f"Ошибка сети: {e}")
    
    # ==================== ЧТЕНИЕ (API v4) ====================
    
    def get_lead(self, lead_id: int) -> Dict:
        """
        Получает полные данные сделки.
        
        Args:
            lead_id: ID сделки
            
        Returns:
            Данные сделки со связями
        """
        r = self._request(
            "GET", 
            f"/api/v4/leads/{lead_id}",
            params={"with": "contacts,catalog_elements,loss_reason"}
        )
        
        if r.status_code == 404:
            raise AmoCRMError(f"Сделка {lead_id} не найдена")
        
        if r.status_code != 200:
            raise AmoCRMError(f"Ошибка получения сделки: {r.status_code}")
        
        return r.json()
    
    def get_lead_full(self, lead_id: int) -> Dict:
        """
        Получает сделку со всеми связанными данными.
        
        Returns:
            {
                "lead": {...},
                "contact": {...} или None,
                "tasks": [...],
                "notes": [...]
            }
        """
        lead = self.get_lead(lead_id)
        
        # Контакт
        contact = None
        contacts = lead.get("_embedded", {}).get("contacts", [])
        if contacts:
            contact_id = contacts[0].get("id")
            contact = self.get_contact(contact_id)
        
        # Задачи
        tasks = self.get_lead_tasks(lead_id)
        
        # Примечания
        notes = self.get_lead_notes(lead_id)
        
        return {
            "lead": lead,
            "contact": contact,
            "tasks": tasks,
            "notes": notes
        }
    
    def get_contact(self, contact_id: int) -> Optional[Dict]:
        """Получает контакт по ID"""
        r = self._request("GET", f"/api/v4/contacts/{contact_id}")
        
        if r.status_code == 200:
            return r.json()
        return None
    
    def get_lead_tasks(self, lead_id: int) -> List[Dict]:
        """Получает задачи сделки"""
        r = self._request(
            "GET",
            "/api/v4/tasks",
            params={"filter[entity_id]": lead_id, "filter[entity_type]": "leads"}
        )
        
        if r.status_code == 200:
            return r.json().get("_embedded", {}).get("tasks", [])
        return []
    
    def get_lead_notes(self, lead_id: int, limit: int = 50) -> List[Dict]:
        """Получает примечания сделки"""
        r = self._request(
            "GET",
            f"/api/v4/leads/{lead_id}/notes",
            params={"limit": limit}
        )
        
        if r.status_code == 200:
            return r.json().get("_embedded", {}).get("notes", [])
        return []
    
    def get_user_tasks(self, user_id: str) -> Dict:
        """
        Получает задачи пользователя через AJAX API.
        
        Returns:
            {
                "tasks": [...],
                "count": int,
                "expired_count": int
            }
        """
        r = self._request(
            "POST",
            "/ajax/todo/list/",
            data={
                "page": "1",
                "need_filter": "Y",
                "filter[main_user][]": user_id,
                "useFilter": "y"
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": f"{self.base_url}/todo/list/?filter%5Bmain_user%5D%5B%5D={user_id}&useFilter=y"
            }
        )
        
        if r.status_code != 200:
            raise AmoCRMError(f"Ошибка получения задач: {r.status_code}")
        
        response_json = r.json()
        tasks = response_json.get("response", {}).get("items", [])
        
        # Форматируем задачи
        formatted_tasks = []
        expired_count = 0
        
        for task in tasks:
            is_expired = task.get("expired", False)
            if is_expired:
                expired_count += 1
            
            formatted_tasks.append({
                "id": task.get("id"),
                "lead_id": task.get("object", {}).get("id"),
                "lead_name": task.get("object", {}).get("name", "—"),
                "task_text": task.get("name", {}).get("text", "—"),
                "date": task.get("creator", {}).get("date", "—"),
                "responsible": task.get("responsible", "—"),
                "expired": is_expired,
                "task_type": task.get("task_type", {}).get("type_name", "—"),
                "task_type_id": task.get("task_type", {}).get("id"),
                "lead_url": f"{self.base_url}{task.get('object', {}).get('url', '')}"
            })
        
        # Сортируем: просроченные первыми
        formatted_tasks.sort(key=lambda x: (not x['expired'], x.get('date') or ''))
        
        return {
            "tasks": formatted_tasks,
            "count": len(formatted_tasks),
            "expired_count": expired_count
        }
    
    def get_pipelines(self) -> Dict:
        """Получает все воронки и статусы"""
        r = self._request("GET", "/api/v4/leads/pipelines")
        
        if r.status_code != 200:
            raise AmoCRMError(f"Ошибка получения воронок: {r.status_code}")
        
        return r.json()
    
    def get_users(self) -> List[Dict]:
        """Получает список пользователей"""
        # Пробуем AJAX API (более полный список)
        r = self._request("POST", "/ajax/get_managers_with_group/")
        
        if r.status_code == 200:
            return r.json()
        
        # Fallback на API v4
        r = self._request(
            "GET",
            "/api/v4/users",
            params={"limit": 250}
        )
        
        if r.status_code == 200:
            return r.json()
        
        return []
    
    def get_custom_field(self, field_id: int) -> Dict:
        """Получает enum-значения кастомного поля"""
        r = self._request("GET", f"/api/v4/leads/custom_fields/{field_id}")
        
        if r.status_code != 200:
            raise AmoCRMError(f"Ошибка получения поля {field_id}: {r.status_code}")
        
        return r.json()
    
    def get_tags(self) -> List[Dict]:
        """Получает все теги сделок"""
        r = self._request(
            "GET",
            "/ajax/v3/leads/tags/",
            params={"limit": -1}
        )
        
        if r.status_code == 200:
            return r.json().get("_embedded", {}).get("items", [])
        return []
    
    def get_current_user(self) -> Dict:
        """Получает текущего авторизованного пользователя"""
        r = self._request(
            "GET",
            "/api/v4/account",
            params={"with": "amojo_id,users_groups"}
        )
        
        if r.status_code != 200:
            raise AmoCRMError(f"Ошибка получения аккаунта: {r.status_code}")
        
        return r.json()
    
    # ==================== ЗАПИСЬ (AJAX API) ====================
    
    def update_lead(self, lead_id: int, data: Dict) -> bool:
        """
        Обновляет данные сделки.
        
        Args:
            lead_id: ID сделки
            data: {
                "name": str,
                "status_id": int,
                "pipeline_id": int,
                "responsible_user_id": int,
                "custom_fields": {field_id: value}
            }
        """
        ajax_data = {"ID": str(lead_id)}
        
        if "status_id" in data:
            ajax_data["lead[STATUS]"] = str(data["status_id"])
        
        if "pipeline_id" in data:
            ajax_data["lead[PIPELINE_ID]"] = str(data["pipeline_id"])
        
        if "responsible_user_id" in data:
            ajax_data["lead[MAIN_USER]"] = str(data["responsible_user_id"])
        
        if "name" in data:
            ajax_data["lead[NAME]"] = data["name"]
        
        # Кастомные поля
        if "custom_fields" in data:
            for field_id, value in data["custom_fields"].items():
                ajax_data[f"CFV[{field_id}]"] = str(value) if value else ""
        
        r = self._request(
            "POST",
            "/ajax/leads/detail/",
            data=ajax_data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": f"{self.base_url}/leads/detail/{lead_id}"
            }
        )
        
        return r.status_code == 200
    
    def update_lead_tags(self, lead_id: int, tags: List[Dict]) -> bool:
        """
        Обновляет теги сделки.
        
        Args:
            lead_id: ID сделки
            tags: [{"id": 123, "name": "Тег"}, ...]
        """
        formatted_tags = []
        for t in tags:
            if isinstance(t, dict):
                formatted_tags.append({
                    "id": t.get("id"),
                    "name": t.get("name", ""),
                    "deleted": False
                })
            else:
                formatted_tags.append({"id": t, "deleted": False})
        
        r = self._request(
            "PATCH",
            "/ajax/v3/leads",
            json_data=[{"id": lead_id, "tags": formatted_tags}]
        )
        
        return r.status_code in [200, 202]
    
    def update_contact(
        self, 
        contact_id: int, 
        data: Dict,
        lead_id: Optional[int] = None
    ) -> bool:
        """
        Обновляет данные контакта.
        
        Args:
            contact_id: ID контакта
            data: {
                "first_name": str,
                "last_name": str,
                "phones": [{"value": str, "enum_id": int, "key": str}],
                "emails": [{"value": str, "enum_id": int, "key": str}]
            }
            lead_id: ID связанной сделки
        """
        ajax_data = {
            "ID": str(contact_id),
            "ELEMENT_TYPE": "1",
            "MAIN_ID": str(lead_id) if lead_id else ""
        }
        
        if "first_name" in data:
            ajax_data["contact[FIRST_NAME]"] = data["first_name"]
        
        if "last_name" in data:
            ajax_data["contact[LAST_NAME]"] = data.get("last_name", "")
        
        # Телефоны
        if "phones" in data:
            for phone in data["phones"]:
                key = phone.get("key", self._generate_multifield_key())
                ajax_data[f"CFV[{ContactField.PHONE}][{key}][DESCRIPTION]"] = str(
                    phone.get("enum_id", PhoneType.WORK)
                )
                ajax_data[f"CFV[{ContactField.PHONE}][{key}][VALUE]"] = phone.get("value", "")
        
        # Email
        if "emails" in data:
            for email in data["emails"]:
                key = email.get("key", self._generate_multifield_key())
                ajax_data[f"CFV[{ContactField.EMAIL}][{key}][DESCRIPTION]"] = str(
                    email.get("enum_id", EmailType.WORK)
                )
                ajax_data[f"CFV[{ContactField.EMAIL}][{key}][VALUE]"] = email.get("value", "")
        
        r = self._request(
            "POST",
            "/ajax/contacts/detail/",
            data=ajax_data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": f"{self.base_url}/leads/detail/{lead_id}" if lead_id else ""
            }
        )
        
        return r.status_code == 200
    
    @staticmethod
    def _generate_multifield_key(length: int = 10) -> str:
        """Генерирует уникальный ключ для мультиполя"""
        return ''.join(random.choices(string.ascii_letters, k=length))
    
    # ==================== ПРИМЕЧАНИЯ ====================
    
    def add_note(self, lead_id: int, text: str) -> Optional[Dict]:
        """Добавляет примечание к сделке"""
        if not text:
            raise AmoCRMError("Текст примечания не может быть пустым")
        
        now = int(time.time())
        
        r = self._request(
            "POST",
            f"/private/notes/edit2.php?parent_element_id={lead_id}&parent_element_type=2",
            data={
                "DATE_CREATE": str(now),
                "ACTION": "ADD_NOTE",
                "BODY": text,
                "ELEMENT_ID": str(lead_id),
                "ELEMENT_TYPE": str(EntityType.LEAD),
                "msec_created_at": f"{now}.0"
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": f"{self.base_url}/leads/detail/{lead_id}"
            }
        )
        
        if r.status_code == 200:
            return r.json() if r.text else {}
        return None
    
    def edit_note(self, note_id: int, text: str, lead_id: int) -> bool:
        """Редактирует примечание"""
        r = self._request(
            "POST",
            f"/private/notes/edit2.php?parent_element_id={lead_id}&parent_element_type=2",
            data={
                "ID": str(note_id),
                "ACTION": "EDIT_NOTE",
                "BODY": text
            },
            headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        )
        
        return r.status_code == 200
    
    def delete_note(self, note_id: int, lead_id: int) -> bool:
        """Удаляет примечание"""
        r = self._request(
            "POST",
            f"/private/notes/edit2.php?parent_element_id={lead_id}&parent_element_type=2",
            data={
                "ID": str(note_id),
                "ACTION": "NOTE_DELETE"
            },
            headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        )
        
        return r.status_code == 200
    
    def pin_note(self, note_id: int, pinned: bool = True) -> bool:
        """Закрепляет/открепляет примечание"""
        r = self._request(
            "PATCH",
            f"/ajax/v3/notes/{note_id}",
            json_data={"pinned": pinned}
        )
        
        return r.status_code == 200
    
    # ==================== ЗАДАЧИ ====================
    
    def complete_task(
        self, 
        task_id: int, 
        lead_id: int, 
        result_text: str = ""
    ) -> bool:
        """Завершает задачу"""
        r = self._request(
            "POST",
            f"/private/notes/edit2.php?parent_element_id={lead_id}&parent_element_type=2",
            data={
                "ID": str(task_id),
                "ACTION": "COMPLETE_TASK",
                "result": result_text,
                "ELEMENT_ID": str(lead_id),
                "ELEMENT_TYPE": str(EntityType.LEAD)
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": f"{self.base_url}/leads/detail/{lead_id}"
            }
        )
        
        return r.status_code == 200
    
    def add_task(
        self,
        lead_id: int,
        text: str,
        responsible_user_id: int,
        task_type: int = 1,  # 1=звонок
        due_timestamp: Optional[int] = None,
        duration: int = 1800
    ) -> Optional[Dict]:
        """
        Создаёт задачу для сделки.
        
        Args:
            lead_id: ID сделки
            text: Текст задачи
            responsible_user_id: ID ответственного
            task_type: 1=звонок, 2=встреча, 3=письмо
            due_timestamp: Unix timestamp дедлайна
            duration: Длительность в секундах
        """
        if due_timestamp is None:
            due_timestamp = int(time.time()) + 86400  # +1 день
        
        r = self._request(
            "POST",
            f"/private/notes/edit2.php?parent_element_id={lead_id}&parent_element_type=2",
            data={
                "ACTION": "ADD_TASK",
                "BODY": text,
                "MAIN_USER": str(responsible_user_id),
                "TASK_TYPE": str(task_type),
                "END_DATE": str(due_timestamp),
                "ELEMENT_ID": str(lead_id),
                "ELEMENT_TYPE": str(EntityType.LEAD),
                "DURATION": str(duration)
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": f"{self.base_url}/leads/detail/{lead_id}"
            }
        )
        
        if r.status_code == 200:
            return r.json() if r.text else {}
        return None


# ===== СИНГЛТОН =====

_api_instance: Optional[AmoCRMAPI] = None

def get_api() -> AmoCRMAPI:
    """Возвращает singleton экземпляр API"""
    global _api_instance
    if _api_instance is None:
        _api_instance = AmoCRMAPI()
    return _api_instance


# ===== ТЕСТ =====

if __name__ == "__main__":
    print("=== Тест AmoCRM API ===\n")
    
    api = AmoCRMAPI()
    
    try:
        # Тест получения аккаунта
        account = api.get_current_user()
        print(f"✅ Аккаунт: {account.get('name')}")
        
        # Тест получения воронок
        pipelines = api.get_pipelines()
        count = len(pipelines.get("_embedded", {}).get("pipelines", []))
        print(f"✅ Воронок: {count}")
        
        # Тест получения задач
        from config import CURRENT_USER_ID
        tasks = api.get_user_tasks(CURRENT_USER_ID)
        print(f"✅ Задач: {tasks['count']} (просрочено: {tasks['expired_count']})")
        
        # Тест получения тегов
        tags = api.get_tags()
        print(f"✅ Тегов: {len(tags)}")
        
        print("\n✅ Все тесты пройдены!")
        
    except AmoCRMError as e:
        print(f"\n❌ Ошибка: {e}")
    except Exception as e:
        print(f"\n❌ Неожиданная ошибка: {e}")

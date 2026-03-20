import json
import pickle
import os
from abc import ABC, abstractmethod
from typing import Dict, List, Set, Tuple, Optional


STATUS_AVAILABLE = "available"
STATUS_ISSUED = "issued"


class Book:
    def __init__(self, title: str, author: str, status: str = STATUS_AVAILABLE) -> None:
        self.__title = title.strip()
        self.__author = author.strip()
        self.__status = status.strip() or STATUS_AVAILABLE

    @property
    def title(self) -> str:
        return self.__title

    @property
    def author(self) -> str:
        return self.__author

    @property
    def status(self) -> str:
        return self.__status

    @status.setter
    def status(self, value: str) -> None:
        self.__status = value.strip() if str(value).strip() else STATUS_AVAILABLE

    def is_available(self) -> bool:
        return self.__status == STATUS_AVAILABLE

    def to_dict(self) -> dict:
        return {"title": self.__title, "author": self.__author, "status": self.__status}

    @staticmethod
    def from_dict(d: dict) -> "Book":
        return Book(
            title=str(d.get("title", "")).strip(),
            author=str(d.get("author", "")).strip(),
            status=str(d.get("status", STATUS_AVAILABLE)).strip(),
        )


class User:
    def __init__(self, name: str, taken_titles: Optional[List[str]] = None) -> None:
        self.__name = name.strip()
        self.__taken_titles = list(taken_titles or [])

    @property
    def name(self) -> str:
        return self.__name

    def taken_titles(self) -> List[str]:
        # Возвращаем копию, чтобы снаружи нельзя было напрямую испортить данные.
        return list(self.__taken_titles)

    def has_book(self, title: str) -> bool:
        return title in self.__taken_titles

    def take(self, title: str) -> None:
        title = title.strip()
        if title and title not in self.__taken_titles:
            self.__taken_titles.append(title)

    def return_book(self, title: str) -> None:
        title = title.strip()
        if title in self.__taken_titles:
            self.__taken_titles.remove(title)

    def to_dict(self) -> dict:
        return {"name": self.__name, "taken_titles": list(self.__taken_titles)}

    @staticmethod
    def from_dict(d: dict) -> "User":
        return User(name=str(d.get("name", "")).strip(), taken_titles=d.get("taken_titles") or [])


class LibraryDataStore:
    """
    Хранилище данных с инкапсуляцией:
    - книги/пользователи/библиотекари скрыты за приватными полями
    - внешний код взаимодействует через методы
    """

    def __init__(self, books_path: str, users_path: str, librarians_path: str) -> None:
        self.__books_path = books_path
        self.__users_path = users_path
        self.__librarians_path = librarians_path

        self.__books: Dict[str, Book] = {}
        self.__users: Dict[str, User] = {}
        self.__librarians: Set[str] = set()

    # ---------------- Persistence ----------------
    def load(self) -> None:
        self.__books = self._load_books()
        self.__users = self._load_users()
        self.__librarians = self._load_librarians()
        self._repair_consistency()

    def save(self) -> None:
        self._save_books()
        self._save_users()
        self._save_librarians()

    def _load_books(self) -> Dict[str, Book]:
        if not os.path.exists(self.__books_path):
            return {}
        try:
            with open(self.__books_path, "rb") as f:
                raw = pickle.load(f)

            books: Dict[str, Book] = {}
            if isinstance(raw, dict):
                for _, item in raw.items():
                    book = Book.from_dict(item if isinstance(item, dict) else {})
                    if book.title:
                        books[book.title] = book
            elif isinstance(raw, list):
                for item in raw:
                    if isinstance(item, dict):
                        book = Book.from_dict(item)
                        if book.title:
                            books[book.title] = book
            return books
        except Exception:
            # Миграция со старого формата (json) если файл уже был создан ранее.
            try:
                with open(self.__books_path, "r", encoding="utf-8") as f:
                    raw_json = json.load(f)
                books: Dict[str, Book] = {}
                for item in raw_json if isinstance(raw_json, list) else []:
                    if isinstance(item, dict):
                        book = Book.from_dict(item)
                        if book.title:
                            books[book.title] = book
                return books
            except Exception:
                return {}

    def _save_books(self) -> None:
        raw = {
            title: b.to_dict()
            for title, b in sorted(self.__books.items(), key=lambda kv: kv[0].lower())
        }
        with open(self.__books_path, "wb") as f:
            pickle.dump(raw, f)

    def _load_users(self) -> Dict[str, User]:
        if not os.path.exists(self.__users_path):
            return {}
        try:
            with open(self.__users_path, "rb") as f:
                raw = pickle.load(f)

            users: Dict[str, User] = {}
            if isinstance(raw, dict):
                for name, item in raw.items():
                    name_s = str(name).strip()
                    if not name_s:
                        continue
                    # item хранит dict вида {"name": ..., "taken_titles": [...]}
                    if isinstance(item, dict):
                        users[name_s] = User.from_dict(item)
                    elif isinstance(item, list):
                        users[name_s] = User(name_s, [str(t).strip() for t in item if str(t).strip()])
            return users
        except Exception:
            # Миграция со старого формата (json) если файл уже был создан ранее.
            try:
                with open(self.__users_path, "r", encoding="utf-8") as f:
                    raw_json = json.load(f)
                users: Dict[str, User] = {}
                if isinstance(raw_json, dict):
                    for name, taken in raw_json.items():
                        name_s = str(name).strip()
                        if not name_s:
                            continue
                        taken_list = taken if isinstance(taken, list) else []
                        users[name_s] = User(name_s, [str(t).strip() for t in taken_list if str(t).strip()])
                return users
            except Exception:
                return {}

    def _save_users(self) -> None:
        # Сохраняем в виде: { "Имя": {"name": "...", "taken_titles": [...] } }
        raw = {
            name: user.to_dict()
            for name, user in sorted(self.__users.items(), key=lambda kv: kv[0].lower())
        }
        with open(self.__users_path, "wb") as f:
            pickle.dump(raw, f)

    def _load_librarians(self) -> Set[str]:
        if not os.path.exists(self.__librarians_path):
            return {"admin"}  # значение по умолчанию на первый запуск
        try:
            with open(self.__librarians_path, "rb") as f:
                raw = pickle.load(f)

            if isinstance(raw, list):
                return {str(x).strip() for x in raw if str(x).strip()}
            if isinstance(raw, set):
                return {str(x).strip() for x in raw if str(x).strip()}
            if isinstance(raw, dict):
                return {str(x).strip() for x in raw.keys() if str(x).strip()}
            return set()
        except Exception:
            # Миграция со старого формата (json)
            try:
                with open(self.__librarians_path, "r", encoding="utf-8") as f:
                    raw_json = json.load(f)
                if isinstance(raw_json, list):
                    return {str(x).strip() for x in raw_json if str(x).strip()}
            except Exception:
                pass
            return {"admin"}

    def _save_librarians(self) -> None:
        raw = sorted(self.__librarians, key=lambda x: x.lower())
        with open(self.__librarians_path, "wb") as f:
            pickle.dump(raw, f)

    def _repair_consistency(self) -> None:
        """
        На всякий случай синхронизируем статус книг с тем, какие книги
        записаны в списках пользователей.
        """
        # 1) Удаляем из пользователей книги, которых нет в системе.
        for user in self.__users.values():
            for title in user.taken_titles():
                if title not in self.__books:
                    user.return_book(title)

        # 2) Сбрасываем статусы.
        for book in self.__books.values():
            book.status = STATUS_AVAILABLE

        # 3) Устанавливаем "выдана", если книгу взял кто-то из пользователей.
        for user in self.__users.values():
            for title in user.taken_titles():
                if title in self.__books:
                    self.__books[title].status = STATUS_ISSUED

    # ---------------- Domain operations ----------------
    def is_librarian(self, name: str) -> bool:
        return name.strip() in self.__librarians

    def add_book(self, title: str, author: str) -> Tuple[bool, str]:
        title = title.strip()
        author = author.strip()
        if not title:
            return False, "Название книги не может быть пустым."
        if title in self.__books:
            return False, "Книга с таким названием уже есть в системе."
        self.__books[title] = Book(title=title, author=author, status=STATUS_AVAILABLE)
        return True, "Книга добавлена."

    def delete_book(self, title: str) -> Tuple[bool, str]:
        title = title.strip()
        if title not in self.__books:
            return False, "Книга не найдена."

        # Удаляем книгу из списка взятых у всех пользователей.
        for user in self.__users.values():
            if user.has_book(title):
                user.return_book(title)

        del self.__books[title]
        return True, "Книга удалена из системы."

    def register_user(self, name: str) -> Tuple[bool, str]:
        name = name.strip()
        if not name:
            return False, "Имя пользователя не может быть пустым."
        if name in self.__users:
            return False, "Пользователь с таким именем уже зарегистрирован."
        self.__users[name] = User(name=name)
        return True, "Пользователь зарегистрирован."

    def list_users(self) -> List[User]:
        return [u for _, u in sorted(self.__users.items(), key=lambda kv: kv[0].lower())]

    def list_books(self) -> List[Book]:
        return [b for _, b in sorted(self.__books.items(), key=lambda kv: kv[0].lower())]

    def list_available_books(self) -> List[Book]:
        return [b for b in self.list_books() if b.is_available()]

    def take_book(self, user_name: str, title: str) -> Tuple[bool, str]:
        user_name = user_name.strip()
        title = title.strip()

        user = self.__users.get(user_name)
        if not user:
            return False, "Пользователь не найден."

        book = self.__books.get(title)
        if not book:
            return False, "Книга не найдена."

        if not book.is_available():
            return False, "Эта книга уже выдана."

        # Назначаем выдачу
        book.status = STATUS_ISSUED
        user.take(title)
        return True, "Книга взята."

    def return_book(self, user_name: str, title: str) -> Tuple[bool, str]:
        user_name = user_name.strip()
        title = title.strip()

        user = self.__users.get(user_name)
        if not user:
            return False, "Пользователь не найден."

        book = self.__books.get(title)
        if not book:
            return False, "Книга не найдена в системе."

        if not user.has_book(title):
            return False, "Эта книга не числится за данным пользователем."

        book.status = STATUS_AVAILABLE
        user.return_book(title)
        return True, "Книга возвращена."

    def get_user_taken_titles(self, user_name: str) -> List[str]:
        user_name = user_name.strip()
        user = self.__users.get(user_name)
        return user.taken_titles() if user else []


class Role(ABC):
    def __init__(self, datastore: LibraryDataStore) -> None:
        self._datastore = datastore

    @abstractmethod
    def menu_title(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def show_menu(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def handle_choice(self, choice: str) -> bool:
        """
        Возвращает True если нужно продолжать работу в текущей роли,
        False если следует выйти.
        """

    def main_loop(self) -> None:
        while True:
            self.show_menu()
            choice = input("> ").strip()
            if self.handle_choice(choice) is False:
                return


class LibrarianRole(Role):
    def __init__(self, datastore: LibraryDataStore, name: str) -> None:
        super().__init__(datastore)
        self._name = name.strip()

    def menu_title(self) -> str:
        return f"Роль: Библиотекарь ({self._name})"

    def show_menu(self) -> None:
        print("\n" + self.menu_title())
        print("1. Добавить новую книгу")
        print("2. Удалить книгу из системы")
        print("3. Зарегистрировать нового пользователя")
        print("4. Просмотреть список всех пользователей")
        print("5. Просмотреть список всех книг (с статусами)")
        print("0. Выйти")

    def handle_choice(self, choice: str) -> bool:
        if choice == "1":
            title = input("Название книги: ")
            author = input("Автор книги: ")
            ok, msg = self._datastore.add_book(title, author)
            print(msg)
            return True

        if choice == "2":
            title = input("Введите название книги для удаления: ")
            ok, msg = self._datastore.delete_book(title)
            print(msg)
            return True

        if choice == "3":
            name = input("Имя нового пользователя: ")
            ok, msg = self._datastore.register_user(name)
            print(msg)
            return True

        if choice == "4":
            users = self._datastore.list_users()
            if not users:
                print("Пользователей пока нет.")
                return True
            print("\nСписок пользователей:")
            for u in users:
                print(f"- {u.name} (взято книг: {len(u.taken_titles())})")
            return True

        if choice == "5":
            books = self._datastore.list_books()
            if not books:
                print("Книг пока нет.")
                return True
            print("\nСписок книг:")
            for b in books:
                status_rus = "Доступна" if b.status == STATUS_AVAILABLE else "Выдана"
                print(f"- {b.title} | {b.author} | {status_rus}")
            return True

        if choice == "0":
            return False

        print("Неверный ввод. Попробуйте снова.")
        return True


class UserRole(Role):
    def __init__(self, datastore: LibraryDataStore, user_name: str) -> None:
        super().__init__(datastore)
        self._user_name = user_name.strip()

    def menu_title(self) -> str:
        return f"Роль: Пользователь ({self._user_name})"

    def show_menu(self) -> None:
        print("\n" + self.menu_title())
        print("1. Просмотреть доступные книги")
        print("2. Взять книгу")
        print("3. Вернуть книгу")
        print("4. Просмотреть список взятых книг")
        print("0. Выйти")

    def _print_books(self, books: List[Book]) -> None:
        if not books:
            print("Книг нет.")
            return
        for b in books:
            status_rus = "Доступна" if b.status == STATUS_AVAILABLE else "Выдана"
            print(f"- {b.title} | {b.author} | {status_rus}")

    def handle_choice(self, choice: str) -> bool:
        if choice == "1":
            books = self._datastore.list_available_books()
            self._print_books(books)
            return True

        if choice == "2":
            books = self._datastore.list_available_books()
            self._print_books(books)
            title = input("Введите название книги для взятия: ")
            ok, msg = self._datastore.take_book(self._user_name, title)
            print(msg)
            return True

        if choice == "3":
            taken_titles = self._datastore.get_user_taken_titles(self._user_name)
            if not taken_titles:
                print("У вас нет взятых книг.")
                return True
            print("Ваши взятые книги:")
            for t in taken_titles:
                print(f"- {t}")
            title = input("Введите название книги для возврата: ")
            ok, msg = self._datastore.return_book(self._user_name, title)
            print(msg)
            return True

        if choice == "4":
            taken_titles = self._datastore.get_user_taken_titles(self._user_name)
            if not taken_titles:
                print("У вас нет взятых книг.")
                return True
            print("Список взятых книг:")
            for t in taken_titles:
                print(f"- {t}")
            return True

        if choice == "0":
            return False

        print("Неверный ввод. Попробуйте снова.")
        return True


def _input_role_choice() -> str:
    print("\nВыберите роль:")
    print("1. Библиотекарь")
    print("2. Пользователь")
    print("0. Выход из программы")
    return input("> ").strip()


def main() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    books_path = os.path.join(base_dir, "books.txt")
    users_path = os.path.join(base_dir, "users.txt")
    librarians_path = os.path.join(base_dir, "librarians.txt")

    datastore = LibraryDataStore(
        books_path=books_path,
        users_path=users_path,
        librarians_path=librarians_path,
    )
    datastore.load()

    try:
        print("=== Приложение библиотека ===")
        print("Данные загружены.")
        print("Подсказка: для роли библиотекаря по умолчанию доступен логин `admin` (если нет файла `librarians.txt`).")

        while True:
            role_choice = _input_role_choice()
            if role_choice == "0":
                break

            if role_choice == "1":
                librarian_name = input("Введите имя библиотекаря: ").strip()
                if not librarian_name:
                    print("Имя не может быть пустым.")
                    continue
                if not datastore.is_librarian(librarian_name):
                    print("Доступ запрещен: библиотекарь не найден в системе.")
                    continue
                LibrarianRole(datastore, librarian_name).main_loop()
                continue

            if role_choice == "2":
                users = datastore.list_users()
                if not users:
                    print("Пользователей пока нет. Сначала зарегистрируйте пользователей в роли библиотекаря.")
                    continue
                print("Список пользователей (для входа):")
                for u in users:
                    print(f"- {u.name}")
                user_name = input("Введите ваше имя: ").strip()
                if user_name not in {u.name for u in users}:
                    print("Пользователь не найден. В роли библиотекаря нужно зарегистрировать пользователя.")
                    continue
                UserRole(datastore, user_name).main_loop()
                continue

            print("Неверный выбор роли.")

    except KeyboardInterrupt:
        print("\nПрерывание пользователем.")
    finally:
        datastore.save()
        print("Данные сохранены. Выход.")


if __name__ == "__main__":
    main()


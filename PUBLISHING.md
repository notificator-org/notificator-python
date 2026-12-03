# Публикация в PyPI

Для владельца. Пакет — `notificator-sdk` (импорт `notificator_sdk`), репозиторий —
`github.com/notificator-org/notificator-python`.

## Первый раз
1. Аккаунт на https://pypi.org (почта `api.notificator@gmail.com`), включить двухфакторную защиту.
2. Account settings → API tokens → Add API token (scope: Entire account). Токен `pypi-…` — в менеджер паролей,
   никуда больше не копировать. После первой публикации можно выпустить токен только на этот проект и старый удалить.
3. Инструменты — в отдельном окружении (один раз):
   ```bash
   python3 -m venv ~/.venvs/publish
   ```
4. Публикация:
   ```bash
   source ~/.venvs/publish/bin/activate
   pip install --upgrade build twine
   python3 -m unittest                 # тесты
   rm -rf dist && python3 -m build     # dist/*.whl и dist/*.tar.gz
   python3 -m twine check dist/*
   python3 -m twine upload dist/*      # логин: __token__, пароль: токен pypi-…
   deactivate
   ```
   Потренироваться можно на тестовом PyPI: `python3 -m twine upload --repository testpypi dist/*`.
5. Проверка: https://pypi.org/project/notificator-sdk/ и в чистом окружении `pip install notificator-sdk`.

## Новая версия
Поднять `__version__` в `notificator_sdk/__init__.py`, коммит, тег `v0.1.1`, затем шаг 4.
Выпущенную версию изменить нельзя — только выпустить следующую.

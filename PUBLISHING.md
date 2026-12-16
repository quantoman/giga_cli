# Публикация Giga CLI в PyPI

## 1. Что подготовлено заранее

- `pyproject.toml`: имя `giga-cli`, версия `0.5.0`, `readme = "README.md"`, зависимости, entry point `giga = giga_cli.cli:main`.
- `giga_cli/constants.py`: `VERSION = "0.5.0"` — держать в синхроне с `pyproject.toml`.
- `.gitignore` и `MANIFEST.in`: `.env`, `.env.*` (кроме `.env.example`), `tests`, `__pycache__` не попадают в репозиторий и дистрибутивы.
- В `dist/` лежат готовые артефакты: `giga_cli-0.5.0-py3-none-any.whl` и `giga_cli-0.5.0.tar.gz`.

## 2. Подготовка аккаунта PyPI

1. Зарегистрируйся на <https://pypi.org> и включи двухфакторную аутентификацию (2FA).
2. Создай API-токен: **Account settings → API tokens → Add API token**.
   - Для первой публикации хватит токена с областью «Entire account».
   - После первого релиза создай токен с областью проекта `giga-cli` и удали/перевыпусти глобальный.
3. Установи инструменты сборки и загрузки:

   ```powershell
   python -m pip install --upgrade build twine
   ```

## 3. Как выложить новую версию

1. Обнови версию в двух файлах:
   - `pyproject.toml` → `version = "0.6.0"` (пример);
   - `giga_cli/constants.py` → `VERSION = "0.6.0"`.
2. Прогони тесты:

   ```powershell
   cd C:\Users\PC\Desktop\ГигаЧат\giga_cli
   python -m unittest discover -s tests -v
   ```

3. Удали старые артефакты и собери новые:

   ```powershell
   Remove-Item -Recurse -Force dist, build, giga_cli.egg-info -ErrorAction SilentlyContinue
   python -m build
   python -m twine check dist/*
   ```

4. (Необязательно) Проверь на TestPyPI:

   ```powershell
   python -m twine upload --repository testpypi dist/*
   # установка из TestPyPI:
   python -m pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ giga-cli
   ```

5. Загрузи на PyPI:

   ```powershell
   python -m twine upload dist/*
   ```

   В качестве username введи `__token__`, в качестве пароля — сам API-токен (`pypi-...`).
   Чтобы не вводить вручную:

   ```powershell
   $env:TWINE_USERNAME = "__token__"
   $env:TWINE_PASSWORD  = "pypi-ВАШ_ТОКЕН"
   python -m twine upload dist/*
   ```

6. Проверь: <https://pypi.org/project/giga-cli/> и установка в чистый venv:

   ```powershell
   python -m venv C:\Temp\giga-check
   C:\Temp\giga-check\Scripts\python.exe -m pip install giga-cli
   C:\Temp\giga-check\Scripts\giga.exe --help
   ```

## 4. Автоматическая публикация через GitHub Actions (Trusted Publishing, без токена)

1. На PyPI: **Your projects → giga-cli → Publishing** (или Account → Publishing → Add a pending publisher).
2. Укажи: owner `quantoman`, repository `giga-cli`, workflow `publish.yml`, environment `pypi`.
3. Добавь в репозиторий `.github/workflows/publish.yml`:

   ```yaml
   name: Publish to PyPI
   on:
     release:
       types: [published]
     workflow_dispatch:
   jobs:
     publish:
       runs-on: ubuntu-latest
       environment: pypi
       permissions:
         id-token: write
       steps:
         - uses: actions/checkout@v4
         - uses: actions/setup-python@v5
           with:
             python-version: "3.12"
         - run: python -m pip install build
         - run: python -m build
         - uses: pypa/gh-action-pypi-publish@release/v1
   ```

   После этого каждый GitHub Release будет автоматически уходить в PyPI без токенов.

## 5. Чек-лист перед релизом

- [ ] версия совпадает в `pyproject.toml` и `giga_cli/constants.py`;
- [ ] тесты зелёные;
- [ ] `twine check dist/*` — PASSED;
- [ ] в `dist/` нет `.env`, `tests`, `__pycache__`;
- [ ] в git нет `.env` (`git ls-files | findstr .env` показывает только `.env.example`);
- [ ] добавлен тег `vX.Y.Z` и GitHub Release.

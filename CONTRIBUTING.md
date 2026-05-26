# Contributing

Thanks for taking the time to improve Quiz Helper.

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Checks

Run these before opening a pull request:

```powershell
python -m unittest test_main.py
python -m compileall main.py test_main.py
```

## Guidelines

- Keep website interaction out of scope.
- Do not commit `.env`, logs, screenshots, or API keys.
- Keep visible answers restricted to `ВЯРНО`, `НЕВЯРНО`, or `ГРЕШКА`.
- Prefer small, testable helper functions around UI code.


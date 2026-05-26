# Quiz Helper

Quiz Helper is a small Windows desktop app that captures a user-selected screen region, sends the crop to an AI vision model, and shows a short Bulgarian true/false answer in a local popup.

The app is intentionally narrow in scope: it does not interact with websites, click buttons, submit answers, inject JavaScript, read browser DOM, bypass detection, or automate gameplay. The user manually chooses any final answer.

## Features

- Global hotkey: `Ctrl+Shift+Q`
- Click-and-drag screen region selection
- In-memory screenshot crop capture
- Gemini or OpenAI vision model support
- Small always-on-top answer popup
- Automatic popup timeout after 3 seconds
- `Esc` closes the popup immediately
- Optional debug screenshot saving
- Windows double-click launcher

## Requirements

- Windows
- Python 3.11+
- Gemini API key or OpenAI API key

## Quick Start

Clone or download the project, then run:

```powershell
cd C:\path\to\quiz-helper
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
python main.py
```

On Windows, you can also double-click `run_quiz_helper.bat`. It creates `.venv` if needed, installs dependencies, and starts the app.

## Configuration

Create a `.env` file from `.env.example`.

### Gemini

```env
AI_PROVIDER=gemini
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
DEBUG_SAVE_SCREENSHOTS=false
```

You can also provide a comma-separated list:

```env
GEMINI_API_KEYS=key_one,key_two,key_three
```

Multiple keys are only a bounded failover convenience. They do not guarantee more quota, especially when keys belong to the same Google project.

### OpenAI

```env
AI_PROVIDER=openai
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4.1
DEBUG_SAVE_SCREENSHOTS=false
```

## Usage

1. Start the app.
2. Press `Ctrl+Shift+Q`.
3. Drag a rectangle around the visible statement.
4. Wait for the popup.
5. Manually choose your answer.

The popup shows one of:

- `ВЯРНО`
- `НЕВЯРНО`
- `ГРЕШКА`

## Debugging

Errors are written to `quiz_helper_error.log`.

Screenshots are not saved by default. To save selected crops while debugging:

```env
DEBUG_SAVE_SCREENSHOTS=true
```

Debug crops are written to `debug_screenshots/`.

## Development

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Run checks:

```powershell
python -m unittest test_main.py
python -m compileall main.py test_main.py
```

## Repository Safety

The repository ignores `.env`, virtual environments, logs, cached Python files, and debug screenshots. Do not commit API keys or screenshots containing private information.

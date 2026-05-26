# Security and Privacy

## Scope

Quiz Helper is a local desktop utility. It does not click pages, submit answers, inject JavaScript, read browser DOM, or automate a website.

## Secrets

API keys belong in `.env`. The repository ignores `.env` by default.

If an API key is accidentally published, rotate it immediately in the provider dashboard and remove it from git history.

## Screenshot Handling

Selected screenshot crops are kept in memory by default. They are only saved when `DEBUG_SAVE_SCREENSHOTS=true`.

## Reporting Issues

When reporting an issue, do not include API keys, screenshots with private information, or full `.env` contents.


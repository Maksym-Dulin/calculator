# Telegram Calculator Bot

An inline-keyboard calculator bot for Telegram, built with **aiogram 3.x**.
The whole calculator lives in a single message — every tap edits that message
in place, mimicking a real calculator. Expressions are evaluated **safely**
via a whitelisted AST walker (no `eval()`).

```
[ C ] [ ⌫ ] [ ( ] [ ) ]
[ 7 ] [ 8 ] [ 9 ] [ / ]
[ 4 ] [ 5 ] [ 6 ] [ * ]
[ 1 ] [ 2 ] [ 3 ] [ - ]
[ 0 ] [ . ] [ = ] [ + ]
```

## Features

- Single-message UI via `InlineKeyboardMarkup` + `edit_text` — no message spam.
- Safe evaluation: `ast.parse` + a node whitelist (`+ - * /`, parentheses,
  unary `±`). Function calls, names, imports and `**` are rejected.
- Double-Tap protection: the "message is not modified" Telegram error is
  swallowed silently.
- Error handling: `Ошибка: деление на 0` and `Ошибка выражения`.
- `C` resets to `0`; `⌫` deletes the last character.

## Requirements

- Python 3.11+
- Dependencies in `requirements.txt` (`aiogram`, `python-dotenv`)

## Setup

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Provide the token. Either export it:

   ```bash
   export BOT_TOKEN="123456789:AA..."
   ```

   or copy `.env.example` to `.env` and fill it in:

   ```bash
   cp .env.example .env
   # then edit .env
   ```

4. Run:

   ```bash
   python main.py
   ```

Open the bot in Telegram and send `/start`.

## Security

The bot token is a secret and is **never** stored in the code. It is read from
the `BOT_TOKEN` environment variable (or a git-ignored `.env`). Do not commit
`.env` — `.gitignore` already excludes it.

## License

MIT — see [LICENSE](LICENSE).

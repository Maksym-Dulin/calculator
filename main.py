"""
Telegram Calculator Bot (aiogram 3.x)

A single-message inline-keyboard calculator that mimics a real calculator.
Expressions are evaluated safely via a whitelisted AST walker — no eval().

Run:
    export BOT_TOKEN="123456:ABC..."
    python main.py
"""

import ast
import asyncio
import logging
import operator
import os
from typing import Final

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

# Optional: load variables from a local .env file during development.
# Never commit .env — the token is a secret (see .gitignore).
try:
    from dotenv import load_dotenv

    load_dotenv()
except ModuleNotFoundError:
    pass

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = Router()

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
# In-memory per-chat expression store. Keyed by chat id.
# For a production deployment behind multiple workers, swap this for Redis/FSM.
EXPRESSIONS: dict[int, str] = {}

DEFAULT_DISPLAY: Final[str] = "0"

# ---------------------------------------------------------------------------
# Keyboard
# ---------------------------------------------------------------------------
# Callback data is a simple "calc:<token>" string. Tokens are the button
# payloads; UI labels differ from payloads for a couple of keys (⌫, =).
KEYBOARD_LAYOUT: Final[list[list[tuple[str, str]]]] = [
    [("C", "C"), ("⌫", "DEL"), ("(", "("), (")", ")")],
    [("7", "7"), ("8", "8"), ("9", "9"), ("/", "/")],
    [("4", "4"), ("5", "5"), ("6", "6"), ("*", "*")],
    [("1", "1"), ("2", "2"), ("3", "3"), ("-", "-")],
    [("0", "0"), (".", "."), ("=", "="), ("+", "+")],
]

CALLBACK_PREFIX: Final[str] = "calc"


def build_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=label, callback_data=f"{CALLBACK_PREFIX}:{token}"
            )
            for label, token in row
        ]
        for row in KEYBOARD_LAYOUT
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------------------------------------------------------------------------
# Safe expression evaluation (no eval / no exec)
# ---------------------------------------------------------------------------
_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}

_ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_node(node: ast.AST) -> float:
    """Recursively evaluate a whitelisted AST node. Raises on anything else."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)

    # Numeric literal (int / float).
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Only numeric literals are allowed")
        return node.value

    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _ALLOWED_BINOPS:
            raise ValueError(f"Operator {op_type.__name__} not allowed")
        return _ALLOWED_BINOPS[op_type](_eval_node(node.left), _eval_node(node.right))

    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in _ALLOWED_UNARYOPS:
            raise ValueError(f"Unary operator {op_type.__name__} not allowed")
        return _ALLOWED_UNARYOPS[op_type](_eval_node(node.operand))

    raise ValueError(f"Disallowed expression node: {type(node).__name__}")


def safe_calculate(expression: str) -> str:
    """
    Evaluate an arithmetic expression string safely.

    Returns the formatted result, or raises ZeroDivisionError / SyntaxError
    (ValueError is normalized to SyntaxError for uniform handling upstream).
    """
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        raise
    try:
        result = _eval_node(tree)
    except ZeroDivisionError:
        raise
    except (ValueError, TypeError) as exc:
        # Treat semantic rejections as an invalid expression.
        raise SyntaxError(str(exc)) from exc

    # Present integers without a trailing ".0".
    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return str(result)


# ---------------------------------------------------------------------------
# Display rendering
# ---------------------------------------------------------------------------
def render_display(chat_id: int) -> str:
    expr = EXPRESSIONS.get(chat_id, "")
    return f"<code>{expr or DEFAULT_DISPLAY}</code>"


async def safe_edit(callback: CallbackQuery, text: str) -> None:
    """
    Edit the message text, swallowing the 'message is not modified' error that
    Telegram raises on identical content (Double-Tap protection).
    """
    if callback.message is None:
        return
    try:
        await callback.message.edit_text(
            text, reply_markup=build_keyboard(), parse_mode="HTML"
        )
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            # Identical content — nothing to do, just acknowledge the tap.
            return
        raise


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    EXPRESSIONS[message.chat.id] = ""
    await message.answer(
        f"<code>{DEFAULT_DISPLAY}</code>",
        reply_markup=build_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith(f"{CALLBACK_PREFIX}:"))
async def on_button(callback: CallbackQuery) -> None:
    if callback.message is None:
        await callback.answer()
        return

    chat_id = callback.message.chat.id
    token = callback.data.split(":", 1)[1]
    expr = EXPRESSIONS.get(chat_id, "")

    if token == "C":
        expr = ""

    elif token == "DEL":
        expr = expr[:-1]

    elif token == "=":
        if not expr:
            await callback.answer()
            return
        try:
            expr = safe_calculate(expr)
        except ZeroDivisionError:
            EXPRESSIONS[chat_id] = ""
            await safe_edit(callback, "Ошибка: деление на 0")
            await callback.answer()
            return
        except SyntaxError:
            EXPRESSIONS[chat_id] = ""
            await safe_edit(callback, "Ошибка выражения")
            await callback.answer()
            return

    else:
        # Digit, dot, operator, or parenthesis.
        # If display currently shows a bare "0" (or is empty), a fresh digit
        # replaces it so we don't get "07"; operators append normally.
        if expr in ("", "0") and token.isdigit():
            expr = token
        else:
            expr += token

    EXPRESSIONS[chat_id] = expr
    await safe_edit(callback, render_display(chat_id))
    await callback.answer()


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
async def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Environment variable BOT_TOKEN is not set")

    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)

    logger.info("Calculator bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Calculator bot stopped")

"""Telegram webhook. Handlers translate updates into Onboarding calls; logic is in services."""

import hmac
import logging
from http import HTTPStatus
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.schemas import bot
from app.schemas.bot import Reply
from app.services.onboarding import Onboarding, help_text, unknown_text
from app.services.telegram_ui import send_reply

logger = logging.getLogger(__name__)
router = APIRouter()

Context = ContextTypes.DEFAULT_TYPE


def _onboarding(context: Context) -> Onboarding:
    service: Onboarding = context.application.bot_data["onboarding"]
    return service


async def _send(update: Update, context: Context, reply: Reply) -> None:
    if update.effective_chat is not None:
        await send_reply(context.bot, update.effective_chat.id, reply)


def _chat_id(update: Update) -> int:
    assert update.effective_chat is not None
    return update.effective_chat.id


def _args(context: Context) -> str:
    return " ".join(context.args or [])


async def on_start(update: Update, context: Context) -> None:
    await _send(update, context, await _onboarding(context).start(_chat_id(update)))


async def on_help(update: Update, context: Context) -> None:
    await _send(update, context, help_text())


async def on_profile(update: Update, context: Context) -> None:
    await _send(update, context, await _onboarding(context).show_profile(_chat_id(update)))


async def on_prefs(update: Update, context: Context) -> None:
    await _send(update, context, await _onboarding(context).show_preferences(_chat_id(update)))


async def on_roles(update: Update, context: Context) -> None:
    reply = await _onboarding(context).set_roles(_chat_id(update), _args(context))
    await _send(update, context, reply)


async def on_locations(update: Update, context: Context) -> None:
    reply = await _onboarding(context).set_locations(_chat_id(update), _args(context))
    await _send(update, context, reply)


async def on_minscore(update: Update, context: Context) -> None:
    reply = await _onboarding(context).set_min_score(_chat_id(update), _args(context))
    await _send(update, context, reply)


async def on_delete(update: Update, context: Context) -> None:
    await _send(update, context, _onboarding(context).ask_delete())


async def on_document(update: Update, context: Context) -> None:
    message = update.effective_message
    if message is None or message.document is None:
        return
    doc = message.document
    reply = await _onboarding(context).receive_cv(
        _chat_id(update), doc.file_id, doc.file_unique_id, doc.file_name, doc.file_size
    )
    await _send(update, context, reply)


async def on_text(update: Update, context: Context) -> None:
    message = update.effective_message
    if message is None or not message.text:
        return
    replied = message.reply_to_message
    if (
        replied is not None
        and replied.from_user is not None
        and replied.from_user.id == context.bot.id
        and (replied.text or "").startswith(bot.EDIT_PROMPT)
    ):
        reply = await _onboarding(context).receive_edit(
            _chat_id(update), message.message_id, message.text
        )
    else:
        reply = unknown_text(message.text)
    await _send(update, context, reply)


async def on_button(update: Update, context: Context) -> None:
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    service, chat_id = _onboarding(context), _chat_id(update)
    match query.data:
        case bot.CONSENT:
            reply = await service.consent(chat_id)
        case bot.CONFIRM_PROFILE:
            reply = await service.confirm_profile(chat_id)
        case bot.EDIT_PROFILE:
            reply = service.ask_edit()
        case bot.DELETE_YES:
            reply = await service.delete(chat_id)
        case bot.DELETE_NO:
            reply = Reply("Nothing was deleted.")
        case _:
            return
    # Remove the buttons so an old message cannot be tapped twice.
    await query.edit_message_reply_markup(reply_markup=None)
    await _send(update, context, reply)


async def on_error(update: object, context: Context) -> None:
    # Type only: messages can contain CV text or tokens.
    logger.error("telegram handler failed: %s", type(context.error).__name__)
    if isinstance(update, Update) and update.effective_chat is not None:
        await send_reply(
            context.bot,
            update.effective_chat.id,
            Reply("Sorry, something went wrong. Please try again."),
        )


def build_application(
    token: str, onboarding: Onboarding
) -> Application[Any, Any, Any, Any, Any, Any]:
    app = Application.builder().token(token).updater(None).build()
    app.bot_data["onboarding"] = onboarding
    commands = {
        "start": on_start,
        "help": on_help,
        "profile": on_profile,
        "prefs": on_prefs,
        "roles": on_roles,
        "locations": on_locations,
        "minscore": on_minscore,
        "delete": on_delete,
    }
    for name, handler in commands.items():
        app.add_handler(CommandHandler(name, handler))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.Document.ALL, on_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    return app


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request) -> Response:
    settings = request.app.state.settings
    application = getattr(request.app.state, "telegram", None)
    secret = settings.telegram_webhook_secret
    if application is None or secret is None:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE, "Telegram is not configured")
    given = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(given.encode(), secret.get_secret_value().encode()):
        raise HTTPException(HTTPStatus.FORBIDDEN)
    update = Update.de_json(await request.json(), application.bot)
    await application.process_update(update)
    return Response(status_code=HTTPStatus.OK)

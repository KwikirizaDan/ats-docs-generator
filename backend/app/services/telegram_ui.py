"""Reply -> Telegram message."""

from telegram import Bot, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode

from app.schemas.bot import Reply


def markup(reply: Reply) -> InlineKeyboardMarkup | ForceReply | None:
    if reply.force_reply:
        return ForceReply(selective=True)
    if reply.buttons:
        return InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(b.label, callback_data=b.data) for b in row]
                for row in reply.buttons
            ]
        )
    return None


async def send_reply(bot: Bot, chat_id: int, reply: Reply) -> None:
    await bot.send_message(
        chat_id=chat_id,
        text=reply.text,
        parse_mode=ParseMode.HTML,
        reply_markup=markup(reply),
        disable_web_page_preview=True,
    )

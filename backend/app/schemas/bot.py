from dataclasses import dataclass, field


@dataclass(frozen=True)
class Button:
    label: str
    data: str


@dataclass(frozen=True)
class Reply:
    """A chat message, independent of Telegram. `text` is Telegram HTML."""

    text: str
    buttons: list[list[Button]] = field(default_factory=list)
    force_reply: bool = False


# Callback data
CONSENT = "consent"
CONFIRM_PROFILE = "profile:confirm"
EDIT_PROFILE = "profile:edit"
DELETE_ASK = "delete:ask"
DELETE_YES = "delete:yes"
DELETE_NO = "delete:no"

# The edit prompt doubles as a marker: a reply to it is a profile correction.
EDIT_PROMPT = "✏️ What should I change?"

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from telegram.error import NetworkError

from app.api import poll


async def test_poll_processes_updates_and_survives_network_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offsets: list[int | None] = []
    processed: list[int] = []
    pauses: list[float] = []
    batches: list[Any] = [
        [SimpleNamespace(update_id=10), SimpleNamespace(update_id=11)],
        NetworkError("offline"),
        [SimpleNamespace(update_id=12)],
        asyncio.CancelledError(),
    ]

    async def get_updates(offset: int | None, **kwargs: Any) -> Any:
        offsets.append(offset)
        batch = batches.pop(0)
        if isinstance(batch, BaseException):
            raise batch
        return batch

    async def process_update(update: Any) -> None:
        processed.append(update.update_id)

    async def fake_sleep(seconds: float) -> None:
        pauses.append(seconds)

    monkeypatch.setattr(poll.asyncio, "sleep", fake_sleep)
    application = SimpleNamespace(
        bot=SimpleNamespace(get_updates=get_updates), process_update=process_update
    )
    with pytest.raises(asyncio.CancelledError):
        await poll.poll(application)

    assert processed == [10, 11, 12]
    assert offsets == [None, 12, 12, 13]
    assert pauses == [5]

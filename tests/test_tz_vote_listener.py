import datetime
import types

from TDTbot.cogs import vote_listener

UTC = datetime.UTC


class Pin:
    def __init__(self, age):
        self.created_at = datetime.datetime.now(UTC) - age
        self.unpinned = False

    async def unpin(self):
        self.unpinned = True


class Channel:
    def __init__(self, pins):
        self._pins = pins
        self.pinned = []

    async def pins(self):
        return self._pins

    async def fetch_message(self, mid):
        channel = self

        class Message:
            reactions = (
                types.SimpleNamespace(emoji="👍", count=22, me=True),
                types.SimpleNamespace(emoji="💩", count=1, me=True),
            )

            async def pin(self):
                channel.pinned.append(1)

            async def add_reaction(self, emoji):
                pass

        return Message()


async def test_pins_older_than_90_days_are_replaced_whatever_the_host(host_tz):
    """Regression: the host's local clock was read as UTC, so the 90 days were off by the host's UTC offset."""
    day = datetime.timedelta(days=1)
    pins = [Pin(day) for _ in range(40)]
    pins += [Pin(90 * day + datetime.timedelta(hours=2)), Pin(90 * day - datetime.timedelta(hours=2))]
    channel = Channel(pins)
    bot = types.SimpleNamespace(user="the bot", get_channel=lambda cid: channel)
    payload = types.SimpleNamespace(member="a member", emoji="👍", channel_id=1, message_id=2)

    await vote_listener.Listener(1).parse_votes(payload, bot)

    assert [pin.unpinned for pin in pins[40:]] == [True, False]  # only the one past 90 days
    assert channel.pinned == [1]

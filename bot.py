import discord  # type: ignore

from . import param
from .botcore import BotCore


class MainBot(BotCore):
    """The class that is the TDTbot"""
    activity_name = 'your suggestions and issues, DM me'
    activity_type = discord.ActivityType.listening
    emoji_roles_enabled = True
    sync_app_commands = True

    @classmethod
    def default_config(cls):
        return param.rc

    def make_intents(self):
        intents = super().make_intents()
        intents.members = True  # welcome messages, role handling and the member commands
        return intents

    def tdt(self):
        """The TDT guild (kept for the cogs; see BotCore.home_guild)"""
        return self.home_guild()

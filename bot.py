import logging

import discord  # type: ignore

from . import param
from .botcore import BotCore

logger = logging.getLogger("discord." + __name__)


async def answer_slash(ctx):
    """Make sure a slash invocation of a hybrid command was answered.

    Many commands only act (purge a channel, post elsewhere, assign roles) and say nothing; as a text command
    that is fine, but Discord shows a slash command that is not answered as "The application did not respond".
    Nothing happens for text commands, or for a slash command that said something."""
    interaction = ctx.interaction
    if interaction is None:
        return
    try:
        if not interaction.response.is_done():
            await interaction.response.send_message("Done.", ephemeral=True)
        elif (await interaction.original_response()).flags.loading:  # deferred, but nothing followed
            await interaction.edit_original_response(content="Done.")
    except discord.HTTPException:
        logger.warning('Could not answer the slash command "%s".', ctx.command, exc_info=True)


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

    async def on_command_completion(self, ctx):
        await super().on_command_completion(ctx)
        await answer_slash(ctx)

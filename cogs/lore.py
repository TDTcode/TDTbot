import discord  # type: ignore # noqa: F401
from discord.ext import commands  # type: ignore
from .. import param
import random
import logging
import re

logger = logging.getLogger('discord.' + __name__)
_regex = r"### ?(?P<title>(?:\s?\w)+?) ?(?P<number>[IVXLCM]+)\n(?P<card>(?:.+\n?)+)"


def format_card(card):
    title = (card['title'] + ' ' + card['number']).strip()
    return f"**{title}**\n{card['card']}"


def roman_num(number):
    """Function to convert integer to Roman values"""
    num = [1, 4, 5, 9, 10, 40, 50, 90,
           100, 400, 500, 900, 1000]
    sym = ["I", "IV", "V", "IX", "X", "XL",
           "L", "XC", "C", "CD", "D", "CM", "M"]
    i = 12
    out = ""

    while number:
        div = number // num[i]
        number %= num[i]

        while div:
            out += sym[i]
            div -= 1
        i -= 1
    return out


class Lore(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command()
    async def lore(self, ctx, *, title: str = ''):
        """
        Lore
        """
        args = title.split()
        with open(param.rc('lore_file'), 'r') as f:
            content = f.read()
        lores = [i for i in re.finditer(_regex, content, re.MULTILINE) if i]
        if not args:
            return await ctx.send(format_card(random.choice(lores)))
        else:
            full = " ".join(args).lower().strip()
            title, num = full, None
            last = args[-1].strip()
            if last.isdecimal() and 0 < int(last) < 4000:
                title = " ".join(args[:-1]).lower().strip()
                num = roman_num(int(last))
            elif re.fullmatch("[IVXLCM]+", last.upper()):
                title = " ".join(args[:-1]).lower().strip()
                num = last.upper()
            cards = [i for i in lores if i['title'].lower().strip() == title]
            if not cards:  # the last word was part of the title (e.g. "Mix")
                title, num = full, None
                cards = [i for i in lores if i['title'].lower().strip() == title]
            if num:
                tmp = [i for i in cards if i['number'].strip() == num]
                cards = tmp if tmp else cards
            try:
                return await ctx.send(format_card(random.choice(cards)))
            except IndexError:
                msg = 'No lore card matches "{:}".'
                return await ctx.send(msg.format(" ".join(args)))


async def setup(bot):
    cog = Lore(bot)
    await bot.add_cog(cog)

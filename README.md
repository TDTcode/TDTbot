# TDTbot
A Discord bot for The Dream Team clan

[Privacy Policy](PRIVACY.md)

The shared core, [botcore](https://github.com/TDTcode/botcore), is a git submodule at `botcore/`. Clone with
`git clone --recurse-submodules`, or run `git submodule update --init` in an existing checkout.

### Dependancies
1) Python >= 3.11
2) discordpy >= 2.4 https://discordpy.readthedocs.io/en/latest/intro.html#installing
3) gitpython https://gitpython.readthedocs.io/en/stable/intro.html
4) pytz (installable with `conda` or `pip`)
5) humanize (installable with `conda` or `pip`)

### Install
In the `config` subdirectory create a file `token.txt` with your bot's token in it. See https://github.com/reactiflux/discord-irc/wiki/Creating-a-discord-bot-&-getting-a-token for help on bot tokens.

### Usage
- Run: `python3 -m TDTbot <optional flags>`
- Help/see options: `python3 -m TDTbot -h`
- The token can also be given with `-t`, or in the `TDT_TOKEN` / `DISCORD_TOKEN` environment variable. The bot exits
  with status 2 when there is none.

### Ubuntu systemd setup

See [setup/README.md](setup/README.md) for Ubuntu installation, systemd
configuration, and service management.

### Configuration
The default config file is `config/tdt.json`, defaults can be found near the top of `param.py`.

### Emoji Role Assignment
The bot can assign roles based on reactions to a message. Currently if you are adding a role assignment to the code of conduct message, you need to manually update `emoji2role` in `param.py` to include the new emoji and role. Otherwise you can add a new call to `self.bot.enroll_emoji_role` in `cogs/main.py` in the `__init__` function of `MainCommands`.

### Trick or Treat
A spooky game that runs on Halloween.

Intructions for initiation:
- Create a channel named "the_neighborhood" (or change the `_channel` variable in `cogs/trick_or_treat.py`)
- Create a message in `#manual_page` and copy the channel ID to `messages.trick_or_treat` in `param.py`
- Make sure `_game_on` is set to `"auto"` or `True` in `cogs/trick_or_treat.py`
- Create a role named "SPOOKY" (or change the `_role` variable in `cogs/trick_or_treat.py`)

### Snowball
A winter game that runs in December: every so often the bot calls a volley and players throw a snowball at
someone, or take cover, through private (ephemeral) menus. The most targeted player is Snowballed; if they took
cover, one of the players who threw at them is hit instead.

Instructions for initiation:
- Create a channel named "winter_wonderland" (or change the `_channel` variable in `cogs/snowball.py`)
- Create roles named "Snowballer" and "Snowballed" (or change `_role` / `_hit_role`); the bot needs Manage Roles
  and its top role must be above both
- Make sure `_game_on` is set to `"auto"` or `True` in `cogs/snowball.py`. The bot posts its own Join/Leave message.
- Admin commands: `snow_volley` (call a volley now), `snow_end` (finish the game); `snow_rankings` for everyone. All three are hybrid commands (`TDT$ snow_volley` or `/snow_volley`); the admin ones are hidden from non-admins in the slash picker.
- To test with short timings, set environment variables in seconds (`SNOWBALL_TMIN`, `SNOWBALL_TMAX`,
  `SNOWBALL_WINDOW`, `SNOWBALL_REFLECT_WINDOW`, `SNOWBALL_HIT_TIME`, `SNOWBALL_IDLE`), e.g.
  `SNOWBALL_WINDOW=30 SNOWBALL_TMAX=60 python3 -m TDTbot`. Invalid values are logged and ignored.

from pathlib import Path

from .botcore.config import Config

_config = Path(__file__).parent / 'config'  # static config files


class _Struct(object):
    def __init__(self, **entries):
        self.__dict__.update(entries)

    def __contains__(self, item):
        return item in self.__dict__

    def __getitem__(self, item):
        return self.__dict__[item]


channels = _Struct(debugging=721427624483749991,
                   manual_page=558136628590280704,
                   general_chat=867464907266719754,
                   content_hub=782901700990074910,
                   shaxxs_lodge=867464907266719754,
                   bounty_board=889587767212900362,
                   lfg_pvp=560270058224615425,
                   lfg_pve=878403478987366490,
                   lfg_shenanigans=878403991195766844,
                   lenny_laboratory=562412283268169739,
                   spicy_clips=746441485917880330,
                   tdt_events=637134842911260673,
                   champions_landing=1084331687305023529,
                   wit_category=639147967131025453,
                   spicy_clips_supporters=1153123185043185694,
                   banning_channel=1239658247804420096,
                   welcome_wagon=932748539107356852,
                   art_atrium=1385350203522945075,
                   )

emojis = _Struct(destiny_2=878802171913732118,
                 minecraft=878806389399625789,
                 apex=878807665038491668,
                 overwatch2=1034229453817126984,
                 StrangeCoin=319276617727737866,
                 lenny=333101455856762890,
                 OGTriggered=433210982647595019,
                 never=588737463376412692,
                 call_of_duty=1046956005361188904,
                 gold=1058304371940655185,
                 tdt_bruh=857429157508284453,
                 wit=1069494785716518952,
                 helldiver2=1300244446025093132,
                 warframe=1300244078117781524,
                 space_marine_2=1300247394692239431,
                 cod_bo6=1324177150097490001,
                 deadlock=1324177148608516169,
                 marvel_rivals=1324177147602141254,
                 boarderlands=1427029251063943259,
                 )

guilds = _Struct(tdt=164589623459184640)

messages = _Struct(CoC=564687308478087198,
                   wolfpack=945717800788447282,
                   trick_or_treat=1555222853497126965,
                   games=564687308478087198,
                   wit_pvp=1140151464732397628,
                   wit_pve=1109211558229323927,
                   )

roles = _Struct(
                # main roles
                recruit=563067424719634452,
                community=736052778396287026,
                community_plus=857702905934250025,
                member=318266595187228672,
                devoted=611745292899057694,
                admin=318255861002928129,
                supporter=1006390128907919411,
                tdt_peeps=878812130453905420,
                artist=1385411116498157598,
                # game roles
                destiny_2=878812130453905420,  # kept for backwards compatibility
                d2pvp=1140789426319003738,
                d2pve=1140788917474426920,
                wit_initiate=1158152616782614668,
                space_marine_2=1300249852638396426,
                warframe=1300249523951505418,
                minecraft=1300249136645275688,
                helldivers2=1300249391088799764,
                call_of_duty=1320268864080187423,
                marvel_rivals=1320268692268908645,
                deadlock=1324178731333324912,
                boarderlands=1427030059914498271,
                )

users = _Struct(electro=221778796250923008,
                mesome=160087397873221632,
                stellar=332355011919085582,
                wator=722927617740767344,
                em=533862306132787200,
                )

# roles
emoji2role = {emojis.tdt_bruh: roles.tdt_peeps,
              "⚔️": roles.d2pvp,
              "☠️": roles.d2pve,
              "🎨": roles.artist,
              emojis.minecraft: roles.minecraft,
              emojis.helldiver2: roles.helldivers2,
              emojis.warframe: roles.warframe,
              emojis.space_marine_2: roles.space_marine_2,
              emojis.cod_bo6: roles.call_of_duty,
              emojis.deadlock: roles.deadlock,
              emojis.marvel_rivals: roles.marvel_rivals,
              emojis.boarderlands: roles.boarderlands,
              }

role2emoji = {v: k for k, v in emoji2role.items()}


# Defaults for parameters. Anything that is not here comes from botcore (prefix, config/token/log file names,
# timezone, event_reminders, log_channel, ...); see botcore/config.py.
defaults = {
    'channel':         'devoted_chat',
    'channel_aliases': channels,  # friendly channel names, see BotCore.find_channel
    'admin_role_ids':  [roles.admin, roles.devoted],
    'home_guild_id':   guilds.tdt,
    'privacy_url':     'https://github.com/TDTcode/TDTbot/blob/master/PRIVACY.md',
    'emoji_debug_user': users.stellar,  # log emoji-role handling for this user
    'roast_file':      str(_config / 'roasts.txt'),
    'lore_file':       str(_config / 'lore.md'),
    'welcome_file':    str(_config / 'welcome.md'),
    'art_file':        str(_config / 'art_atrium.md'),
    'nemeses':         [users.electro, users.wator, users.em],
    'ignore_list':     ['lfg_pvp', 'lfg_pve', 'lenny_laboratory', 'manual_page',
                        'tdt_events', 'devoted_chat', 'banning_channel'],
    'event_channel':   'tdt_events',
    'chron_channel':   'debugging',
    'fashion_channel': 'debugging',
}


class TDTConfig(Config):
    """botcore's Config plus TDT's roasts, and the conversion of names in the config file to ids"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self['roasts'] = []
        self.read_roasts()

    def read_config(self, fn=None):
        """Parse the config file, and update self with content"""
        out = super().read_config(fn)
        self.string2ids()
        return out

    def read_roasts(self, fn=None, add=True):
        """Read roast file, one line per roast"""
        if fn is None:
            fn = self.dget('roast_file')
        with open(fn, 'r') as f:
            lines = list(filter(None, [i.strip() for i in f.readlines()]))
        if add:
            self['roasts'].extend(lines)
        else:
            self['roasts'] = lines
        return self['roasts']

    def string2ids(self, *keys):
        """Convert strings to integer IDs if possible, silently ignore if not"""
        if not keys:
            keys = self.keys()
        for key in keys:
            if key not in self:
                continue
            if not isinstance(self[key], str):
                continue
            if self[key].isdigit():
                self[key] = int(self[key])
            elif "channel" in key or key == "ignore_list":
                if self[key] in channels:
                    self[key] = channels[self[key]]
            elif key == "nemeses":
                self[key] = [users[i] for i in self[key].split(',')]


rc = TDTConfig(defaults, root=Path(__file__).parent, name='tdt')

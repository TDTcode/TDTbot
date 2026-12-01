from .botcore.runner import run


def _add_options(parser):
    parser.add_argument('-r', '--roasts', default=None, type=str, help='Use provided roast file.')


def _configure(config, args):
    config.read_roasts(args.roasts, add=False)


run(__package__, extend_parser=_add_options, configure=_configure)

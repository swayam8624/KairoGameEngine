"""Deterministic authored 2D starter layouts, using existing native game rules.

These are project-local documents, not alternate executables or runtime
plugins. The existing World2D editor, native validator, and Player remain the
format and gameplay authorities. No source sample is modified.
"""
from kairo_world2d_editor import Actor, World

# Each variant defines a different collision layout, objective placement,
# palette and (where applicable) moving patrols or gravity-based platforming.
# Cells use the same 16-pixel tile scale as the native Player.
SPECS = {
    'maze': dict(title='LABYRINTH', size=(24, 12), mode='topdown',
                 walls=[(6, y) for y in range(1, 10) if y != 8]
                     + [(12, y) for y in range(2, 11) if y != 3]
                     + [(18, y) for y in range(1, 10) if y != 8],
                 spawn=(2, 2), coins=[(9, 9), (15, 2), (21, 9)], goal=(21, 2),
                 hazards=[], patrols=[], colors={0:0x172338, 1:0x475a80, 8:0x253650, 4:0xffcf66}),
    'treasure': dict(title='TREASURE ISLAND', size=(24, 12), mode='topdown',
                     walls=[(x, 5) for x in range(4, 20) if x not in (7, 15)]
                         + [(11, y) for y in range(1, 5)],
                     spawn=(2, 2), coins=[(4, 3), (9, 2), (19, 2), (5, 9), (17, 8), (21, 9)],
                     goal=(21, 5), hazards=[(13, 7), (8, 7)], patrols=[],
                     colors={0:0x17342d, 1:0x4b6950, 8:0x284b45, 4:0xf5c26b}),
    'patrol': dict(title='RELAY INFILTRATION', size=(24, 12), mode='topdown',
                   walls=[(x, 4) for x in range(3, 21) if x not in (5, 18)]
                       + [(x, 8) for x in range(3, 21) if x not in (9, 17)],
                   spawn=(2, 2), coins=[(20, 2), (6, 6), (20, 10)], goal=(2, 10),
                   hazards=[(12, 6)], patrols=[(11, 2, 32), (14, 6, 32), (12, 10, 32)],
                   colors={0:0x1e202f, 1:0x526077, 8:0x313648, 5:0xf27472}),
    'jumpcourse': dict(title='SKYLINE JUMP COURSE', size=(32, 12), mode='platform',
                       walls=[(x, 8) for x in (6, 7, 14, 15, 22, 23)],
                       spawn=(2, 10), coins=[(5, 10), (12, 10), (20, 10), (27, 10)],
                       goal=(29, 10), hazards=[(9, 10), (17, 10), (25, 10)], patrols=[],
                       colors={0:0x252b47, 1:0x67758f, 8:0x384966, 4:0xf7cd7d}),
}


def apply_variant(project, key):
    """Replace the copied base level with a new, independently editable map."""
    spec = SPECS[key]
    config = project / 'Config'
    source = config / ('Worlds/climb.k2d' if spec['mode'] == 'platform' else 'World.k2d')
    world = World.parse(source.read_bytes())
    width, height = spec['size']
    world.size = (width, height)
    world.mode = spec['mode']
    world.camera = (min(16, width), min(10, height), 55)
    world.motion = (4, 2, 19)
    world.colors.update(spec['colors'])
    cells = [['#' if x in (0, width-1) or y in (0, height-1) else '.'
              for x in range(width)] for y in range(height)]
    for x, y in spec['walls']:
        cells[y][x] = '#'
    world.map = [''.join(row) for row in cells]
    world.background = [''.join('~' if (x + 2*y) % 9 == 0 else '.'
                                for x in range(width)) for y in range(height)]
    world.actors = []

    def actor(kind, pos, sprite, size=12, travel=0):
        x, y = pos
        if cells[y][x] != '.':
            raise ValueError('Template actor overlaps a wall')
        # Platform actors rest on the last floor row. Top-down actors are
        # centered in their cell and have enough clearance for tile corridors.
        offset = (16-size)//2
        world.actors.append(Actor(len(world.actors)+1, kind, x*16+offset,
                                  y*16+(16-size if world.mode == 'platform' else offset),
                                  size, size, sprite, travel))

    actor('player', spec['spawn'], 'hero')
    for position in spec['coins']:
        actor('collect', position, 'coin', 10)
    actor('goal', spec['goal'], 'goal')
    for position in spec['hazards']:
        actor('hazard', position, 'hazard')
    for x, y, travel in spec['patrols']:
        actor('patrol', (x, y), 'hazard', travel=travel)
    (config / 'World.k2d').write_bytes(world.encode())
    # Single-level campaign: no unreferenced copied climb level.
    (config / 'Worlds/climb.k2d').unlink()
    (config / 'Worlds').rmdir()
    (config / 'Campaign.kcampaign').write_text(
        'kairo-campaign 1\ntitle "' + spec['title'] + '"\nlevels 1\nmain\n'
        'mix 70 80\ncollect 660 90 70\ndeath 160 160 85\ncomplete 880 250 70\n', encoding='ascii')
    (project / 'README.md').write_text(
        '# ' + spec['title'] + '\n\nCollect every core and reach the exit. '
        'Move with WASD or arrows, jump with Space in platform mode, P pauses, '
        'R restarts, and N begins a new game. Avoid red hazards and moving patrols. '
        'Open the World2D editor to change the map, palette, actors or campaign. '
        'The native Player provides collision, collection, checkpoints and export.\n',
        encoding='utf-8')

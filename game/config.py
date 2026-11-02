"""config.py: every setting you are likely to change lives here (pilot build)."""

TITLE = "Night Forest - Study"
BUILD = "study"
PARTICIPANT_ID = "P00"          # or run:  python main.py P03

# --- window
SCREEN_W, SCREEN_H = 960, 540
FPS = 60

# --- forest (the same seed gives the same forest every time, so every participant plays the same map)
MAP = dict(
    w=44, h=30,                 # forest size in tiles (bigger forest: more to explore)
    seed=37,                    # overridden per round by MAP_SEEDS below
    max_trees=675,              # the spacing rules below decide how many really fit
    spacing_open=2.2,           # trees in open areas are at least this far apart (tiles)
    spacing_dense=1.5,          # trees in denser woodland are at least this far apart (tiles)
    clear_radius=3.0,           # no trees this close to the start
    lanterns=8,
    min_start_distance=14.0,    # lanterns start at least this far from the player
    glades=3,                   # clearings, each with a landmark (shrine, standing stones, mushroom ring)
    glade_radius=3.3,
    ponds=3,                    # scenery pools
    min_spacing=8.5,            # lanterns are at least this far apart
)
TIME_LIMIT = 300                # seconds per round. Shown on screen (same in both conditions). It gives the task urgency and caps the session length.

# --- STUDY FOCUS: the only thing that differs between the two conditions is the mini-map (top right).
# Everything below that is not needed for that comparison is switched OFF so it cannot distract or confound the results.
# The code is still there: set a flag to True to bring a feature back for a different build.
SHRINES = False                 # side task: light shrines (safe zones). Off: the glades are just scenery.
EXTRAS = False                  # torn pages, oil flasks, the well, bramble slowing
ALTAR = False                   # act three: carry the lanterns to the Heart. Off: the round ends when the last lantern is found.
SURGES_ON = True                # fog surges at set times (same for everyone, both conditions): ambient weather, no task, makes the forest less static
MESSAGES = False                # on-screen story lines
RECAP = False                   # True = always show the end-screen route map. False = only after the practice round and the final round (after round 1 it would show the no-map group a map)

# --- player
WALK_SPEED = 2.2                # tiles per second
SPRINT_SPEED = 4.0              # hold Shift
SPRINT_SECONDS = 4.0            # stamina: seconds of sprinting before you run out of breath
SPRINT_RECOVER = 7.0            # seconds to get your breath back
TURN_SPEED = 2.0                # radians per second (keyboard)
MOUSE_PITCH_SENS = 0.004        # looking up and down with the mouse (fraction of full range per pixel)
MOUSE_SENSITIVITY = 0.0025      # radians per pixel (press M to switch mouse look on)

# --- the shadow
SHADOW_SPEED = 1.0              # tiles per second. Always slower than walking:
SHADOW_RAMP = 0.04              # extra speed for every lantern you have found (tension builds). Always capped at SHADOW_MAX_RATIO.
RELIGHT_HOLD = 0                # seconds you must hold F beside a lantern (0 = just walk into it, as before; try 1.5 for a harder, slower version)
ALTAR_HOLD = 4.0                # seconds you must stand in the light of the Heart (the finale) while the shadow closes in
SURGES = [(100, 118), (220, 238), (340, 358)]   # times (s) when the fog surges in and your light shrinks. Same for everyone.
SHRINE_SAFE = 3.5               # a lit shrine keeps the shadow this many tiles away
SHRINE_HEAL = 6                 # health per second you regain standing in a lit shrine
#                # seconds you must hold F next to a lantern to relight it (0 = automatic pickup). You are slowed while you do.
RELIGHT_HEAL = 15               # health restored when you find a lantern (and the shadow is pushed back)
RELIGHT_FREEZE = 3.0            # seconds the shadow is stunned after a lantern is found
SHADOW_MAX_RATIO = 0.6          # ...it can never be faster than this share of walking speed
SHADOW_DAMAGE = 25              # health lost per hit (100 health)
SHADOW_FREEZE = 2.5             # seconds it pauses after a hit
SHADOW_START = (0.55, 0.55)     # where it begins, as a share of the map (about 17 tiles from the player: it is felt early)

# --- light
FLASK_SECONDS = 25.0           # an oil flask makes your light burn brighter for this long
NOTE_HEAL = 6                  # torn pages: a little health and a piece of the story
WELL_HEAL = 25                 # the well: one drink, restores health and stamina
BRAMBLE_SLOW = 0.7             # speed multiplier while pushing through brambles
NOTE_TEXT = ["A torn page: 'We followed the lanterns in. None of us found the way out.'",
             "A torn page: 'It is slow. Walk, rest, keep moving. Running only wears you out.'",
             "A torn page: 'The old shrines still hold light. Stand in the glow and it cannot reach you.'",
             "A torn page: 'Eight lanterns lit this forest once. Someone put them out, one by one.'",
             "A torn page: 'Carry them to the Heart. It remembers the way home.'",
             "A torn page: 'If you are reading this, you are further than we ever got. Keep going.'"]
NEAR_RANGE = 11.0               # how close (tiles) the nearest lantern must be before the "getting warmer" cue starts (guidance only starts inside this range, so you still explore)
LANTERN_SEE = 1.0               # how far you can see a lantern, as a multiple of your torch range (was 1.8: you could spot them from across the forest)
VIEW_RANGE = 9.0                # how far (tiles) your torch lets you see. Shrinks when the shadow is near
FOV = 1.15                      # field of view (radians)

# --- STUDY DESIGN. Two maps of matched difficulty (same route length, same tree count) so nobody replays a map.
# Seeds were chosen by comparing route length / tree count / lantern distance over seeds 1-59 (see README).
# DIFFICULTY: "normal" or "hard". Same in both conditions. "hard" shortens your view and the warmth cue, so finding your way matters more; the maps stay the same size and matched
# (this makes a navigation aid like the mini-map more useful). Set it once before the session.
DIFFICULTY = "normal"
if DIFFICULTY == "hard":
    VIEW_RANGE = 7.0            # you see less of the forest around you
    NEAR_RANGE = 7.0            # the warmth cue only starts closer to a lantern, so you search more

MAP_SEEDS = {"A": 33, "B": 81, "P": 87}   # P = practice map (never used in a recorded round)

# Counterbalancing: participant number n gets row (n-1) % 4. Each row = [(hud, map) for round 1, (hud, map) for round 2].
# Every HUD condition appears equally often first/second and on each map, so order and map are not confounded with HUD.
SCHEDULE = [
    [("with", "A"), ("without", "B")],
    [("without", "A"), ("with", "B")],
    [("with", "B"), ("without", "A")],
    [("without", "B"), ("with", "A")],
]

# --- data logging: one row per recorded round is added to data/rounds.csv
LOG_ROUNDS = True

# --- HUD conditions. Each is a list of features (see hud.py). The researcher's schedule decides which one a round uses.
# Atmosphere effects, identical in BOTH conditions (they make the game look and sound nicer, and they carry no map information):
#   orbs = small lights beside your lantern, one per lantern found   blood/cracks = red mist and a cracking lantern when hurt
#   cold = blue frost, cold flame and whispers when the shadow is near   ping = heartbeat when the shadow is near
#   glow = your lantern burns brighter as a lost lantern gets closer     beacon = faint shaft of light above lanterns in view
# NOT included: "trail" (glowing footprints), because they show where you have been, which is what the mini-map does.
ATMOSPHERE = ["orbs", "blood", "cracks", "cold", "ping", "glow", "beacon"]
# WHICH STUDY TO RUN. Change this one word, nothing else.
#   "minimap" : HUD with vs without the mini-map (top right)
#   "arrow"   : HUD with vs without an arrow (top centre) that always points at the nearest lantern still to find
# Every other HUD item and all the atmosphere effects are identical in both conditions.
STUDY = "minimap"
FEATURE = {"minimap": "map", "arrow": "arrow"}[STUDY]
_BASE = ATMOSPHERE + ["count", "health", "near", "warn", "timer"]
HUD_MODES = {
    "with":    _BASE + [FEATURE],
    "without": list(_BASE),
}
_NAME = {"minimap": "mini-map", "arrow": "arrow"}[STUDY]
HUD_LABELS = {"with": "HUD with " + _NAME, "without": "HUD without " + _NAME}
BUILD = "study-" + STUDY       # saved in the game log so each row says which study it belongs to

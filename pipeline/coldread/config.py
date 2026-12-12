"""Analysis constants. Design defaults from PRD v0.2 section 6, not measured results."""

# Geometry (PRD 6.3)
GRID_CM = 300
DBSCAN_RADIUS_CM = 400
MIN_CLUSTER_ROUNDS = 5

# Publication gates (PRD 5.1, 6.3, 11.1)
N_MIN = 20
K_MIN = 5
SERIES_MIN = 2
LOSO_MAX_CENTRE_SHIFT_CM = 400
LOSO_TOP_N = 3

# Round phases (PRD 5.1, 6.1)
PHASES = ("prep", "0-20", "20-40", "40+", "action_all")
ACTION_PHASES = ("0-20", "20-40", "40+", "action_all")
PHASE_BOUNDS = {"0-20": (0.0, 20.0), "20-40": (20.0, 40.0), "40+": (40.0, None)}

# Cast classes (PRD 4.2 P0: placeable first)
PLACEABLE = {
    "cypher:trapwire", "cypher:cyber-cage",
    "killjoy:alarmbot", "killjoy:nanoswarm", "killjoy:turret",
    "vyse:arc-rose", "vyse:razorvine", "vyse:shear",
    "chamber:trademark", "sage:barrier-orb",
    "deadlock:sonic-sensor", "deadlock:gravnet", "deadlock:barrier-mesh",
}

# Astra places stars as projectiles, so its cast count is not comparable with other
# placeable utility (PRD 4.2). Kept in its own class.
ASTRA = {"astra:stars", "astra:gravity-well", "astra:nebula"}

# Methods version is written into every public file and the brief header.
METHOD_VERSION = "coldread-method-0.2.0"
DATA_SCHEMA_VERSION = "coldread-data-0.1.0"

"""Constants."""

DOMAIN = "alertes_cameras"
PANEL_PATH = "alertes-cameras"
SIGNAL_UPDATE = f"{DOMAIN}_update"
ACTION_PAUSE = "ALERTES_CAMERAS_PAUSE_1H"
# Followed by the id of the alert, so that an old notification does nothing.
ACTION_STOP = "ALERTES_CAMERAS_STOP_"
ACTION_FALSE = "ALERTES_CAMERAS_FALSE_"

# Levels, from the weakest to the strongest.
LEVELS = ["off", "silent", "normal", "critical"]

# Used instead of the alarm modes when no alarm is chosen.
ALWAYS = "always"
DISARMED = "disarmed"
# Alarm modes and the feature bit that tells whether the panel has them.
ARMED_MODES = {
    "armed_home": 1,
    "armed_away": 2,
    "armed_night": 4,
    "armed_vacation": 32,
    "armed_custom_bypass": 16,
}
MODES = [DISARMED, *ARMED_MODES]

# Reolink binary sensors that are not detections.
IGNORED_KINDS = {"sleep", "io_input"}

MESSAGES = {
    "motion": "Mouvement détecté",
    "person": "Personne détectée",
    "face": "Visage détecté",
    "vehicle": "Véhicule détecté",
    "non-motor_vehicle": "Vélo détecté",
    "pet": "Animal détecté",
    "animal": "Animal détecté",
    "package": "Colis détecté",
    "visitor": "On sonne à la porte",
    "cry": "Pleurs de bébé",
    "tamper": "Caméra manipulée",
}

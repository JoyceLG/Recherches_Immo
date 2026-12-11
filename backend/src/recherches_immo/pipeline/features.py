"""Caractéristiques d'un bien détectées dans le texte des annonces (titre, description).

Les textes des alertes e-mail sont courts : une caractéristique non mentionnée est « inconnue »,
pas « absente ». Seules les mentions explicites (« sans garage ») valent absence.
"""

import re
import unicodedata
from typing import Any

# Clé → expressions (texte sans accents, en minuscules).
FEATURE_PATTERNS: dict[str, tuple[str, ...]] = {
    "garage": (r"\bgarages?\b", r"\bbox\b", r"\bcarport\b"),
    "piscine": (r"\bpiscine\b",),
    "plain_pied": (r"\bplain[ -]?pied\b", r"\bde plain[ -]pied\b"),
    "sous_sol": (r"\bsous[ -]sol\b",),
    "assainissement_collectif": (
        r"\btout a l.?egout\b",
        r"\bassainissement collectif\b",
        r"\braccorde(?:e)? au reseau\b",
    ),
    "jardin": (r"\bjardin\b", r"\bjardinet\b", r"\bterrain arbore\b"),
}

HEATING_PATTERNS: dict[str, tuple[str, ...]] = {
    "gaz": (r"\bchauffage (?:au )?gaz\b", r"\bchaudiere (?:a )?gaz\b", r"\bgaz de ville\b"),
    "electrique": (r"\bchauffage electrique\b", r"\bradiateurs? electriques?\b"),
    "pompe_a_chaleur": (r"\bpompe a chaleur\b", r"\bpac\b", r"\baerothermie\b"),
    "fioul": (r"\bfioul\b", r"\bfuel\b"),
    "bois": (r"\bpoele (?:a )?(?:bois|granules?|pellets?)\b", r"\bchauffage (?:au )?bois\b"),
}

_BUILDABLE = (r"\bconstructible\b", r"\ba batir\b", r"\bterrain a construire\b")
_NOT_BUILDABLE = (r"\bnon constructible\b", r"\binconstructible\b", r"\bterrain de loisirs?\b")
_SERVICED = (r"\bviabilise\b", r"\bviabilisee\b", r"\bviabilisation comprise\b")
_NOT_SERVICED = (r"\bnon viabilise", r"\ba viabiliser\b", r"\bviabilisation a prevoir\b")
_WORKS = (
    r"\btravaux a prevoir\b",
    r"\ba renover\b",
    r"\ba rafraichir\b",
    r"\brenovation a prevoir\b",
    r"\bgros travaux\b",
    r"\ba restaurer\b",
)
_YEAR_RE = re.compile(
    r"\b(?:construite?|construction|batie?|edifiee?|datant)\s+(?:en|de)?\s*((?:1[6-9]|20)\d\d)\b"
)


def fold(text: str | None) -> str:
    """Minuscules, sans accents, espaces simples : la forme sur laquelle portent les motifs."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = text.replace("’", "'")
    return re.sub(r"\s+", " ", text)


def _any(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def detect(text: str | None) -> dict[str, Any]:
    """Caractéristiques explicites du texte. Clés absentes = information inconnue.

    - features : {"garage": True, "piscine": False, …} (False seulement si « sans … ») ;
    - heating : liste des modes de chauffage cités ;
    - buildable, serviced, works : booléens ; year_built : année de construction.
    """
    t = fold(text)
    out: dict[str, Any] = {}
    features: dict[str, bool] = {}
    for key, patterns in FEATURE_PATTERNS.items():
        if any(re.search(r"\bsans " + p.removeprefix(r"\b"), t) for p in patterns):
            features[key] = False
        elif _any(patterns, t):
            features[key] = True
    if features:
        out["features"] = features
    heating = [key for key, patterns in HEATING_PATTERNS.items() if _any(patterns, t)]
    if heating:
        out["heating"] = heating
    if _any(_NOT_BUILDABLE, t):
        out["buildable"] = False
    elif _any(_BUILDABLE, t):
        out["buildable"] = True
    if _any(_NOT_SERVICED, t):
        out["serviced"] = False
    elif _any(_SERVICED, t):
        out["serviced"] = True
    if _any(_WORKS, t):
        out["works"] = True
    if m := _YEAR_RE.search(t):
        out["year_built"] = int(m.group(1))
    return out


def merge(*detected: dict[str, Any]) -> dict[str, Any]:
    """Fusionne les détections de plusieurs annonces d'un même bien (une mention suffit)."""
    out: dict[str, Any] = {}
    for d in detected:
        for key, value in d.get("features", {}).items():
            out.setdefault("features", {})
            # Une mention positive l'emporte sur « sans … » d'une autre annonce.
            out["features"][key] = out["features"].get(key, False) or value
        for mode in d.get("heating", []):
            out.setdefault("heating", [])
            if mode not in out["heating"]:
                out["heating"].append(mode)
        for key in ("buildable", "serviced", "works", "year_built"):
            if key in d and key not in out:
                out[key] = d[key]
    return out

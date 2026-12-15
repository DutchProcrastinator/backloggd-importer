"""Which platform to use when a game is on several: the user's own ranking, best first.

Rules chosen by the user: PC beats every console; a home console beats every handheld; a newer
generation beats an older one; within a generation the user's pick comes first, then the brand
order Sony > Nintendo > Sega > Microsoft. Platforms not listed rank last.
"""

from __future__ import annotations

from collections.abc import Iterable

# IGDB platform names, best first. Each row is one tier; the order inside a row is the tie-break.
RANKING: tuple[tuple[str, ...], ...] = (
    # PC (Windows first, then the rest of the PC family)
    ("PC (Microsoft Windows)", "Linux", "Mac", "DOS"),
    ("Amiga", "Atari ST/STE", "Commodore C64/128/MAX"),
    # Home consoles, newest generation first
    ("PlayStation 5", "Nintendo Switch 2", "Xbox Series X|S"),
    ("PlayStation 4", "Nintendo Switch", "Wii U", "Xbox One"),
    ("PlayStation 3", "Wii", "Xbox 360"),
    ("PlayStation 2", "Nintendo GameCube", "Dreamcast", "Xbox"),
    ("PlayStation", "Nintendo 64", "Sega Saturn"),
    (
        "Super Nintendo Entertainment System",
        "Sega Mega Drive/Genesis",
        "Neo Geo AES",
        "Neo Geo MVS",
        "TurboGrafx-16/PC Engine",
    ),
    ("Nintendo Entertainment System", "Sega Master System/Mark III", "Atari 7800"),
    # Handhelds, newest first
    ("PlayStation Vita",),
    ("New Nintendo 3DS", "Nintendo 3DS"),
    ("PlayStation Portable", "Nintendo DSi", "Nintendo DS"),
    ("Game Boy Advance",),
    ("Game Boy Color", "Game Boy", "Sega Game Gear", "Atari Lynx"),
)

# Position 0 is the best platform.
_ORDER = {
    name.lower(): rank for rank, name in enumerate(n for tier in RANKING for n in tier)
}


def rank(platform: str) -> int:
    """How good a platform is (lower is better); an unknown platform ranks after every known one."""
    return _ORDER.get(platform.strip().lower(), len(_ORDER))


def best_platform(platforms: Iterable[str]) -> str | None:
    """The best of the platforms (the first one on a tie), or None if there are none."""
    return min(platforms, key=rank, default=None)

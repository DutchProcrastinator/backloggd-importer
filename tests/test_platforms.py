from backend.platforms import best_platform, rank


def test_pc_beats_every_console() -> None:
    assert (
        best_platform(["PlayStation 5", "PC (Microsoft Windows)"])
        == "PC (Microsoft Windows)"
    )


def test_windows_beats_other_pcs() -> None:
    assert (
        best_platform(["Mac", "DOS", "Linux", "PC (Microsoft Windows)"])
        == "PC (Microsoft Windows)"
    )
    assert best_platform(["DOS", "Mac"]) == "Mac"


def test_newer_generation_wins_even_over_a_picked_older_console() -> None:
    assert best_platform(["PlayStation 3", "Xbox One"]) == "Xbox One"
    assert best_platform(["PlayStation 2", "PlayStation 4"]) == "PlayStation 4"


def test_same_generation_follows_the_users_brand_order() -> None:
    assert best_platform(["Xbox 360", "Wii", "PlayStation 3"]) == "PlayStation 3"
    assert best_platform(["Dreamcast", "Xbox"]) == "Dreamcast"
    assert best_platform(
        ["Sega Mega Drive/Genesis", "Super Nintendo Entertainment System"]
    ) == ("Super Nintendo Entertainment System")


def test_home_console_beats_handheld() -> None:
    assert best_platform(["PlayStation Vita", "Nintendo Entertainment System"]) == (
        "Nintendo Entertainment System"
    )


def test_handhelds_rank_newest_first() -> None:
    assert (
        best_platform(["Game Boy Advance", "Nintendo DS", "PlayStation Vita"])
        == "PlayStation Vita"
    )
    assert best_platform(["Game Boy", "Game Boy Advance"]) == "Game Boy Advance"


def test_unknown_platforms_rank_last_and_empty_gives_none() -> None:
    assert best_platform(["Android", "Game Boy"]) == "Game Boy"
    assert rank("Android") > rank("Game Boy")
    assert best_platform([]) is None
    assert best_platform(["Android"]) == "Android"

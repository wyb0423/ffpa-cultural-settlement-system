"""Independent Core 1.2 fixtures. Tuple positions are saved snapshot IDs, starting at 1."""

# The second field is the stage threshold in base crew-months. Never renumber a tier.
TIERS = {
    "hazmat": (
        ("nuclear_ruins", 546),
        ("nuclear_meltdown", 552),
        ("nuclear_fallout", 366),
        ("petrochem_toxic_severe", 456),
        ("petrochem_toxic", 318),
        ("war_ruins", 480),
        ("war_scarred", 318),
        ("minefield_uxo", 342),
    ),
    "hydro": (
        ("hydro_collapse", 414),
        ("irrigation_decay", 276),
        ("farmland_degradation", 186),
        ("saline_desert", 552),
    ),
}

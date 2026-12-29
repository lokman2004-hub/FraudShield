from datetime import UTC, datetime

MODELS = {
    "AE": "Autoencodeur",
    "LSTM": "LSTM",
    "Duo": "Les deux modèles",
    None: "Aucune",
}
CATEGORIES = {
    "entertainment": "Divertissement",
    "food_dining": "Restauration",
    "gas_transport": "Carburant et transport",
    "grocery_net": "Courses en ligne",
    "grocery_pos": "Courses en magasin",
    "health_fitness": "Santé et sport",
    "home": "Maison",
    "kids_pets": "Enfants et animaux",
    "misc_net": "Divers en ligne",
    "misc_pos": "Divers en magasin",
    "personal_care": "Soins personnels",
    "shopping_net": "Shopping en ligne",
    "shopping_pos": "Shopping en magasin",
    "travel": "Voyage",
}


def number(value, decimals=0):
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def score(value):
    return f"{value:.6g}".replace(".", ",")


def date_time(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo:
        return dt.astimezone(UTC).strftime("%d/%m/%Y · %H:%M UTC")
    return dt.strftime("%d/%m/%Y · %H:%M:%S")


def feature(name):
    if name.startswith("cat_"):
        return CATEGORIES.get(name[4:], name)
    return {"heure": "Heure", "montant_standardise": "Montant standardisé"}.get(
        name, name
    )


def positive_id(raw):
    if (
        not raw
        or not str(raw).isascii()
        or not str(raw).isdigit()
        or len(str(raw)) > 19
    ):
        return None
    return int(raw) if 0 < int(raw) < 2**63 else None

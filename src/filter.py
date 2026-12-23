'''
Ce programme a pour but de detecter si un élément du catalogue csv est étrusque ou non.
Pour ca il y a plusieurs raisons qu'un élement soit détécté comme étrusque :
1) Il contient un des termes de la liste TERMES_ETRUSQUES
2) Sa description contient un des termes de la liste TERMES_ETRUSQUES
3) Sa catégorie ou sous-catégorie contient un des termes de la liste TERMES_ETRUSQUES
4) C'est un élément "autre" "bis" et l'élément précédent est étrusque


Dès qu'un élément est détécté comme étrusque, il est marqué comme tel dans le CSV de sortie avec une colonne supplémentaire "étrusque" qui vaut True ou False.
'''

import csv
import os
import re


TERMES_ETRUSQUES = [
    "Etrurie", "Etruria", "étrusque", "étrusques", "Chiusi", "chiusien", "Clusium",
    "Volterra", "Vulci", "Cerveteri", "Caere", "Agylla", "Orvieto", "Tarquinia", "Tarquinii", "Tarquinie", "Tarquinies",
    "terre noire", "bucchero", "nero", "pulviscolo", "Sovana", "Falerie", "Faleries", "Falerii", "Charun", "Arezzo",
    "Aritim", "Arretium", "Cortona", "Cortone", "Pérouse", "Perugia", "Perusia", "Populonia", "Fufluns",
    "Vetulonia", "Volaterrae", "Véies", "Veii", "veie", "Veio", "Volsinii", "Bolsena", "Pyrgi", "Graviscae", "Alalia",
    "d’Albegna", "Capena", "Figulinae", "Fullonica", "Civita castellana", "Falerii", "Nepi", "Norcia", "Nursia",
    "Blera", "Rusellae", "Roselle", "Grosseto", "Satria", "Surrina", "Viterbo","Viterbe", "Sutri", "Terni", "Talamone",
    "Tuscana", "Tuscania", "otricoli", "Saturnia", "Bisenzio", "Fiesole", "impasto", "Volturnae", "Corneto",
    "Etruskische", "nenfro", "Bomarzo", "Tyrrhénien", "Tyrrhénienne", "étrusco-", "étrusco-grec", "Civita"
    " castellana",]


TERMES_BIS = ["bis", "autre", "autres"]


def _contient_terme(text, termes=TERMES_ETRUSQUES):
    """Recherche un terme en ignorant la casse Unicode."""
    texte = str(text or "").casefold()
    return any(terme.casefold() in texte for terme in termes)


def _methode_1_element(entry):
    """Méthode 1 : l'élément complet contient un terme étrusque."""
    element = " ".join(
        str(entry.get(colonne, "") or "")
        for colonne in ("numero", "section", "sous_section", "description")
    )
    return _contient_terme(element)


def _methode_2_description(entry):
    """Méthode 2 : la description contient un terme étrusque."""
    return _contient_terme(entry.get("description", ""))


def _methode_3_categories(entry):
    """Méthode 3 : la section ou la sous-section contient un terme étrusque."""
    categories = " ".join(
        str(entry.get(colonne, "") or "")
        for colonne in ("section", "sous_section")
    )
    return _contient_terme(categories)


def _methode_4_bis(entry, previous_etrusque):
    """Méthode 4 : un élément « bis », « autre » ou « autres » suit
    un élément étrusque.
    """
    element = " ".join(
        str(entry.get(colonne, "") or "")
        for colonne in ("numero", "description")
    )
    marqueurs = "|".join(re.escape(terme) for terme in TERMES_BIS)
    marqueur = re.search(
        rf"(?<!\w)(?:{marqueurs})(?!\w)",
        element,
        flags=re.IGNORECASE,
    )
    return previous_etrusque and marqueur is not None


def est_etrusque(entry, previous_etrusque=False):
    """Applique les méthodes 1, 2, 3 et 4 de détection."""
    return (
        _methode_1_element(entry)
        or _methode_2_description(entry)
        or _methode_3_categories(entry)
        or _methode_4_bis(entry, previous_etrusque)
    )


def filter_entries(entries):
    """Ajoute le résultat de détection à une liste d'entrées en mémoire."""
    required = {"numero", "section", "sous_section", "description"}
    filtered = []
    previous_etrusque = False

    for entry in entries:
        missing = required.difference(entry)
        if missing:
            raise ValueError(
                f"Colonnes manquantes: {', '.join(sorted(missing))}"
            )

        filtered_entry = dict(entry)
        filtered_entry["étrusque"] = est_etrusque(
            filtered_entry,
            previous_etrusque,
        )
        filtered.append(filtered_entry)
        previous_etrusque = filtered_entry["étrusque"]

    return filtered


def write_filtered_csv(entries, output_csv):
    """Écrit les entrées filtrées dans un CSV."""
    output_dir = os.path.dirname(output_csv)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    fieldnames = [
        "numero", "section", "sous_section", "description", "étrusque"
    ]
    with open(output_csv, "w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(
            destination,
            fieldnames=fieldnames,
            delimiter=";",
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(entries)


def filter_csv(input_csv, output_csv):
    """Filtre un CSV structuré et ajoute la colonne booléenne « étrusque »."""
    with open(input_csv, "r", newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source, delimiter=";")
        required = {"numero", "section", "sous_section", "description"}
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"Colonnes manquantes dans {input_csv}: {', '.join(sorted(missing))}"
            )

        entries = filter_entries(reader)

    write_filtered_csv(entries, output_csv)
    return entries



"""Version du protocole du pont.

Un client la déclare (`hello {protocol}` sur le socket, `?protocol=` sur `/api/ws`), le pont aussi.
Les noms et valeurs d'avant la 1.0.0 ont été retirés en 3.0.0 : un pont ou une appli plus ancienne
doit être mise à jour.
"""

PROTOCOL = 1


def client_protocol(value):
    """Version déclarée par un client (0 : aucune)."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0

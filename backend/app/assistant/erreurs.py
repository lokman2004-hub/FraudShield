"""Erreurs publiques de l'assistant. Leurs messages ne contiennent aucune donnée."""


class ErreurAssistant(Exception):
    """Message français affichable tel quel à l'analyste."""


class ServiceIndisponible(ErreurAssistant):
    """Ollama ou Qdrant ne répond pas, ou un modèle n'est pas installé."""


class IndexIncompatible(ErreurAssistant):
    """La collection n'a pas été produite avec la configuration actuelle."""


class DocumentInvalide(ErreurAssistant):
    """PDF illisible, chiffré ou vide."""


class ErreurOutil(ErreurAssistant):
    """Échec prévu d'un outil : session, introuvable, parametres ou indisponible."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)

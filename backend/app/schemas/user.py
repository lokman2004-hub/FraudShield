from pydantic import BaseModel


class Utilisateur(BaseModel):
    id: int
    email: str

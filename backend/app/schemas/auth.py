from datetime import datetime

from pydantic import BaseModel, Field, SecretStr

from .user import Utilisateur


class Identifiants(BaseModel):
    email: str = Field(
        min_length=3, max_length=254, pattern=r"^[^\s@\x00]+@[^\s@\x00]+$"
    )
    password: SecretStr = Field(min_length=1, max_length=1024)


class SessionActive(Utilisateur):
    expiration: datetime

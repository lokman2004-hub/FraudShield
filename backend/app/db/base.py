from typing import ClassVar

from sqlalchemy import Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Les migrations historiques utilisent TEXT pour toutes les chaînes."""

    type_annotation_map: ClassVar = {str: Text}

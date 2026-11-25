"""Category model."""

from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base


class Category(Base):
    """A habit category. Users may add custom categories."""

    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String(60), nullable=False, unique=True, index=True)

    habits = relationship("Habit", back_populates="category")

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name}

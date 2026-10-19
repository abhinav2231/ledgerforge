from sqlalchemy import Column, String, Text
from app.database import Base

class Department(Base):
    __tablename__ = "departments"

    department_id = Column(String(50), primary_key=True, index=True)
    department_name = Column(String(100), nullable=False)
    cost_center = Column(String(50), nullable=True)
    description = Column(Text, nullable=True)

from pydantic import BaseModel
from typing import Optional

class DepartmentBase(BaseModel):
    department_id: str
    department_name: str
    cost_center: Optional[str] = None
    description: Optional[str] = None

class DepartmentResponse(DepartmentBase):
    class Config:
        from_attributes = True

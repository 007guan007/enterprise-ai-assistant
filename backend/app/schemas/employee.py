
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


# 新增员工时，前端需要提交的数据
class EmployeeCreate(BaseModel):
    employee_no: Annotated[
        str, Field(min_length=1, max_length=50, description="员工编号")
    ]

    name: Annotated[
        str, Field(min_length=1, max_length=50, description="员工姓名")
    ]

    department_id: int

    position: str | None = None


# 返回员工信息时的数据结构
class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_no: str
    name: str
    department_id: int
    position: str | None = None

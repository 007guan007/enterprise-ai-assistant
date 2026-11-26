from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class LeaveApplicationCreate(BaseModel):
    """员工提交请假申请时传的数据。天数由后端按日期算，不接受前端传。"""

    leave_type: Annotated[
        str, Field(min_length=1, max_length=30, description="请假类型，如 annual/sick")
    ]

    start_date: Annotated[date, Field(description="开始日期")]

    end_date: Annotated[date, Field(description="结束日期")]

    reason: Annotated[
        str | None, Field(max_length=500, description="请假事由")
    ] = None


class LeaveApprovalRequest(BaseModel):
    """审批请假时传的数据。"""

    result: Annotated[
        str,
        Field(pattern="^(approved|rejected)$", description="审批结果"),
    ]

    comment: Annotated[
        str | None, Field(max_length=500, description="审批意见")
    ] = None


class LeaveApplicationResponse(BaseModel):
    """请假申请的对外返回结构。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    leave_type: str
    start_date: date
    end_date: date
    days: Decimal
    reason: str | None = None
    status: str
    created_at: datetime

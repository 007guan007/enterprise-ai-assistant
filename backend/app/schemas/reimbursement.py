from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class ReimbursementApplicationCreate(BaseModel):
    """员工提交报销申请时传的数据。"""

    reimbursement_type: Annotated[
        str, Field(min_length=1, max_length=50, description="报销类型，如 travel/office/meal")
    ]

    amount: Annotated[Decimal, Field(gt=0, description="报销金额，必须大于 0")]

    description: Annotated[
        str | None, Field(max_length=1000, description="报销说明")
    ] = None


class ReimbursementApprovalRequest(BaseModel):
    """审批报销时传的数据。"""

    result: Annotated[
        str,
        Field(pattern="^(approved|rejected)$", description="审批结果"),
    ]

    comment: Annotated[
        str | None, Field(max_length=500, description="审批意见")
    ] = None


class ReimbursementApplicationResponse(BaseModel):
    """报销申请的对外返回结构。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    reimbursement_type: str
    amount: Decimal
    description: str | None = None
    status: str
    created_at: datetime

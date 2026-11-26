from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class LeaveBalanceResponse(BaseModel):
    """年假余额的对外返回结构。"""

    # 允许直接从 ORM 对象读取字段（LeaveBalance 模型实例）
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    year: int
    total_days: Decimal      # 全年年假额度（天）
    used_days: Decimal       # 已使用（天）
    remaining_days: Decimal  # 剩余可用（天）

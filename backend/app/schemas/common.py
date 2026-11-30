"""schemas 公共类型。"""
from typing import Annotated

from pydantic import Field

MoneyCents = Annotated[int, Field(ge=0, description="金额，单位分")]
Quantity = Annotated[int, Field(ge=1, le=99)]

from typing import Annotated

from fastapi import Body, Depends
from pydantic import BaseModel


class DepthParams(BaseModel):
    depth: int= Body(1)

DepthDep = Annotated[DepthParams, Depends()]

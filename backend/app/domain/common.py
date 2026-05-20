from pydantic import BaseModel, ConfigDict


class PlaceholderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: str
    status: str

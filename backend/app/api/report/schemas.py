from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

type Source = Literal["crm", "erp"]


class CrmLead(BaseModel):
    name: str
    phone: str | None
    email: str | None
    amount: int
    updated_at: AwareDatetime
    status: str


class ErpContacts(BaseModel):
    phones: list[str | None]
    emails: list[str | None]


class ErpClient(BaseModel):
    full_name: str
    contacts: ErpContacts
    balance: int
    changed: AwareDatetime


class SourcePage[Item: BaseModel](BaseModel):
    page: int = Field(ge=1)
    total_pages: int = Field(ge=0, le=1000)
    items: list[Item]


class Client(BaseModel):
    name: str
    phones: list[str]
    emails: list[str]
    amount: int
    sources: list[Source]


class Stats(BaseModel):
    crm_fetched: int
    erp_fetched: int
    records_dropped: int
    duplicates_merged: int
    unique_clients: int


class Report(BaseModel):
    clients: list[Client]
    stats: Stats

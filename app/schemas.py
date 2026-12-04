from pydantic import BaseModel, Field
from datetime import datetime


class Contractor(BaseModel):
    inn: str
    name: str

class Warehouse(BaseModel):
    id: int
    name: str
    address: str = ""

class WarehouseItem(BaseModel):
    warehouse_id: int
    quantity: float

class ArrivalItem(BaseModel):
    date: datetime.date | None = None
    warehouse_id: int | None = None
    quantity: float | None = None

class Item(BaseModel):
    article: str
    name: str
    unit: str
    unit_okey: str
    prices: dict
    store: list[WarehouseItem]
    arrival: list[ArrivalItem] | None = Field(default_factory=list)

class StockFile(BaseModel):
    last_modified: datetime
    contractor: Contractor
    warehouses: list[Warehouse]
    items: list[Item]

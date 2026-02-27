from typing import List, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


class SpeciesRisk(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    Alder: str = ""
    Birch: str = ""
    Cypress: str = ""
    Elm: str = ""
    Hazel: str = ""
    Oak: str = ""
    Pine: str = ""
    Plane: str = ""
    Poplar_Cottonwood: str = Field(default="", alias="Poplar / Cottonwood")
    Grass_Poaceae: str = Field(default="", alias="Grass / Poaceae")
    Chenopod: str = ""
    Mugwort: str = ""
    Nettle: str = ""
    Ragweed: str = ""


class PollenData(BaseModel):
    model_config = ConfigDict(extra="allow")

    timezone: str
    Count: Dict[str, int]
    Risk: Dict[str, str]
    Species: Optional[SpeciesRisk] = Field(default=None, alias="Species")
    updatedAt: str


class AmbeePollenResponse(BaseModel):
    message: str
    lat: float
    lng: float
    data: List[PollenData]


# Location (Geo)
class AddressData(BaseModel):
    label: str
    countryCode: str = ""
    countryName: str = ""
    stateCode: str = ""
    state: str = ""
    city: str = ""
    postalCode: str = ""


class GeoLocationData(BaseModel):
    lat: float
    lng: float
    address: AddressData


class AmbeeAddressResponse(BaseModel):
    message: str
    data: List[GeoLocationData]

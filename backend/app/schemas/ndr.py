from pydantic import (
    BaseModel,
    ConfigDict,
    AwareDatetime,
    SecretStr,
    Field
)


class TmsSchema(BaseModel):

    model_config = ConfigDict(
        extra="ignore",
        hide_input_in_errors=True
    )


class CustomerData(TmsSchema):

    phone: SecretStr
    preferred_language: str | None = None


class AddressData(TmsSchema):

    line1: str
    city: str
    pincode: str
    landmark: str | None = None


class ItemData(TmsSchema):

    sku: str
    name: str
    qty: int = Field(gt=0)


class NdrRecord(TmsSchema):

    ndr_id: str
    awb: str
    brand: str

    reason_code: str
    courier_remark: str

    attempt_no: int = Field(gt=0)
    attempted_at: AwareDatetime

    payment_mode: str
    cod_amount: int = Field(ge=0)

    customer: CustomerData
    address: AddressData
    items: list[ItemData]
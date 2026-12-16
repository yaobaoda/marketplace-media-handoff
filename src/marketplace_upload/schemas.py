from pydantic import BaseModel, Field


class SellerAssetRequest(BaseModel):
    order_id: str = Field(min_length=1)
    seller_id: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    content_type: str = Field(min_length=1)
    size_bytes: int = Field(gt=0)


class BuyerUpdateRequest(BaseModel):
    revision: int = Field(ge=1)
    note: str = Field(min_length=1, max_length=500)


class CompletePart(BaseModel):
    part_number: int = Field(ge=1)
    etag: str = Field(min_length=1)


class CompleteUploadRequest(BaseModel):
    parts: list[CompletePart] = Field(min_length=1)


class UploadTicket(BaseModel):
    order_id: str
    upload_id: str
    part_size_min: int
    part_count_max: int


class PartUploadTarget(BaseModel):
    part_number: int
    url: str
    method: str = "PUT"

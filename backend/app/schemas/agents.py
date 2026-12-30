from pydantic import BaseModel, Field


class ExtractedRequirement(BaseModel):
    category: str
    item: str
    quantity: int | None = Field(default=None, ge=1)
    grade_levels: list[int] = Field(default_factory=list)
    additional_information_required: list[str] = Field(default_factory=list)


class NeedExtractionRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=3000)
    language: str = Field(default="auto", pattern="^(auto|en|hi|hinglish)$")


class NeedExtractionResponse(BaseModel):
    school_type: str | None = None
    state: str | None = None
    requirements: list[ExtractedRequirement]
    requires_human_confirmation: bool = True
    provider: str


class ExtractedDonationItem(BaseModel):
    category: str
    item: str
    quantity: int | None = Field(default=None, ge=1)
    condition: str | None = None
    missing_details: list[str] = Field(default_factory=list)


class DonationExtractionRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=3000)
    language: str = Field(default="auto", pattern="^(auto|en|hi|hinglish)$")


class DonationExtractionResponse(BaseModel):
    items: list[ExtractedDonationItem]
    geographic_preference: str | None = None
    girls_education_focus: bool = False
    requires_human_confirmation: bool = True
    provider: str


class ConciergeRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    role_hint: str = Field(default="guest", pattern="^(guest|school|donor|volunteer|administrator)$")
    language: str = Field(default="auto", pattern="^(auto|en|hi|hinglish)$")


class ConciergeResponse(BaseModel):
    intent: str
    reply: str
    suggested_actions: list[str] = Field(default_factory=list)
    requires_human_confirmation: bool = True
    provider: str

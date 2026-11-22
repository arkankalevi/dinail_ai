"""Skema respons /validate-photo (kontrak API v1.0)."""
from typing import List, Optional
from pydantic import BaseModel, Field

API_VERSION = "1.0"


class RejectionReason(BaseModel):
    code: str = Field(..., description="BLURRY | TILTED | NO_REFERENCE | NAIL_CUT_OFF | NOT_A_HAND",
                      examples=["BLURRY"])
    message: str = Field(..., examples=["Foto buram."])


class BlurCheck(BaseModel):
    passed: bool
    score: float = Field(..., description="Skor ketajaman (makin besar makin tajam)")


class TiltCheck(BaseModel):
    passed: bool
    angle_deg: float = Field(..., description="Penyimpangan dari sumbu horizontal/vertikal, derajat")


class SimpleCheck(BaseModel):
    passed: bool


class Checks(BaseModel):
    blur: BlurCheck
    tilt: TiltCheck
    hand_detected: SimpleCheck
    nail_complete: SimpleCheck
    reference_coin_present: SimpleCheck


class Measurement(BaseModel):
    """Slot hasil ukur. Diisi modul ukur; sementara selalu null."""
    nail_width_mm: Optional[float] = None
    suggested_size: Optional[str] = None
    needs_admin_check: bool = True


class ValidatePhotoResponse(BaseModel):
    api_version: str = API_VERSION
    status: str = Field("ok", description="Selalu 'ok' pada respons 200")
    is_eligible: bool
    rejection_reasons: List[RejectionReason]
    suggestions: List[str]
    checks: Checks
    measurement: Measurement
    processing_time_ms: int


class ErrorResponse(BaseModel):
    api_version: str = API_VERSION
    status: str = "error"
    code: str = Field(..., description="INVALID_FILE | FILE_TOO_LARGE | UNSUPPORTED_TYPE | UNAUTHORIZED | INTERNAL_ERROR")
    message: str

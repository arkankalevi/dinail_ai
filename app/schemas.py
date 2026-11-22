"""Skema respons /validate-photo (kontrak API v1.0)."""
from typing import List, Optional
from pydantic import BaseModel, Field

API_VERSION = "1.1"


class RejectionReason(BaseModel):
    code: str = Field(..., description="BLURRY | TILTED | NO_REFERENCE | NOT_A_HAND | NAIL_CUT_OFF | NAILS_UNVERIFIED",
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


class NailCheck(BaseModel):
    passed: bool = Field(..., description="true hanya bila jari dan kuku TERVERIFIKASI utuh di dalam foto")
    verified: bool = Field(..., description="false bila verifikasi tidak bisa dilakukan (landmark tangan tidak ditemukan)")


class Checks(BaseModel):
    blur: BlurCheck
    tilt: TiltCheck
    hand_detected: SimpleCheck
    nail_complete: NailCheck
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
    review_required: bool = Field(False, description="true bila tangan terlihat tetapi jari/kuku belum bisa dipastikan utuh; "
                                  "teruskan ke cek manual admin, jangan langsung menolak customer")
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

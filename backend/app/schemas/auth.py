from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one number")
        return v


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class ResendOTPRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = True


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    phone_number: Optional[str] = None
    avatar_url: Optional[str] = None
    occupation: Optional[str] = None
    currency: str = "INR"
    locale: str = "en-IN"
    current_balance: Decimal = Decimal("0.00")
    monthly_income: Decimal = Decimal("0.00")
    income_source: Optional[str] = None
    income_frequency: str = "monthly"
    expected_income_day: Optional[int] = 1
    monthly_savings_target: Decimal = Decimal("0.00")
    emergency_fund_target: Decimal = Decimal("0.00")
    commitments_json: Optional[Dict[str, float]] = None


class UserPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    theme: str = "system"
    budget_alerts: bool = True
    subscription_reminders: bool = True
    low_balance_alerts: bool = True
    low_balance_threshold: Decimal = Decimal("2000.00")
    ai_insights_enabled: bool = True
    email_notifications: bool = False
    essential_categories: Optional[List[str]] = None
    health_score_weights: Optional[Dict[str, int]] = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    is_email_verified: bool
    onboarding_completed: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime
    profile: Optional[UserProfileOut] = None
    preferences: Optional[UserPreferenceOut] = None


class AuthTokensResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class OnboardingRequest(BaseModel):
    current_balance: Decimal = Field(default=Decimal("0.00"), ge=0)
    monthly_income: Decimal = Field(default=Decimal("0.00"), ge=0)
    income_source: Optional[str] = Field(default=None, max_length=80)
    income_frequency: str = Field(default="monthly", pattern=r"^(weekly|biweekly|monthly|irregular)$")
    expected_income_day: Optional[int] = Field(default=1, ge=1, le=31)
    monthly_savings_target: Decimal = Field(default=Decimal("0.00"), ge=0)
    emergency_fund_target: Decimal = Field(default=Decimal("0.00"), ge=0)
    currency: str = Field(default="INR", max_length=8)
    occupation: Optional[str] = Field(default=None, max_length=100)
    commitments: Dict[str, Decimal] = Field(default_factory=dict)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone_number: Optional[str] = Field(default=None, max_length=24)
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    occupation: Optional[str] = Field(default=None, max_length=100)
    currency: Optional[str] = Field(default=None, max_length=8)
    current_balance: Optional[Decimal] = Field(default=None, ge=0)
    monthly_income: Optional[Decimal] = Field(default=None, ge=0)
    income_source: Optional[str] = Field(default=None, max_length=80)
    income_frequency: Optional[str] = None
    expected_income_day: Optional[int] = Field(default=None, ge=1, le=31)
    monthly_savings_target: Optional[Decimal] = Field(default=None, ge=0)
    emergency_fund_target: Optional[Decimal] = Field(default=None, ge=0)
    commitments_json: Optional[Dict[str, Decimal]] = None


class PreferencesUpdateRequest(BaseModel):
    theme: Optional[str] = Field(default=None, pattern=r"^(light|dark|system)$")
    budget_alerts: Optional[bool] = None
    subscription_reminders: Optional[bool] = None
    low_balance_alerts: Optional[bool] = None
    low_balance_threshold: Optional[Decimal] = Field(default=None, ge=0)
    ai_insights_enabled: Optional[bool] = None
    email_notifications: Optional[bool] = None
    essential_categories: Optional[List[str]] = None
    health_score_weights: Optional[Dict[str, int]] = None

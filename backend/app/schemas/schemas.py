from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, HttpUrl, EmailStr, validator


# Product Schemas
class ProductBase(BaseModel):
    url: str
    site: str
    title: Optional[str] = None
    category: Optional[str] = None


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    title: Optional[str] = None
    image_url: Optional[str] = None
    category: Optional[str] = None


class PricePoint(BaseModel):
    timestamp: datetime
    price: float
    is_available: bool
    discount_percent: Optional[float] = None
    
    class Config:
        from_attributes = True


class Product(ProductBase):
    id: int
    image_url: Optional[str]
    current_price: Optional[float] = None
    lowest_price: Optional[float] = None
    highest_price: Optional[float] = None
    average_price: Optional[float] = None
    last_checked: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True


class ProductWithHistory(Product):
    price_history: List[PricePoint] = []


# Tracked Product Schemas
class TrackedProductCreate(BaseModel):
    product_url: str
    target_price: Optional[float] = None
    notify_price_drop: bool = True
    notify_stock: bool = True
    notify_threshold: float = 5.0


class TrackedProductUpdate(BaseModel):
    target_price: Optional[float] = None
    notify_price_drop: Optional[bool] = None
    notify_stock: Optional[bool] = None
    notify_threshold: Optional[float] = None
    is_active: Optional[bool] = None


class TrackedProduct(BaseModel):
    id: int
    product: Product
    target_price: Optional[float]
    notify_price_drop: bool
    notify_stock: bool
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Alert Schemas
class AlertConfigCreate(BaseModel):
    email_enabled: bool = True
    telegram_enabled: bool = False
    telegram_chat_id: Optional[str] = None
    slack_enabled: bool = False
    slack_webhook_url: Optional[str] = None
    min_discount_percent: float = 10.0
    max_alerts_per_day: int = 50
    quiet_hours_start: Optional[int] = None
    quiet_hours_end: Optional[int] = None


class AlertConfig(AlertConfigCreate):
    id: int
    user_id: int
    
    class Config:
        from_attributes = True


class PriceAlertBase(BaseModel):
    alert_type: str
    old_price: Optional[float]
    new_price: float
    message: str


class PriceAlert(PriceAlertBase):
    id: int
    product_id: int
    sent_at: datetime
    is_read: bool
    channels: List[str]
    
    class Config:
        from_attributes = True


# User Schemas
class UserBase(BaseModel):
    email: EmailStr


class UserCreate(UserBase):
    password: str


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    password: Optional[str] = None


class User(UserBase):
    id: int
    is_active: bool
    is_premium: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: Optional[str] = None


# Statistics Schemas
class PriceStats(BaseModel):
    current: float
    lowest: float
    highest: float
    average: float
    change_24h: float
    change_7d: float
    change_30d: float


class ProductStats(BaseModel):
    total_products: int
    active_trackers: int
    alerts_sent_today: int
    average_discount: float
    best_deals: List[Product]


# Prediction Schemas
class PricePrediction(BaseModel):
    product_id: int
    current_price: float
    predictions: List[dict]  # [{date, price, confidence}, ...]
    trend: str  # rising, falling, stable
    recommendation: str


# Competitor Schemas
class CompetitorPriceCreate(BaseModel):
    product_id: int
    competitor_site: str
    competitor_url: str
    price: float
    is_available: bool = True


class CompetitorPrice(CompetitorPriceCreate):
    id: int
    timestamp: datetime
    
    class Config:
        from_attributes = True


class PriceComparison(BaseModel):
    product_id: int
    product_title: str
    prices: List[dict]  # [{site, price, url, timestamp}, ...]
    best_price: float
    best_site: str
    savings: float


# Response Schemas
class MessageResponse(BaseModel):
    message: str
    success: bool = True


class ErrorResponse(BaseModel):
    detail: str
    error_code: Optional[str] = None

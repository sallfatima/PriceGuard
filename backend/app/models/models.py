from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, JSON, Text, Index
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    is_premium = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relations
    tracked_products = relationship("TrackedProduct", back_populates="user")
    alert_configs = relationship("AlertConfig", back_populates="user")


class Product(Base):
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True, index=True)
    url = Column(Text, unique=True, nullable=False)
    site = Column(String, index=True)  # amazon, cdiscount, etc.
    title = Column(String)
    image_url = Column(Text)
    category = Column(String, index=True)
    asin = Column(String, index=True)  # Amazon ID
    sku = Column(String)  # SKU produit
    currency = Column(String, default="EUR")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    price_history = relationship("PriceHistory", back_populates="product")
    tracked_by = relationship("TrackedProduct", back_populates="product")
    
    __table_args__ = (
        Index('idx_product_site_category', 'site', 'category'),
    )


class PriceHistory(Base):
    """Table TimescaleDB pour l'historique des prix"""
    __tablename__ = "price_history"
    
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    price = Column(Float, nullable=False)
    original_price = Column(Float)  # Prix barré
    discount_percent = Column(Float)
    is_available = Column(Boolean, default=True)
    stock_status = Column(String)  # in_stock, low_stock, out_of_stock
    seller = Column(String)
    shipping_cost = Column(Float, default=0)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relations
    product = relationship("Product", back_populates="price_history")
    
    __table_args__ = (
        Index('idx_price_history_product_time', 'product_id', 'timestamp'),
    )


class TrackedProduct(Base):
    """Produits suivis par les utilisateurs"""
    __tablename__ = "tracked_products"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    target_price = Column(Float)  # Prix cible pour alerte
    notify_price_drop = Column(Boolean, default=True)
    notify_stock = Column(Boolean, default=True)
    notify_threshold = Column(Float, default=5.0)  # % de baisse pour notifier
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relations
    user = relationship("User", back_populates="tracked_products")
    product = relationship("Product", back_populates="tracked_by")
    
    __table_args__ = (
        Index('idx_tracked_user_product', 'user_id', 'product_id'),
    )


class PriceAlert(Base):
    """Historique des alertes envoyées"""
    __tablename__ = "price_alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    alert_type = Column(String)  # price_drop, stock_available, target_reached
    old_price = Column(Float)
    new_price = Column(Float)
    message = Column(Text)
    channels = Column(JSON)  # ["email", "telegram", "slack"]
    sent_at = Column(DateTime, default=datetime.utcnow)
    is_read = Column(Boolean, default=False)


class AlertConfig(Base):
    """Configuration des alertes par utilisateur"""
    __tablename__ = "alert_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    email_enabled = Column(Boolean, default=True)
    telegram_enabled = Column(Boolean, default=False)
    telegram_chat_id = Column(String)
    slack_enabled = Column(Boolean, default=False)
    slack_webhook_url = Column(Text)
    min_discount_percent = Column(Float, default=10.0)
    max_alerts_per_day = Column(Integer, default=50)
    quiet_hours_start = Column(Integer)  # 22 pour 22h
    quiet_hours_end = Column(Integer)  # 8 pour 8h
    
    # Relations
    user = relationship("User", back_populates="alert_configs")


class CompetitorPrice(Base):
    """Comparaison de prix entre différents sites"""
    __tablename__ = "competitor_prices"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    competitor_site = Column(String, nullable=False)
    competitor_url = Column(Text)
    price = Column(Float, nullable=False)
    is_available = Column(Boolean, default=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    
    __table_args__ = (
        Index('idx_competitor_product_time', 'product_id', 'timestamp'),
    )


class MLPrediction(Base):
    """Prédictions ML des tendances de prix"""
    __tablename__ = "ml_predictions"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    predicted_price = Column(Float, nullable=False)
    confidence_score = Column(Float)
    prediction_horizon = Column(Integer)  # jours dans le futur
    model_version = Column(String)
    features = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    prediction_date = Column(DateTime, nullable=False)
    
    __table_args__ = (
        Index('idx_prediction_product_date', 'product_id', 'prediction_date'),
    )


class ScrapingLog(Base):
    """Logs des opérations de scraping"""
    __tablename__ = "scraping_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"))
    site = Column(String, nullable=False)
    status = Column(String)  # success, failed, timeout
    error_message = Column(Text)
    response_time = Column(Float)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

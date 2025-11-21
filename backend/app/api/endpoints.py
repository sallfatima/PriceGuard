from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta

from app.core.database import get_db
from app.schemas import schemas
from app.models.models import (
    Product, PriceHistory, TrackedProduct, User, 
    PriceAlert, AlertConfig, CompetitorPrice
)
from app.services.ml_service import MLService
from app.scrapers.scrapers import ScraperFactory
from app.tasks.celery_tasks import scrape_product
import asyncio

router = APIRouter()


# ====================
# PRODUCTS ENDPOINTS
# ====================

@router.post("/products/track", response_model=schemas.TrackedProduct, status_code=status.HTTP_201_CREATED)
async def track_product(
    product_data: schemas.TrackedProductCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Ajoute un produit à suivre
    - Scrape immédiatement le produit
    - Configure les alertes
    """
    # Vérifie si le produit existe déjà
    existing_product = db.query(Product).filter(
        Product.url == product_data.product_url
    ).first()
    
    if existing_product:
        product = existing_product
    else:
        # Détermine le site
        site = ScraperFactory.get_site_name(product_data.product_url)
        
        # Crée le produit
        product = Product(
            url=product_data.product_url,
            site=site
        )
        db.add(product)
        db.commit()
        db.refresh(product)
        
        # Lance le scraping en background
        background_tasks.add_task(scrape_product.delay, product.id)
    
    # Vérifie si l'utilisateur suit déjà ce produit
    existing_tracker = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id,
        TrackedProduct.product_id == product.id
    ).first()
    
    if existing_tracker:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vous suivez déjà ce produit"
        )
    
    # Crée le tracker
    tracked_product = TrackedProduct(
        user_id=current_user.id,
        product_id=product.id,
        target_price=product_data.target_price,
        notify_price_drop=product_data.notify_price_drop,
        notify_stock=product_data.notify_stock,
        notify_threshold=product_data.notify_threshold
    )
    
    db.add(tracked_product)
    db.commit()
    db.refresh(tracked_product)
    
    return tracked_product


@router.get("/products", response_model=List[schemas.TrackedProduct])
def get_tracked_products(
    skip: int = 0,
    limit: int = 100,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Récupère tous les produits suivis par l'utilisateur"""
    query = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id
    )
    
    if is_active is not None:
        query = query.filter(TrackedProduct.is_active == is_active)
    
    tracked_products = query.offset(skip).limit(limit).all()
    return tracked_products


@router.get("/products/{product_id}", response_model=schemas.ProductWithHistory)
def get_product_details(
    product_id: int,
    days: int = 30,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Récupère les détails d'un produit avec son historique
    - Historique de prix sur N jours
    - Stats (min, max, moyenne)
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produit non trouvé")
    
    # Vérifie que l'utilisateur suit ce produit
    tracked = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id,
        TrackedProduct.product_id == product_id
    ).first()
    
    if not tracked:
        raise HTTPException(
            status_code=403,
            detail="Vous ne suivez pas ce produit"
        )
    
    # Récupère l'historique
    since = datetime.utcnow() - timedelta(days=days)
    price_history = db.query(PriceHistory).filter(
        PriceHistory.product_id == product_id,
        PriceHistory.timestamp >= since
    ).order_by(PriceHistory.timestamp.desc()).all()
    
    # Calcule les stats
    if price_history:
        prices = [p.price for p in price_history if p.price]
        product.current_price = price_history[0].price
        product.lowest_price = min(prices) if prices else None
        product.highest_price = max(prices) if prices else None
        product.average_price = sum(prices) / len(prices) if prices else None
        product.last_checked = price_history[0].timestamp
    
    product.price_history = price_history
    
    return product


@router.get("/products/{product_id}/history", response_model=List[schemas.PricePoint])
def get_price_history(
    product_id: int,
    days: int = 30,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Récupère uniquement l'historique de prix"""
    since = datetime.utcnow() - timedelta(days=days)
    
    price_history = db.query(PriceHistory).filter(
        PriceHistory.product_id == product_id,
        PriceHistory.timestamp >= since
    ).order_by(PriceHistory.timestamp.asc()).all()
    
    return price_history


@router.put("/products/{product_id}/track", response_model=schemas.TrackedProduct)
def update_tracked_product(
    product_id: int,
    update_data: schemas.TrackedProductUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Met à jour les paramètres de suivi d'un produit"""
    tracked = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id,
        TrackedProduct.product_id == product_id
    ).first()
    
    if not tracked:
        raise HTTPException(status_code=404, detail="Produit non suivi")
    
    # Met à jour les champs
    for field, value in update_data.dict(exclude_unset=True).items():
        setattr(tracked, field, value)
    
    db.commit()
    db.refresh(tracked)
    
    return tracked


@router.delete("/products/{product_id}/track", status_code=status.HTTP_204_NO_CONTENT)
def stop_tracking_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Arrête de suivre un produit"""
    tracked = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id,
        TrackedProduct.product_id == product_id
    ).first()
    
    if not tracked:
        raise HTTPException(status_code=404, detail="Produit non suivi")
    
    db.delete(tracked)
    db.commit()
    
    return None


@router.post("/products/{product_id}/refresh", response_model=schemas.MessageResponse)
async def refresh_product_price(
    product_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Force le rafraîchissement du prix d'un produit"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produit non trouvé")
    
    # Lance le scraping
    task = scrape_product.delay(product_id)
    
    return schemas.MessageResponse(
        message="Rafraîchissement en cours",
        success=True
    )


# ====================
# PREDICTIONS ENDPOINTS
# ====================

@router.get("/products/{product_id}/prediction", response_model=schemas.PricePrediction)
def get_price_prediction(
    product_id: int,
    days: int = 30,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Obtient les prédictions de prix pour un produit
    - Tendance future
    - Recommandations d'achat
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produit non trouvé")
    
    ml_service = MLService(db)
    prediction = ml_service.predict_price_trend(product_id, days)
    
    if not prediction:
        raise HTTPException(
            status_code=400,
            detail="Pas assez de données pour faire une prédiction"
        )
    
    return prediction


@router.get("/products/{product_id}/best-time", response_model=dict)
def get_best_time_to_buy(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Trouve le meilleur moment pour acheter le produit"""
    ml_service = MLService(db)
    best_time = ml_service.get_best_time_to_buy(product_id)
    
    if not best_time:
        raise HTTPException(
            status_code=404,
            detail="Aucune prédiction disponible"
        )
    
    return best_time


# ====================
# COMPARISON ENDPOINTS
# ====================

@router.get("/products/{product_id}/compare", response_model=schemas.PriceComparison)
def compare_prices(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compare les prix du produit sur différents sites"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produit non trouvé")
    
    # Récupère les prix concurrents récents
    competitor_prices = db.query(CompetitorPrice).filter(
        CompetitorPrice.product_id == product_id,
        CompetitorPrice.timestamp >= datetime.utcnow() - timedelta(days=1)
    ).all()
    
    # Récupère le prix actuel
    current_price_record = db.query(PriceHistory).filter(
        PriceHistory.product_id == product_id
    ).order_by(PriceHistory.timestamp.desc()).first()
    
    prices = []
    
    # Ajoute le prix actuel
    if current_price_record:
        prices.append({
            "site": product.site,
            "price": current_price_record.price,
            "url": product.url,
            "timestamp": current_price_record.timestamp.isoformat(),
            "is_available": current_price_record.is_available
        })
    
    # Ajoute les prix concurrents
    for comp in competitor_prices:
        prices.append({
            "site": comp.competitor_site,
            "price": comp.price,
            "url": comp.competitor_url,
            "timestamp": comp.timestamp.isoformat(),
            "is_available": comp.is_available
        })
    
    if not prices:
        raise HTTPException(
            status_code=404,
            detail="Aucun prix disponible pour comparaison"
        )
    
    # Trouve le meilleur prix
    available_prices = [p for p in prices if p.get('is_available', True)]
    if available_prices:
        best_price_entry = min(available_prices, key=lambda x: x['price'])
        best_price = best_price_entry['price']
        best_site = best_price_entry['site']
        
        current_site_price = next(
            (p['price'] for p in prices if p['site'] == product.site),
            best_price
        )
        savings = current_site_price - best_price
    else:
        best_price = 0
        best_site = ""
        savings = 0
    
    return schemas.PriceComparison(
        product_id=product_id,
        product_title=product.title or "Sans titre",
        prices=prices,
        best_price=best_price,
        best_site=best_site,
        savings=savings
    )


# ====================
# ALERTS ENDPOINTS
# ====================

@router.get("/alerts", response_model=List[schemas.PriceAlert])
def get_alerts(
    skip: int = 0,
    limit: int = 50,
    is_read: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Récupère les alertes de l'utilisateur"""
    query = db.query(PriceAlert).filter(
        PriceAlert.user_id == current_user.id
    )
    
    if is_read is not None:
        query = query.filter(PriceAlert.is_read == is_read)
    
    alerts = query.order_by(
        PriceAlert.sent_at.desc()
    ).offset(skip).limit(limit).all()
    
    return alerts


@router.put("/alerts/{alert_id}/read", response_model=schemas.PriceAlert)
def mark_alert_as_read(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Marque une alerte comme lue"""
    alert = db.query(PriceAlert).filter(
        PriceAlert.id == alert_id,
        PriceAlert.user_id == current_user.id
    ).first()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alerte non trouvée")
    
    alert.is_read = True
    db.commit()
    db.refresh(alert)
    
    return alert


@router.get("/alerts/config", response_model=schemas.AlertConfig)
def get_alert_config(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Récupère la configuration des alertes"""
    config = db.query(AlertConfig).filter(
        AlertConfig.user_id == current_user.id
    ).first()
    
    if not config:
        raise HTTPException(
            status_code=404,
            detail="Configuration non trouvée"
        )
    
    return config


@router.post("/alerts/config", response_model=schemas.AlertConfig, status_code=status.HTTP_201_CREATED)
def create_alert_config(
    config_data: schemas.AlertConfigCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Crée ou met à jour la configuration des alertes"""
    existing_config = db.query(AlertConfig).filter(
        AlertConfig.user_id == current_user.id
    ).first()
    
    if existing_config:
        # Met à jour
        for field, value in config_data.dict(exclude_unset=True).items():
            setattr(existing_config, field, value)
        db.commit()
        db.refresh(existing_config)
        return existing_config
    else:
        # Crée
        config = AlertConfig(
            user_id=current_user.id,
            **config_data.dict()
        )
        db.add(config)
        db.commit()
        db.refresh(config)
        return config


# ====================
# STATISTICS ENDPOINTS
# ====================

@router.get("/stats/dashboard", response_model=schemas.ProductStats)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Récupère les statistiques pour le dashboard"""
    # Nombre total de produits suivis
    total_products = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id
    ).count()
    
    # Nombre de trackers actifs
    active_trackers = db.query(TrackedProduct).filter(
        TrackedProduct.user_id == current_user.id,
        TrackedProduct.is_active == True
    ).count()
    
    # Alertes envoyées aujourd'hui
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    alerts_today = db.query(PriceAlert).filter(
        PriceAlert.user_id == current_user.id,
        PriceAlert.sent_at >= today_start
    ).count()
    
    # Réduction moyenne
    recent_discounts = db.query(PriceHistory.discount_percent).join(
        TrackedProduct, PriceHistory.product_id == TrackedProduct.product_id
    ).filter(
        TrackedProduct.user_id == current_user.id,
        PriceHistory.discount_percent.isnot(None),
        PriceHistory.timestamp >= datetime.utcnow() - timedelta(days=7)
    ).all()
    
    avg_discount = sum(d[0] for d in recent_discounts) / len(recent_discounts) if recent_discounts else 0
    
    # Meilleurs deals (top 5)
    best_deals = []  # TODO: Implémenter la logique
    
    return schemas.ProductStats(
        total_products=total_products,
        active_trackers=active_trackers,
        alerts_sent_today=alerts_today,
        average_discount=avg_discount,
        best_deals=best_deals
    )


# Fonction helper pour l'authentification (à implémenter)
async def get_current_user(db: Session = Depends(get_db)):
    # TODO: Implémenter l'authentification JWT
    # Pour l'instant, retourne un utilisateur de test
    user = db.query(User).first()
    if not user:
        raise HTTPException(status_code=401, detail="Non authentifié")
    return user

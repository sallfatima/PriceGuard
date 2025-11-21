from celery import Celery
from celery.schedules import crontab
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.models import Product, PriceHistory, TrackedProduct, User, PriceAlert, ScrapingLog
from app.scrapers.scrapers import ScraperFactory
from app.services.alert_service import AlertService
from app.services.ml_service import MLService
import asyncio

# Configuration Celery
celery_app = Celery(
    "price_tracker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND
)

celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Europe/Paris',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes max par tâche
    worker_max_tasks_per_child=100,
)

# Configuration des tâches périodiques
celery_app.conf.beat_schedule = {
    'scrape-all-products': {
        'task': 'app.tasks.celery_tasks.scrape_all_products',
        'schedule': crontab(minute=f'*/{settings.SCRAPING_INTERVAL_MINUTES}'),
    },
    'check-price-alerts': {
        'task': 'app.tasks.celery_tasks.check_and_send_alerts',
        'schedule': crontab(minute='*/5'),  # Toutes les 5 minutes
    },
    'update-ml-predictions': {
        'task': 'app.tasks.celery_tasks.update_predictions',
        'schedule': crontab(hour='*/6'),  # Toutes les 6 heures
    },
    'cleanup-old-data': {
        'task': 'app.tasks.celery_tasks.cleanup_old_data',
        'schedule': crontab(hour=3, minute=0),  # Tous les jours à 3h
    },
}


@celery_app.task(name="app.tasks.celery_tasks.scrape_product")
def scrape_product(product_id: int):
    """Scrape un produit spécifique"""
    from app.core.database import SessionLocal
    
    db = SessionLocal()
    try:
        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            return {"error": "Product not found"}
        
        # Récupère le scraper approprié
        scraper = ScraperFactory.get_scraper(product.url)
        
        # Lance le scraping
        start_time = datetime.utcnow()
        data = asyncio.run(scraper.scrape(product.url))
        end_time = datetime.utcnow()
        response_time = (end_time - start_time).total_seconds()
        
        # Log le scraping
        log = ScrapingLog(
            product_id=product_id,
            site=product.site,
            status='success' if 'error' not in data else 'failed',
            error_message=data.get('error'),
            response_time=response_time,
            timestamp=datetime.utcnow()
        )
        db.add(log)
        
        if 'error' not in data:
            # Met à jour le produit
            if data.get('title'):
                product.title = data['title']
            if data.get('image_url'):
                product.image_url = data['image_url']
            
            # Calcule la réduction
            discount = None
            if data.get('original_price') and data.get('price'):
                discount = ((data['original_price'] - data['price']) / data['original_price']) * 100
            
            # Enregistre l'historique de prix
            price_record = PriceHistory(
                product_id=product_id,
                price=data.get('price'),
                original_price=data.get('original_price'),
                discount_percent=discount,
                is_available=data.get('is_available', True),
                timestamp=datetime.utcnow()
            )
            db.add(price_record)
            
            product.updated_at = datetime.utcnow()
            db.commit()
            
            return {
                "success": True,
                "product_id": product_id,
                "price": data.get('price'),
                "timestamp": datetime.utcnow().isoformat()
            }
        else:
            db.commit()
            return {"success": False, "error": data['error']}
            
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.celery_tasks.scrape_all_products")
def scrape_all_products():
    """Scrape tous les produits actifs"""
    from app.core.database import SessionLocal
    
    db = SessionLocal()
    try:
        # Récupère tous les produits avec des trackers actifs
        products = db.query(Product).join(TrackedProduct).filter(
            TrackedProduct.is_active == True
        ).distinct().all()
        
        results = []
        for product in products:
            # Lance le scraping de manière asynchrone
            result = scrape_product.apply_async(args=[product.id])
            results.append({
                "product_id": product.id,
                "task_id": result.id
            })
        
        return {
            "success": True,
            "total_products": len(products),
            "tasks_launched": len(results)
        }
        
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.celery_tasks.check_and_send_alerts")
def check_and_send_alerts():
    """Vérifie les conditions d'alerte et envoie les notifications"""
    from app.core.database import SessionLocal
    
    db = SessionLocal()
    alert_service = AlertService(db)
    
    try:
        # Récupère tous les produits trackés actifs
        tracked_products = db.query(TrackedProduct).filter(
            TrackedProduct.is_active == True
        ).all()
        
        alerts_sent = 0
        
        for tracked in tracked_products:
            # Récupère les 2 derniers prix
            recent_prices = db.query(PriceHistory).filter(
                PriceHistory.product_id == tracked.product_id
            ).order_by(PriceHistory.timestamp.desc()).limit(2).all()
            
            if len(recent_prices) < 2:
                continue
            
            current_price = recent_prices[0]
            previous_price = recent_prices[1]
            
            # Vérifie baisse de prix
            if tracked.notify_price_drop and current_price.price < previous_price.price:
                discount_percent = ((previous_price.price - current_price.price) / previous_price.price) * 100
                
                if discount_percent >= tracked.notify_threshold:
                    # Envoie l'alerte
                    alert_sent = alert_service.send_price_drop_alert(
                        user_id=tracked.user_id,
                        product=tracked.product,
                        old_price=previous_price.price,
                        new_price=current_price.price,
                        discount_percent=discount_percent
                    )
                    if alert_sent:
                        alerts_sent += 1
            
            # Vérifie prix cible atteint
            if tracked.target_price and current_price.price <= tracked.target_price:
                alert_sent = alert_service.send_target_price_alert(
                    user_id=tracked.user_id,
                    product=tracked.product,
                    current_price=current_price.price,
                    target_price=tracked.target_price
                )
                if alert_sent:
                    alerts_sent += 1
            
            # Vérifie retour en stock
            if tracked.notify_stock and not previous_price.is_available and current_price.is_available:
                alert_sent = alert_service.send_stock_alert(
                    user_id=tracked.user_id,
                    product=tracked.product,
                    current_price=current_price.price
                )
                if alert_sent:
                    alerts_sent += 1
        
        return {
            "success": True,
            "alerts_sent": alerts_sent,
            "products_checked": len(tracked_products)
        }
        
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.celery_tasks.update_predictions")
def update_predictions():
    """Met à jour les prédictions ML pour tous les produits"""
    from app.core.database import SessionLocal
    
    db = SessionLocal()
    ml_service = MLService(db)
    
    try:
        # Récupère tous les produits avec suffisamment d'historique
        products = db.query(Product).join(PriceHistory).group_by(Product.id).having(
            db.func.count(PriceHistory.id) >= 30  # Au moins 30 points de données
        ).all()
        
        predictions_updated = 0
        
        for product in products:
            try:
                # Génère les prédictions
                prediction = ml_service.predict_price_trend(product.id)
                if prediction:
                    predictions_updated += 1
            except Exception as e:
                print(f"Error predicting for product {product.id}: {str(e)}")
                continue
        
        return {
            "success": True,
            "predictions_updated": predictions_updated,
            "total_products": len(products)
        }
        
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.celery_tasks.cleanup_old_data")
def cleanup_old_data():
    """Nettoie les anciennes données"""
    from app.core.database import SessionLocal
    
    db = SessionLocal()
    
    try:
        # Supprime les logs de scraping > 30 jours
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        deleted_logs = db.query(ScrapingLog).filter(
            ScrapingLog.timestamp < thirty_days_ago
        ).delete()
        
        # Supprime les prédictions > 7 jours
        seven_days_ago = datetime.utcnow() - timedelta(days=7)
        deleted_predictions = db.query(MLPrediction).filter(
            MLPrediction.created_at < seven_days_ago
        ).delete()
        
        # Agrège les anciennes données de prix (garde 1 point par jour après 90 jours)
        # Cette partie pourrait être plus complexe selon les besoins
        
        db.commit()
        
        return {
            "success": True,
            "deleted_logs": deleted_logs,
            "deleted_predictions": deleted_predictions
        }
        
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


# Import pour les prédictions ML
from app.models.models import MLPrediction

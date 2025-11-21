import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from telegram import Bot
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from app.core.config import settings
from app.models.models import User, Product, PriceAlert, AlertConfig


class AlertService:
    """Service pour gérer l'envoi d'alertes multi-canaux"""
    
    def __init__(self, db: Session):
        self.db = db
        self.telegram_bot = None
        self.slack_client = None
        
        # Initialize Telegram
        if settings.TELEGRAM_BOT_TOKEN:
            self.telegram_bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        
        # Initialize Slack
        if settings.SLACK_BOT_TOKEN:
            self.slack_client = WebClient(token=settings.SLACK_BOT_TOKEN)
    
    def send_price_drop_alert(
        self,
        user_id: int,
        product: Product,
        old_price: float,
        new_price: float,
        discount_percent: float
    ) -> bool:
        """Envoie une alerte de baisse de prix"""
        
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return False
        
        alert_config = self.db.query(AlertConfig).filter(
            AlertConfig.user_id == user_id
        ).first()
        
        # Vérifie si on peut envoyer l'alerte
        if not self._can_send_alert(user_id, alert_config):
            return False
        
        # Vérifie le seuil minimum de réduction
        if alert_config and discount_percent < alert_config.min_discount_percent:
            return False
        
        # Prépare le message
        message = self._format_price_drop_message(product, old_price, new_price, discount_percent)
        
        # Envoie sur les différents canaux
        channels_used = []
        
        if alert_config and alert_config.email_enabled:
            if self._send_email_alert(user.email, "🔥 Baisse de prix détectée !", message):
                channels_used.append("email")
        
        if alert_config and alert_config.telegram_enabled and alert_config.telegram_chat_id:
            if self._send_telegram_alert(alert_config.telegram_chat_id, message):
                channels_used.append("telegram")
        
        if alert_config and alert_config.slack_enabled and alert_config.slack_webhook_url:
            if self._send_slack_alert(alert_config.slack_webhook_url, message):
                channels_used.append("slack")
        
        # Enregistre l'alerte
        if channels_used:
            alert = PriceAlert(
                user_id=user_id,
                product_id=product.id,
                alert_type="price_drop",
                old_price=old_price,
                new_price=new_price,
                message=message,
                channels=channels_used,
                sent_at=datetime.utcnow()
            )
            self.db.add(alert)
            self.db.commit()
            return True
        
        return False
    
    def send_target_price_alert(
        self,
        user_id: int,
        product: Product,
        current_price: float,
        target_price: float
    ) -> bool:
        """Envoie une alerte quand le prix cible est atteint"""
        
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return False
        
        alert_config = self.db.query(AlertConfig).filter(
            AlertConfig.user_id == user_id
        ).first()
        
        if not self._can_send_alert(user_id, alert_config):
            return False
        
        message = self._format_target_price_message(product, current_price, target_price)
        
        channels_used = []
        
        if alert_config and alert_config.email_enabled:
            if self._send_email_alert(user.email, "🎯 Prix cible atteint !", message):
                channels_used.append("email")
        
        if alert_config and alert_config.telegram_enabled and alert_config.telegram_chat_id:
            if self._send_telegram_alert(alert_config.telegram_chat_id, message):
                channels_used.append("telegram")
        
        if alert_config and alert_config.slack_enabled and alert_config.slack_webhook_url:
            if self._send_slack_alert(alert_config.slack_webhook_url, message):
                channels_used.append("slack")
        
        if channels_used:
            alert = PriceAlert(
                user_id=user_id,
                product_id=product.id,
                alert_type="target_reached",
                old_price=target_price,
                new_price=current_price,
                message=message,
                channels=channels_used,
                sent_at=datetime.utcnow()
            )
            self.db.add(alert)
            self.db.commit()
            return True
        
        return False
    
    def send_stock_alert(
        self,
        user_id: int,
        product: Product,
        current_price: float
    ) -> bool:
        """Envoie une alerte de retour en stock"""
        
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return False
        
        alert_config = self.db.query(AlertConfig).filter(
            AlertConfig.user_id == user_id
        ).first()
        
        if not self._can_send_alert(user_id, alert_config):
            return False
        
        message = self._format_stock_alert_message(product, current_price)
        
        channels_used = []
        
        if alert_config and alert_config.email_enabled:
            if self._send_email_alert(user.email, "📦 Produit de nouveau en stock !", message):
                channels_used.append("email")
        
        if alert_config and alert_config.telegram_enabled and alert_config.telegram_chat_id:
            if self._send_telegram_alert(alert_config.telegram_chat_id, message):
                channels_used.append("telegram")
        
        if alert_config and alert_config.slack_enabled:
            if self._send_slack_alert(alert_config.slack_webhook_url, message):
                channels_used.append("slack")
        
        if channels_used:
            alert = PriceAlert(
                user_id=user_id,
                product_id=product.id,
                alert_type="stock_available",
                new_price=current_price,
                message=message,
                channels=channels_used,
                sent_at=datetime.utcnow()
            )
            self.db.add(alert)
            self.db.commit()
            return True
        
        return False
    
    def _can_send_alert(self, user_id: int, alert_config: Optional[AlertConfig]) -> bool:
        """Vérifie si on peut envoyer une alerte (quotas, heures calmes)"""
        
        # Vérifie les heures calmes
        if alert_config and alert_config.quiet_hours_start and alert_config.quiet_hours_end:
            current_hour = datetime.utcnow().hour
            if alert_config.quiet_hours_start <= current_hour < alert_config.quiet_hours_end:
                return False
        
        # Vérifie le quota quotidien
        if alert_config and alert_config.max_alerts_per_day:
            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            alerts_today = self.db.query(PriceAlert).filter(
                PriceAlert.user_id == user_id,
                PriceAlert.sent_at >= today_start
            ).count()
            
            if alerts_today >= alert_config.max_alerts_per_day:
                return False
        
        return True
    
    def _send_email_alert(self, to_email: str, subject: str, message: str) -> bool:
        """Envoie une alerte par email"""
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = f"{settings.EMAILS_FROM_NAME} <{settings.EMAILS_FROM_EMAIL}>"
            msg['To'] = to_email
            
            # HTML version
            html = f"""
            <html>
              <body style="font-family: Arial, sans-serif; padding: 20px;">
                <div style="max-width: 600px; margin: 0 auto;">
                  <h2 style="color: #ff6b6b;">{subject}</h2>
                  <div style="background: #f8f9fa; padding: 20px; border-radius: 10px;">
                    {message.replace(chr(10), '<br>')}
                  </div>
                  <p style="color: #6c757d; font-size: 12px; margin-top: 20px;">
                    Vous recevez cet email car vous suivez ce produit sur Price Tracker.
                  </p>
                </div>
              </body>
            </html>
            """
            
            part = MIMEText(html, 'html')
            msg.attach(part)
            
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            
            return True
            
        except Exception as e:
            print(f"Error sending email: {str(e)}")
            return False
    
    def _send_telegram_alert(self, chat_id: str, message: str) -> bool:
        """Envoie une alerte via Telegram"""
        if not self.telegram_bot:
            return False
        
        try:
            self.telegram_bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode='Markdown'
            )
            return True
        except Exception as e:
            print(f"Error sending Telegram alert: {str(e)}")
            return False
    
    def _send_slack_alert(self, webhook_url: str, message: str) -> bool:
        """Envoie une alerte via Slack"""
        if not self.slack_client:
            return False
        
        try:
            response = self.slack_client.chat_postMessage(
                channel=settings.SLACK_CHANNEL,
                text=message
            )
            return response["ok"]
        except SlackApiError as e:
            print(f"Error sending Slack alert: {e.response['error']}")
            return False
    
    def _format_price_drop_message(
        self,
        product: Product,
        old_price: float,
        new_price: float,
        discount_percent: float
    ) -> str:
        """Formate le message de baisse de prix"""
        savings = old_price - new_price
        return f"""
🔥 BAISSE DE PRIX DÉTECTÉE !

📦 Produit: {product.title}
🏪 Site: {product.site}

💰 Ancien prix: {old_price:.2f} €
✨ Nouveau prix: {new_price:.2f} €
📉 Réduction: -{discount_percent:.1f}% ({savings:.2f} € d'économie)

🔗 Voir le produit: {product.url}
        """.strip()
    
    def _format_target_price_message(
        self,
        product: Product,
        current_price: float,
        target_price: float
    ) -> str:
        """Formate le message de prix cible atteint"""
        return f"""
🎯 PRIX CIBLE ATTEINT !

📦 Produit: {product.title}
🏪 Site: {product.site}

🎯 Prix cible: {target_price:.2f} €
✨ Prix actuel: {current_price:.2f} €

🔗 Acheter maintenant: {product.url}
        """.strip()
    
    def _format_stock_alert_message(self, product: Product, current_price: float) -> str:
        """Formate le message de retour en stock"""
        return f"""
📦 RETOUR EN STOCK !

📦 Produit: {product.title}
🏪 Site: {product.site}
💰 Prix: {current_price:.2f} €

Le produit que vous suivez est de nouveau disponible !

🔗 Commander: {product.url}
        """.strip()

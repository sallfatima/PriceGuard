import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler
import pickle
import os

from app.models.models import Product, PriceHistory, MLPrediction
from app.core.config import settings


class MLService:
    """Service pour les prédictions ML des tendances de prix"""
    
    def __init__(self, db: Session):
        self.db = db
        self.model = None
        self.scaler = StandardScaler()
        self._load_or_create_model()
    
    def _load_or_create_model(self):
        """Charge le modèle existant ou en crée un nouveau"""
        if os.path.exists(settings.ML_MODEL_PATH):
            try:
                with open(settings.ML_MODEL_PATH, 'rb') as f:
                    self.model = pickle.load(f)
            except Exception as e:
                print(f"Error loading model: {e}")
                self.model = RandomForestRegressor(
                    n_estimators=100,
                    max_depth=10,
                    random_state=42
                )
        else:
            self.model = RandomForestRegressor(
                n_estimators=100,
                max_depth=10,
                random_state=42
            )
    
    def predict_price_trend(
        self,
        product_id: int,
        days_ahead: int = 30
    ) -> Optional[Dict]:
        """Prédit la tendance de prix pour les N prochains jours"""
        
        # Récupère l'historique des prix
        price_history = self.db.query(PriceHistory).filter(
            PriceHistory.product_id == product_id
        ).order_by(PriceHistory.timestamp.asc()).all()
        
        if len(price_history) < 30:
            return None  # Pas assez de données
        
        # Prépare les données
        df = self._prepare_dataframe(price_history)
        
        # Crée les features
        features = self._create_features(df)
        
        # Entraîne ou met à jour le modèle
        if len(features) > 50:
            self._train_model(features)
        
        # Génère les prédictions
        predictions = self._generate_predictions(features, days_ahead)
        
        # Analyse la tendance
        trend = self._analyze_trend(predictions)
        
        # Sauvegarde les prédictions en DB
        self._save_predictions(product_id, predictions)
        
        return {
            "product_id": product_id,
            "current_price": float(df['price'].iloc[-1]),
            "predictions": predictions,
            "trend": trend,
            "confidence": self._calculate_confidence(df),
            "recommendation": self._generate_recommendation(trend, predictions)
        }
    
    def _prepare_dataframe(self, price_history: List[PriceHistory]) -> pd.DataFrame:
        """Convertit l'historique en DataFrame"""
        data = []
        for record in price_history:
            data.append({
                'timestamp': record.timestamp,
                'price': record.price,
                'is_available': record.is_available,
                'discount_percent': record.discount_percent or 0
            })
        
        df = pd.DataFrame(data)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df = df.sort_values('timestamp')
        return df
    
    def _create_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Crée les features pour le ML"""
        df = df.copy()
        
        # Features temporelles
        df['day_of_week'] = df['timestamp'].dt.dayofweek
        df['day_of_month'] = df['timestamp'].dt.day
        df['month'] = df['timestamp'].dt.month
        df['hour'] = df['timestamp'].dt.hour
        
        # Features de prix
        df['price_rolling_mean_7'] = df['price'].rolling(window=7, min_periods=1).mean()
        df['price_rolling_std_7'] = df['price'].rolling(window=7, min_periods=1).std()
        df['price_rolling_mean_30'] = df['price'].rolling(window=30, min_periods=1).mean()
        
        # Tendances
        df['price_diff'] = df['price'].diff()
        df['price_pct_change'] = df['price'].pct_change()
        
        # Features de disponibilité
        df['was_available'] = df['is_available'].shift(1).fillna(1)
        
        # Lag features
        for lag in [1, 7, 14]:
            df[f'price_lag_{lag}'] = df['price'].shift(lag)
        
        # Remplit les NaN
        df = df.fillna(method='bfill').fillna(0)
        
        return df
    
    def _train_model(self, features: pd.DataFrame):
        """Entraîne le modèle ML"""
        feature_cols = [
            'day_of_week', 'day_of_month', 'month',
            'price_rolling_mean_7', 'price_rolling_std_7',
            'price_rolling_mean_30', 'price_diff',
            'price_pct_change', 'was_available',
            'price_lag_1', 'price_lag_7', 'price_lag_14'
        ]
        
        # Prépare X et y
        X = features[feature_cols].values
        y = features['price'].values
        
        # Split train/test (80/20)
        split_idx = int(len(X) * 0.8)
        X_train, X_test = X[:split_idx], X[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]
        
        # Normalise
        X_train_scaled = self.scaler.fit_transform(X_train)
        
        # Entraîne
        self.model.fit(X_train_scaled, y_train)
        
        # Sauvegarde le modèle
        os.makedirs(os.path.dirname(settings.ML_MODEL_PATH), exist_ok=True)
        with open(settings.ML_MODEL_PATH, 'wb') as f:
            pickle.dump(self.model, f)
    
    def _generate_predictions(
        self,
        features: pd.DataFrame,
        days_ahead: int
    ) -> List[Dict]:
        """Génère les prédictions futures"""
        predictions = []
        last_features = features.iloc[-1].copy()
        
        for day in range(1, days_ahead + 1):
            # Prépare les features pour la prédiction
            pred_features = self._prepare_prediction_features(last_features, day)
            
            # Fait la prédiction
            X_pred = self.scaler.transform([pred_features])
            predicted_price = self.model.predict(X_pred)[0]
            
            # Calcule la confiance (basée sur la variance des arbres)
            if hasattr(self.model, 'estimators_'):
                tree_predictions = [tree.predict([pred_features])[0] 
                                  for tree in self.model.estimators_]
                confidence = 1 - (np.std(tree_predictions) / np.mean(tree_predictions))
            else:
                confidence = 0.7
            
            prediction_date = datetime.utcnow() + timedelta(days=day)
            
            predictions.append({
                'date': prediction_date.isoformat(),
                'price': float(max(0, predicted_price)),  # Prix ne peut être négatif
                'confidence': float(max(0, min(1, confidence)))
            })
            
            # Met à jour les features pour la prochaine prédiction
            last_features = self._update_features(last_features, predicted_price)
        
        return predictions
    
    def _prepare_prediction_features(self, last_features: pd.Series, day: int) -> List:
        """Prépare les features pour une prédiction"""
        future_date = datetime.utcnow() + timedelta(days=day)
        
        features = [
            future_date.weekday(),  # day_of_week
            future_date.day,  # day_of_month
            future_date.month,  # month
            last_features['price_rolling_mean_7'],
            last_features['price_rolling_std_7'],
            last_features['price_rolling_mean_30'],
            last_features['price_diff'],
            last_features['price_pct_change'],
            1,  # was_available (assume disponible)
            last_features['price'],  # price_lag_1
            last_features.get('price_lag_7', last_features['price']),
            last_features.get('price_lag_14', last_features['price'])
        ]
        
        return features
    
    def _update_features(self, features: pd.Series, new_price: float) -> pd.Series:
        """Met à jour les features avec le nouveau prix prédit"""
        features = features.copy()
        features['price_lag_14'] = features.get('price_lag_7', features['price'])
        features['price_lag_7'] = features['price_lag_1']
        features['price_lag_1'] = new_price
        return features
    
    def _analyze_trend(self, predictions: List[Dict]) -> str:
        """Analyse la tendance générale"""
        prices = [p['price'] for p in predictions]
        
        # Calcule la tendance linéaire
        x = np.arange(len(prices))
        z = np.polyfit(x, prices, 1)
        slope = z[0]
        
        # Détermine la tendance
        if slope < -0.5:
            return "falling"
        elif slope > 0.5:
            return "rising"
        else:
            return "stable"
    
    def _calculate_confidence(self, df: pd.DataFrame) -> float:
        """Calcule la confiance globale de la prédiction"""
        # Basé sur la volatilité et la quantité de données
        volatility = df['price'].std() / df['price'].mean()
        data_quality = min(1.0, len(df) / 100)  # Plus de données = meilleure qualité
        
        confidence = (1 - volatility) * 0.6 + data_quality * 0.4
        return float(max(0, min(1, confidence)))
    
    def _generate_recommendation(self, trend: str, predictions: List[Dict]) -> str:
        """Génère une recommandation d'achat"""
        current_price = predictions[0]['price'] if predictions else 0
        future_price = predictions[-1]['price'] if len(predictions) > 7 else current_price
        
        price_change = ((future_price - current_price) / current_price) * 100
        
        if trend == "falling" or price_change < -5:
            return "⏳ Attendre - Le prix devrait baisser prochainement"
        elif trend == "rising" or price_change > 5:
            return "🚀 Acheter maintenant - Le prix risque d'augmenter"
        else:
            return "⚖️ Prix stable - Bon moment pour acheter si nécessaire"
    
    def _save_predictions(self, product_id: int, predictions: List[Dict]):
        """Sauvegarde les prédictions en base de données"""
        for pred in predictions:
            ml_prediction = MLPrediction(
                product_id=product_id,
                predicted_price=pred['price'],
                confidence_score=pred['confidence'],
                prediction_horizon=30,
                model_version="v1.0",
                prediction_date=datetime.fromisoformat(pred['date'].replace('Z', '+00:00')),
                features={}
            )
            self.db.add(ml_prediction)
        
        self.db.commit()
    
    def get_best_time_to_buy(self, product_id: int) -> Optional[Dict]:
        """Trouve le meilleur moment pour acheter basé sur les prédictions"""
        predictions = self.db.query(MLPrediction).filter(
            MLPrediction.product_id == product_id,
            MLPrediction.created_at >= datetime.utcnow() - timedelta(days=1)
        ).order_by(MLPrediction.prediction_date.asc()).all()
        
        if not predictions:
            return None
        
        # Trouve le prix minimum prédit
        min_pred = min(predictions, key=lambda x: x.predicted_price)
        
        return {
            "best_date": min_pred.prediction_date.isoformat(),
            "expected_price": float(min_pred.predicted_price),
            "confidence": float(min_pred.confidence_score),
            "days_to_wait": (min_pred.prediction_date - datetime.utcnow()).days
        }

# 📡 Exemples de Requêtes API

Ce fichier contient des exemples de requêtes cURL pour tester l'API Price Tracker.

## Configuration
```bash
export API_URL="http://localhost:8000/api/v1"
export TOKEN="your-jwt-token"  # Si authentification activée
```

## 🏥 Health Check

```bash
# Vérifier que l'API est en ligne
curl http://localhost:8000/health
```

## 📦 Produits

### Ajouter un produit à suivre (Amazon)
```bash
curl -X POST "${API_URL}/products/track" \
  -H "Content-Type: application/json" \
  -d '{
    "product_url": "https://www.amazon.fr/dp/B08N5WRWNW",
    "target_price": 899.99,
    "notify_price_drop": true,
    "notify_stock": true,
    "notify_threshold": 10.0
  }'
```

### Ajouter un produit (Cdiscount)
```bash
curl -X POST "${API_URL}/products/track" \
  -H "Content-Type: application/json" \
  -d '{
    "product_url": "https://www.cdiscount.com/informatique/ordinateurs-pc-portables/...",
    "target_price": 799.00,
    "notify_price_drop": true,
    "notify_threshold": 5.0
  }'
```

### Récupérer tous les produits suivis
```bash
curl "${API_URL}/products"
```

### Récupérer uniquement les produits actifs
```bash
curl "${API_URL}/products?is_active=true"
```

### Pagination
```bash
curl "${API_URL}/products?skip=0&limit=10"
```

### Détails d'un produit avec historique
```bash
curl "${API_URL}/products/1?days=30"
```

### Historique de prix d'un produit
```bash
# Sur 7 jours
curl "${API_URL}/products/1/history?days=7"

# Sur 30 jours
curl "${API_URL}/products/1/history?days=30"

# Sur 90 jours
curl "${API_URL}/products/1/history?days=90"
```

### Mettre à jour un produit suivi
```bash
curl -X PUT "${API_URL}/products/1/track" \
  -H "Content-Type: application/json" \
  -d '{
    "target_price": 849.99,
    "notify_threshold": 15.0
  }'
```

### Désactiver temporairement le suivi
```bash
curl -X PUT "${API_URL}/products/1/track" \
  -H "Content-Type: application/json" \
  -d '{
    "is_active": false
  }'
```

### Arrêter de suivre un produit
```bash
curl -X DELETE "${API_URL}/products/1/track"
```

### Forcer le rafraîchissement du prix
```bash
curl -X POST "${API_URL}/products/1/refresh"
```

## 🔮 Prédictions ML

### Obtenir les prédictions de prix
```bash
# Sur 30 jours
curl "${API_URL}/products/1/prediction?days=30"

# Sur 7 jours
curl "${API_URL}/products/1/prediction?days=7"
```

### Meilleur moment pour acheter
```bash
curl "${API_URL}/products/1/best-time"
```

## 🔍 Comparaison de prix

### Comparer les prix entre sites
```bash
curl "${API_URL}/products/1/compare"
```

## 🔔 Alertes

### Récupérer toutes les alertes
```bash
curl "${API_URL}/alerts"
```

### Récupérer uniquement les alertes non lues
```bash
curl "${API_URL}/alerts?is_read=false"
```

### Pagination des alertes
```bash
curl "${API_URL}/alerts?skip=0&limit=20"
```

### Marquer une alerte comme lue
```bash
curl -X PUT "${API_URL}/alerts/1/read"
```

### Récupérer la configuration des alertes
```bash
curl "${API_URL}/alerts/config"
```

### Créer/Mettre à jour la configuration des alertes
```bash
curl -X POST "${API_URL}/alerts/config" \
  -H "Content-Type: application/json" \
  -d '{
    "email_enabled": true,
    "telegram_enabled": true,
    "telegram_chat_id": "123456789",
    "slack_enabled": false,
    "min_discount_percent": 15.0,
    "max_alerts_per_day": 20,
    "quiet_hours_start": 22,
    "quiet_hours_end": 8
  }'
```

### Configuration Telegram uniquement
```bash
curl -X POST "${API_URL}/alerts/config" \
  -H "Content-Type: application/json" \
  -d '{
    "email_enabled": false,
    "telegram_enabled": true,
    "telegram_chat_id": "987654321",
    "min_discount_percent": 10.0
  }'
```

## 📊 Statistiques

### Dashboard des statistiques
```bash
curl "${API_URL}/stats/dashboard"
```

## 🧪 Exemples de Tests Complets

### Workflow complet
```bash
# 1. Vérifier que l'API fonctionne
curl http://localhost:8000/health

# 2. Ajouter un produit
PRODUCT_RESPONSE=$(curl -s -X POST "${API_URL}/products/track" \
  -H "Content-Type: application/json" \
  -d '{
    "product_url": "https://www.amazon.fr/dp/B08N5WRWNW",
    "target_price": 899.99,
    "notify_price_drop": true,
    "notify_threshold": 10.0
  }')

# Extraire l'ID du produit
PRODUCT_ID=$(echo $PRODUCT_RESPONSE | jq -r '.product.id')
echo "Product ID: $PRODUCT_ID"

# 3. Attendre un peu que le scraping se fasse
sleep 5

# 4. Vérifier l'historique
curl "${API_URL}/products/${PRODUCT_ID}/history?days=1"

# 5. Configurer les alertes
curl -X POST "${API_URL}/alerts/config" \
  -H "Content-Type: application/json" \
  -d '{
    "email_enabled": true,
    "min_discount_percent": 10.0
  }'

# 6. Voir les stats
curl "${API_URL}/stats/dashboard"
```

### Test avec plusieurs produits
```bash
# iPhone
curl -X POST "${API_URL}/products/track" \
  -H "Content-Type: application/json" \
  -d '{
    "product_url": "https://www.amazon.fr/dp/B0CHWRXH8B",
    "target_price": 1099.00,
    "notify_threshold": 5.0
  }'

# MacBook
curl -X POST "${API_URL}/products/track" \
  -H "Content-Type: application/json" \
  -d '{
    "product_url": "https://www.amazon.fr/dp/B0CM5JV26D",
    "target_price": 1899.00,
    "notify_threshold": 10.0
  }'

# AirPods
curl -X POST "${API_URL}/products/track" \
  -H "Content-Type: application/json" \
  -d '{
    "product_url": "https://www.amazon.fr/dp/B0CHWV2B2B",
    "target_price": 199.00,
    "notify_threshold": 15.0
  }'

# Voir tous les produits
curl "${API_URL}/products" | jq
```

## 🔑 Avec Authentification JWT (si activée)

### Login
```bash
TOKEN=$(curl -s -X POST "${API_URL}/auth/login" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "password123"
  }' | jq -r '.access_token')

echo "Token: $TOKEN"
```

### Utiliser le token
```bash
curl -H "Authorization: Bearer $TOKEN" "${API_URL}/products"
```

## 💡 Tips

### Formatter la sortie JSON avec jq
```bash
curl "${API_URL}/products" | jq '.'
```

### Sauvegarder la réponse dans un fichier
```bash
curl "${API_URL}/products" > products.json
```

### Voir les headers de la réponse
```bash
curl -i "${API_URL}/products"
```

### Mode verbose pour debug
```bash
curl -v "${API_URL}/products"
```

### Mesurer le temps de réponse
```bash
curl -w "\nTime: %{time_total}s\n" "${API_URL}/products"
```

### Tester la performance
```bash
# 10 requêtes en parallèle
for i in {1..10}; do
  curl -s "${API_URL}/products" > /dev/null &
done
wait
```

## 🐛 Debug

### Vérifier la connexion à la base de données
```bash
docker-compose exec db psql -U postgres -d price_tracker -c "SELECT COUNT(*) FROM products;"
```

### Vérifier Redis
```bash
docker-compose exec redis redis-cli ping
```

### Voir les logs de l'API
```bash
docker-compose logs -f api
```

### Voir les logs de Celery
```bash
docker-compose logs -f celery_worker
```

## 📈 Monitoring

### Accéder à Flower (Celery monitoring)
```bash
open http://localhost:5555
```

### Voir les tâches Celery en cours
```bash
curl http://localhost:5555/api/tasks
```

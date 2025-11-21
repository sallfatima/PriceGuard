#!/usr/bin/env python3
"""
Script de test pour vérifier le bon fonctionnement de l'API
"""

import requests
import json
import time
from datetime import datetime

API_BASE = "http://localhost:8000/api/v1"

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'

def print_success(message):
    print(f"{Colors.GREEN}✓ {message}{Colors.END}")

def print_error(message):
    print(f"{Colors.RED}✗ {message}{Colors.END}")

def print_info(message):
    print(f"{Colors.BLUE}ℹ {message}{Colors.END}")

def print_warning(message):
    print(f"{Colors.YELLOW}⚠ {message}{Colors.END}")

def test_health_check():
    """Test le endpoint de health check"""
    print_info("Test: Health Check")
    try:
        response = requests.get(f"{API_BASE.replace('/api/v1', '')}/health")
        if response.status_code == 200:
            print_success("Health check OK")
            return True
        else:
            print_error(f"Health check failed: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Health check error: {str(e)}")
        return False

def test_track_product():
    """Test l'ajout d'un produit à suivre"""
    print_info("Test: Track Product")
    
    product_data = {
        "product_url": "https://www.amazon.fr/dp/B08N5WRWNW",
        "target_price": 899.99,
        "notify_price_drop": True,
        "notify_stock": True,
        "notify_threshold": 10.0
    }
    
    try:
        response = requests.post(
            f"{API_BASE}/products/track",
            json=product_data,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code in [200, 201]:
            data = response.json()
            print_success(f"Product tracked successfully (ID: {data.get('id')})")
            return data.get('product', {}).get('id')
        elif response.status_code == 400:
            print_warning("Product already tracked")
            return None
        else:
            print_error(f"Failed to track product: {response.status_code}")
            print_error(f"Response: {response.text}")
            return None
    except Exception as e:
        print_error(f"Error tracking product: {str(e)}")
        return None

def test_get_products():
    """Test la récupération des produits suivis"""
    print_info("Test: Get Tracked Products")
    
    try:
        response = requests.get(f"{API_BASE}/products")
        
        if response.status_code == 200:
            products = response.json()
            print_success(f"Retrieved {len(products)} tracked products")
            return products
        else:
            print_error(f"Failed to get products: {response.status_code}")
            return None
    except Exception as e:
        print_error(f"Error getting products: {str(e)}")
        return None

def test_price_history(product_id):
    """Test la récupération de l'historique des prix"""
    print_info(f"Test: Get Price History for product {product_id}")
    
    try:
        response = requests.get(f"{API_BASE}/products/{product_id}/history?days=30")
        
        if response.status_code == 200:
            history = response.json()
            print_success(f"Retrieved {len(history)} price points")
            return True
        else:
            print_error(f"Failed to get price history: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Error getting price history: {str(e)}")
        return False

def test_refresh_price(product_id):
    """Test le rafraîchissement d'un prix"""
    print_info(f"Test: Refresh Price for product {product_id}")
    
    try:
        response = requests.post(f"{API_BASE}/products/{product_id}/refresh")
        
        if response.status_code == 200:
            print_success("Price refresh initiated")
            return True
        else:
            print_error(f"Failed to refresh price: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Error refreshing price: {str(e)}")
        return False

def test_alerts_config():
    """Test la configuration des alertes"""
    print_info("Test: Alert Configuration")
    
    config_data = {
        "email_enabled": True,
        "telegram_enabled": False,
        "min_discount_percent": 15.0,
        "max_alerts_per_day": 20
    }
    
    try:
        response = requests.post(
            f"{API_BASE}/alerts/config",
            json=config_data,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code in [200, 201]:
            print_success("Alert configuration saved")
            return True
        else:
            print_error(f"Failed to save alert config: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Error saving alert config: {str(e)}")
        return False

def test_dashboard_stats():
    """Test les statistiques du dashboard"""
    print_info("Test: Dashboard Statistics")
    
    try:
        response = requests.get(f"{API_BASE}/stats/dashboard")
        
        if response.status_code == 200:
            stats = response.json()
            print_success("Dashboard stats retrieved")
            print(f"  - Total products: {stats.get('total_products')}")
            print(f"  - Active trackers: {stats.get('active_trackers')}")
            print(f"  - Alerts today: {stats.get('alerts_sent_today')}")
            return True
        else:
            print_error(f"Failed to get dashboard stats: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Error getting dashboard stats: {str(e)}")
        return False

def run_all_tests():
    """Lance tous les tests"""
    print("\n" + "="*60)
    print(f"{Colors.BLUE}🧪 Price Tracker API - Test Suite{Colors.END}")
    print("="*60 + "\n")
    
    results = {
        "passed": 0,
        "failed": 0,
        "warnings": 0
    }
    
    # Test 1: Health Check
    if test_health_check():
        results["passed"] += 1
    else:
        results["failed"] += 1
        print_error("Cannot continue tests without API connection")
        return results
    
    print()
    
    # Test 2: Track Product
    product_id = test_track_product()
    if product_id:
        results["passed"] += 1
    elif product_id is None:
        results["warnings"] += 1
    else:
        results["failed"] += 1
    
    print()
    
    # Test 3: Get Products
    products = test_get_products()
    if products:
        results["passed"] += 1
        if products and not product_id:
            product_id = products[0].get('product', {}).get('id')
    else:
        results["failed"] += 1
    
    print()
    
    # Test 4: Price History
    if product_id:
        if test_price_history(product_id):
            results["passed"] += 1
        else:
            results["failed"] += 1
    else:
        print_warning("Skipping price history test (no product ID)")
        results["warnings"] += 1
    
    print()
    
    # Test 5: Refresh Price
    if product_id:
        if test_refresh_price(product_id):
            results["passed"] += 1
        else:
            results["failed"] += 1
    else:
        print_warning("Skipping refresh test (no product ID)")
        results["warnings"] += 1
    
    print()
    
    # Test 6: Alert Config
    if test_alerts_config():
        results["passed"] += 1
    else:
        results["failed"] += 1
    
    print()
    
    # Test 7: Dashboard Stats
    if test_dashboard_stats():
        results["passed"] += 1
    else:
        results["failed"] += 1
    
    # Summary
    print("\n" + "="*60)
    print(f"{Colors.BLUE}📊 Test Summary{Colors.END}")
    print("="*60)
    print(f"{Colors.GREEN}Passed: {results['passed']}{Colors.END}")
    print(f"{Colors.RED}Failed: {results['failed']}{Colors.END}")
    print(f"{Colors.YELLOW}Warnings: {results['warnings']}{Colors.END}")
    
    if results['failed'] == 0:
        print(f"\n{Colors.GREEN}🎉 All tests passed!{Colors.END}\n")
    else:
        print(f"\n{Colors.RED}❌ Some tests failed{Colors.END}\n")
    
    return results

if __name__ == "__main__":
    print(f"\n{Colors.BLUE}Starting API tests...{Colors.END}")
    print(f"API Base URL: {API_BASE}\n")
    
    run_all_tests()

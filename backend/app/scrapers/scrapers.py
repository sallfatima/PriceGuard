import re
from abc import ABC, abstractmethod
from typing import Optional, Dict
from bs4 import BeautifulSoup
import requests
from playwright.async_api import async_playwright
from app.core.config import settings


class BaseScraper(ABC):
    """Classe de base pour tous les scrapers"""
    
    def __init__(self):
        self.headers = {
            'User-Agent': settings.USER_AGENT,
            'Accept-Language': 'fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        }
    
    @abstractmethod
    async def scrape(self, url: str) -> Dict:
        """Méthode à implémenter pour chaque site"""
        pass
    
    def extract_price(self, text: str) -> Optional[float]:
        """Extrait le prix d'un texte"""
        if not text:
            return None
        # Nettoie et convertit le prix
        price_str = re.sub(r'[^\d,.]', '', text.replace(',', '.'))
        try:
            return float(price_str)
        except ValueError:
            return None


class AmazonScraper(BaseScraper):
    """Scraper pour Amazon"""
    
    async def scrape(self, url: str) -> Dict:
        """Scrape un produit Amazon"""
        try:
            # Amazon nécessite souvent un navigateur réel
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=settings.PLAYWRIGHT_HEADLESS
                )
                page = await browser.new_page()
                await page.goto(url)
                
                # Attend que le prix soit chargé
                await page.wait_for_selector('#priceblock_ourprice, .a-price-whole', timeout=5000)
                
                content = await page.content()
                await browser.close()
            
            soup = BeautifulSoup(content, 'lxml')
            
            # Extraction des données
            data = {
                'title': self._extract_title(soup),
                'price': self._extract_price(soup),
                'original_price': self._extract_original_price(soup),
                'is_available': self._check_availability(soup),
                'image_url': self._extract_image(soup),
                'asin': self._extract_asin(url),
                'rating': self._extract_rating(soup),
                'reviews_count': self._extract_reviews_count(soup),
            }
            
            return data
            
        except Exception as e:
            return {'error': str(e), 'success': False}
    
    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        """Extrait le titre du produit"""
        selectors = [
            '#productTitle',
            '#title',
            'h1.a-size-large'
        ]
        for selector in selectors:
            element = soup.select_one(selector)
            if element:
                return element.get_text().strip()
        return None
    
    def _extract_price(self, soup: BeautifulSoup) -> Optional[float]:
        """Extrait le prix actuel"""
        selectors = [
            '.a-price-whole',
            '#priceblock_ourprice',
            '#priceblock_dealprice',
            '.a-price .a-offscreen'
        ]
        for selector in selectors:
            element = soup.select_one(selector)
            if element:
                price_text = element.get_text()
                return self.extract_price(price_text)
        return None
    
    def _extract_original_price(self, soup: BeautifulSoup) -> Optional[float]:
        """Extrait le prix barré"""
        selectors = [
            '.a-text-price .a-offscreen',
            '#priceblock_saleprice',
        ]
        for selector in selectors:
            element = soup.select_one(selector)
            if element:
                price_text = element.get_text()
                return self.extract_price(price_text)
        return None
    
    def _check_availability(self, soup: BeautifulSoup) -> bool:
        """Vérifie la disponibilité"""
        availability = soup.select_one('#availability')
        if availability:
            text = availability.get_text().lower()
            return 'en stock' in text or 'available' in text
        return True  # Par défaut considéré disponible
    
    def _extract_image(self, soup: BeautifulSoup) -> Optional[str]:
        """Extrait l'URL de l'image"""
        img = soup.select_one('#landingImage, #imgBlkFront')
        if img:
            return img.get('src') or img.get('data-old-hires')
        return None
    
    def _extract_asin(self, url: str) -> Optional[str]:
        """Extrait l'ASIN depuis l'URL"""
        match = re.search(r'/dp/([A-Z0-9]{10})', url)
        if match:
            return match.group(1)
        return None
    
    def _extract_rating(self, soup: BeautifulSoup) -> Optional[float]:
        """Extrait la note produit"""
        rating = soup.select_one('.a-icon-star .a-icon-alt')
        if rating:
            rating_text = rating.get_text()
            match = re.search(r'(\d+[.,]\d+)', rating_text)
            if match:
                return float(match.group(1).replace(',', '.'))
        return None
    
    def _extract_reviews_count(self, soup: BeautifulSoup) -> Optional[int]:
        """Extrait le nombre d'avis"""
        reviews = soup.select_one('#acrCustomerReviewText')
        if reviews:
            text = reviews.get_text()
            match = re.search(r'(\d+)', text.replace(' ', ''))
            if match:
                return int(match.group(1))
        return None


class CdiscountScraper(BaseScraper):
    """Scraper pour Cdiscount"""
    
    async def scrape(self, url: str) -> Dict:
        """Scrape un produit Cdiscount"""
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, 'lxml')
            
            data = {
                'title': self._extract_title(soup),
                'price': self._extract_price(soup),
                'is_available': self._check_availability(soup),
                'image_url': self._extract_image(soup),
            }
            
            return data
            
        except Exception as e:
            return {'error': str(e), 'success': False}
    
    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        title = soup.select_one('h1[itemprop="name"]')
        return title.get_text().strip() if title else None
    
    def _extract_price(self, soup: BeautifulSoup) -> Optional[float]:
        price = soup.select_one('.fpPrice')
        if price:
            return self.extract_price(price.get_text())
        return None
    
    def _check_availability(self, soup: BeautifulSoup) -> bool:
        availability = soup.select_one('.fpStockAvailable')
        return availability is not None
    
    def _extract_image(self, soup: BeautifulSoup) -> Optional[str]:
        img = soup.select_one('.jsMainImg')
        return img.get('src') if img else None


class FnacScraper(BaseScraper):
    """Scraper pour Fnac"""
    
    async def scrape(self, url: str) -> Dict:
        """Scrape un produit Fnac"""
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, 'lxml')
            
            data = {
                'title': self._extract_title(soup),
                'price': self._extract_price(soup),
                'is_available': self._check_availability(soup),
                'image_url': self._extract_image(soup),
            }
            
            return data
            
        except Exception as e:
            return {'error': str(e), 'success': False}
    
    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        title = soup.select_one('h1.f-productHeader-Title')
        return title.get_text().strip() if title else None
    
    def _extract_price(self, soup: BeautifulSoup) -> Optional[float]:
        price = soup.select_one('.f-priceBox-price')
        if price:
            return self.extract_price(price.get_text())
        return None
    
    def _check_availability(self, soup: BeautifulSoup) -> bool:
        # Fnac a différents statuts de stock
        stock = soup.select_one('.f-buyBox-availability')
        if stock:
            text = stock.get_text().lower()
            return 'disponible' in text or 'stock' in text
        return False
    
    def _extract_image(self, soup: BeautifulSoup) -> Optional[str]:
        img = soup.select_one('.f-productVisuals-mainImage img')
        return img.get('src') if img else None


# Factory pour obtenir le bon scraper
class ScraperFactory:
    """Factory pour obtenir le scraper approprié selon l'URL"""
    
    @staticmethod
    def get_scraper(url: str) -> BaseScraper:
        """Retourne le scraper approprié selon l'URL"""
        url_lower = url.lower()
        
        if 'amazon' in url_lower:
            return AmazonScraper()
        elif 'cdiscount' in url_lower:
            return CdiscountScraper()
        elif 'fnac' in url_lower:
            return FnacScraper()
        else:
            # Scraper générique pour les sites non supportés
            return BaseScraper()
    
    @staticmethod
    def get_site_name(url: str) -> str:
        """Extrait le nom du site depuis l'URL"""
        url_lower = url.lower()
        
        if 'amazon' in url_lower:
            return 'Amazon'
        elif 'cdiscount' in url_lower:
            return 'Cdiscount'
        elif 'fnac' in url_lower:
            return 'Fnac'
        else:
            # Extrait le domaine
            match = re.search(r'https?://(?:www\.)?([^/]+)', url)
            return match.group(1) if match else 'Unknown'

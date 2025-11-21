from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# Create database engine
engine = create_engine(
    settings.DATABASE_URL.replace('postgresql+asyncpg', 'postgresql'),
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    echo=settings.DEBUG
)

# Create session factory
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Base class for models
Base = declarative_base()


def get_db():
    """Dependency to get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_timescaledb():
    """Initialize TimescaleDB hypertables"""
    if not settings.TIMESCALE_ENABLED:
        return
    
    with engine.connect() as conn:
        # Enable TimescaleDB extension
        try:
            conn.execute("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;")
            conn.commit()
        except Exception as e:
            print(f"TimescaleDB extension error: {e}")
        
        # Convert price_history to hypertable
        try:
            conn.execute(
                """
                SELECT create_hypertable(
                    'price_history',
                    'timestamp',
                    if_not_exists => TRUE
                );
                """
            )
            conn.commit()
            print("✅ TimescaleDB hypertable created for price_history")
        except Exception as e:
            print(f"Hypertable creation error: {e}")
        
        # Convert competitor_prices to hypertable
        try:
            conn.execute(
                """
                SELECT create_hypertable(
                    'competitor_prices',
                    'timestamp',
                    if_not_exists => TRUE
                );
                """
            )
            conn.commit()
            print("✅ TimescaleDB hypertable created for competitor_prices")
        except Exception as e:
            print(f"Hypertable creation error: {e}")
        
        # Create continuous aggregates for better performance
        try:
            conn.execute(
                """
                CREATE MATERIALIZED VIEW IF NOT EXISTS price_daily_avg
                WITH (timescaledb.continuous) AS
                SELECT
                    product_id,
                    time_bucket('1 day', timestamp) AS bucket,
                    AVG(price) as avg_price,
                    MIN(price) as min_price,
                    MAX(price) as max_price,
                    COUNT(*) as samples
                FROM price_history
                GROUP BY product_id, bucket
                WITH NO DATA;
                """
            )
            conn.commit()
            print("✅ Continuous aggregate created for daily averages")
        except Exception as e:
            print(f"Continuous aggregate error: {e}")

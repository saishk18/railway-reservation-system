import os

# Database Configuration
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'database': os.getenv('DB_NAME', 'railway_db'),
    'user': os.getenv('DB_USER', 'saishkotharkar'),
    'password': os.getenv('DB_PASSWORD', ''),
    'port': int(os.getenv('DB_PORT', 5432))
}

# Flask Configuration
SECRET_KEY = os.getenv('SECRET_KEY', 'railway-secret-key-2024')

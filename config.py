import os

# ==================== 基础配置 ====================
APP_NAME = "智能停车场管理系统"
WINDOW_WIDTH = 1200
WINDOW_HEIGHT = 800

# ==================== 路径配置 ====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
RECORDS_DIR = os.path.join(DATA_DIR, "records")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
MODEL_PATH = os.path.join(BASE_DIR, "models", "best_cnn_model.pth")

# ==================== 数据库配置 ====================
DB_CONFIG = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'port': int(os.environ.get('DB_PORT', '3306')),
    'user': os.environ.get('DB_USER', 'root'),
    'password': os.environ.get('DB_PASSWORD', ''),
    'database': os.environ.get('DB_NAME', 'db_parking'),
    'charset': 'utf8mb4'
}

# ==================== 计费配置 ====================
HOURLY_RATE = 5.0  # 每小时费率 (元)
FREE_MINUTES = 15  # 免费时长 (分钟)
CHARGE_UNIT_MINUTES = 30  # 计费单位(分钟)
BILLING_MODE = "per_minute"
DAILY_CAP = 30.0

# ==================== 摄像头配置 ====================
DEFAULT_CAMERA_ID = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480

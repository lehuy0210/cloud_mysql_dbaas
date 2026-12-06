"""
Entry point khởi chạy ứng dụng Cloud MySQL DBaaS Portal.
Tuân thủ: CF-04 (Đọc cổng và host từ cấu hình), AR-01.
"""

from app import create_app
from app.config import Config

app = create_app()

if __name__ == "__main__":
    app.run(
        host=Config.APP_HOST,
        port=Config.APP_PORT,
        debug=(Config.FLASK_ENV == "development"),
    )
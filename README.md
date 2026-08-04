# Car Parking System - Backend

## Chạy dự án local

Chế độ local hiện tại chạy giao diện trên máy tính, còn backend kết nối các dịch vụ AWS đã cấu hình trong `.env.aws.local` như RDS PostgreSQL và S3.

### Yêu cầu trước khi chạy

- Docker Desktop đang hoạt động.
- Node.js và npm đã được cài đặt.
- AWS CLI đã đăng nhập bằng profile `car-parking-deployer`.
- File `.env.aws.local` và `frontend/.env.local` đã được cấu hình. Không chia sẻ hoặc commit nội dung bí mật trong `.env.aws.local`.

### Terminal 1 - Chạy backend

Tại thư mục gốc `D:\Car-Parking`, lần đầu chạy hoặc sau khi sửa source backend:

```powershell
cd D:\Car-Parking
docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml up -d --build api
```

Những lần chạy sau, nếu source backend không thay đổi:

```powershell
cd D:\Car-Parking
docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml up -d api
```

Kiểm tra trạng thái backend:

```powershell
docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml ps
```

### Terminal 2 - Chạy frontend

```powershell
cd D:\Car-Parking\frontend
npm install
npm run dev
```

`npm install` chỉ cần chạy lần đầu hoặc khi `package.json` thay đổi. Khi terminal hiển thị `Ready`, mở:

- Giao diện: http://localhost:3000
- Admin: http://localhost:3000/admin
- User: http://localhost:3000/user
- Backend API: http://localhost:8001
- Swagger API: http://localhost:8001/docs

### Dừng dự án

Dừng frontend bằng `Ctrl + C` trong Terminal 2. Sau đó dừng backend:

```powershell
cd D:\Car-Parking
docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml down
```

Lệnh `down` không xóa dữ liệu RDS hoặc ảnh trên S3.

### Tài khoản demo

- Admin: `admin@workshop.local` / `AdminWorkshop2026!`
- User: `driver@workshop.local` / `UserWorkshop2026!`

This is the backend service for the Smart Car Parking System. It provides RESTful APIs for user authentication, parking slot management, booking, vehicle detection via AI, and more.

## Features

- User authentication (registration, login, JWT-based access control)
- Role-based access control (USER, ADMIN)
- Parking lot and slot management
- Booking system for parking slots
- Vehicle entry/exit check-in using AI-powered license plate recognition
- QR code generation for booking confirmations
- AI-based vehicle type detection (car, motorcycle, bus, truck) using YOLOv8
- PostgreSQL database with SQLAlchemy ORM and Alembic for migrations
- RESTful API with automatic Swagger/OpenAPI documentation

## Technology Stack

- **Framework**: FastAPI
- **Language**: Python 3.10+ (tested with 3.10.18)
- **Database**: PostgreSQL
- **ORM**: SQLAlchemy with Alembic for migrations
- **Authentication**: JWT (python-jose), bcrypt (passlib)
- **AI/Computer Vision**: 
  - YOLOv8 (ultralytics) for vehicle detection
  - PaddleOCR for local license plate recognition
  - AWS Rekognition Custom Labels for cloud-based, service-driven license plate recognition if configured
- **Others**: 
  - Pydantic for data validation
  - Python-Multipart for file uploads
  - Python-Dotenv for environment management
  - QRCode library for QR generation

## Getting Started

### Prerequisites

- Python 3.10 or higher
- PostgreSQL server running
- (Optional) Docker and Docker Compose (if using the provided docker-compose.yml in the project root)

### Installation

1. Clone the repository (if you haven't already)
2. Navigate to the backend directory:
   ```bash
   cd /path/to/Car_parking_v2/backend
   ```
3. Create a virtual environment (recommended):
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   *(Note: If requirements.txt doesn't exist, you can generate it from the imports or use the one provided in the parent directory.)*

### Environment Variables

Create a `.env` file in the backend directory based on the example below (or copy from `.env.example` if available):

```env
# Database
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/smart_parking"

# Security
SECRET_KEY="your-super-secret-key-here-change-in-production"
ALGORITHM="HS256"
ACCESS_TOKEN_EXPIRE_MINUTES=60

# AI Backend
AI_BACKEND="aws"                # Set to "aws" to enable AWS Rekognition Custom Labels or "local" to use the built-in PaddleOCR flow
AWS_REGION="us-east-1"
AWS_REKOGNITION_CUSTOM_LABELS_MODEL_ARN="arn:aws:rekognition:us-east-1:123456789012:project/license-plate-project/version/license-plate-version/1234567890123"
AWS_REKOGNITION_MIN_CONFIDENCE=70.0
```

### Running Migrations

The project uses Alembic for database migrations. To apply migrations:

```bash
alembic upgrade head
```

To create a new migration after modifying models:
```bash
alembic revision --autogenerate -m "description_of_change"
alembic upgrade head
```

### Running the Server

Start the FastAPI server with Uvicorn:

```bash
uvicorn app.main:app --reload
```

The server will be available at `http://localhost:8000`.

### API Documentation

Once the server is running, visit:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Project Structure

```
backend/
├── app/
│   ├── api/           # API route definitions (routers)
│   ├── ai/            # AI modules (vehicle detection, license plate recognition)
│   ├── config/        # Configuration settings
│   ├── database/      # Database setup and session management
│   ├── models/        # SQLAlchemy database models
│   ├── repositories/  # Data access layer
│   ├── schemas/       # Pydantic models for request/validation
│   ├── services/      # Business logic
│   └── main.py        # FastAPI application entry point
├── migration/         # Alembic migration scripts
├── requirements.txt   # Python dependencies
└── README.md          # This file
```

## License

This project is proprietary. Please check the root directory for any license information.

## Contact

For questions or support, please refer to the project documentation or contact the maintainers.

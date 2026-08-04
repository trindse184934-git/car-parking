Bấm tạo 3 terminal cho từng folder ( góc trên có chữ terminal , bâm vao tạo 3 cai roi vao lan lượt từng terminal gõ cac lệnh)

# Terminal 1 — Backend kết nối AWS RDS và S3
cd D:\Car-Parking

aws sts get-caller-identity --profile car-parking-deployer

docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml up -d --build api 

docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml exec api alembic upgrade head

docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml ps

docker compose --env-file .env.aws.local -f docker-compose.yml -f docker-compose.aws.yml exec -e SEED_ADMIN_PASSWORD=AdminWorkshop2026! -e SEED_USER_PASSWORD=UserWorkshop2026! api python scripts/seed_workshop.py


Terminal 2 — Frontend
cd D:\Car-Parking\frontend
npm install
npm run dev


cd D:\Car-Parking\infra
npm install
python -m pip install -r requirements.txt
npm run synth
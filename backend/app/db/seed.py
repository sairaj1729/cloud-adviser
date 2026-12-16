import asyncio
import logging
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings
from app.core.security import get_password_hash
from app.rule_engine.registry import RuleRegistry

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("db_seed")

async def seed_database_instance(db):
    logger.info("Seeding database collections from the latest synthetic dataset...")

    now = datetime.now(timezone.utc)

    # 1. Seed Users
    demo_user = {
        "email": "jordan@acme.io",
        "password_hash": get_password_hash("password123"),
        "name": "Jordan Davis",
        "created_at": now,
        "updated_at": now
    }
    admin_user = {
        "email": "achal@acme.io",
        "password_hash": get_password_hash("achal"),
        "name": "Achal",
        "created_at": now,
        "updated_at": now
    }

    await db.users.update_one(
        {"email": demo_user["email"]},
        {"$set": demo_user},
        upsert=True
    )
    await db.users.update_one(
        {"email": admin_user["email"]},
        {"$set": admin_user},
        upsert=True
    )

    user_doc = await db.users.find_one({"email": "jordan@acme.io"})
    user_id = str(user_doc["_id"])
    logger.info(f"Seeded users. Demo User ID: {user_id}")

    # 2. Seed Rules into Registry
    await RuleRegistry.seed_rules(db)
    logger.info("Seeded default rules into Rule Registry.")

    # 3. Ingest & normalize latest multi-cloud synthetic data (AWS, Azure, GCP)
    from app.services.dataset_service import DatasetService
    await DatasetService.set_active_dataset_id(db, user_id, "retail_2900")
    summary = await DatasetService.ensure_dataset_seeded(db, "retail_2900", user_id)
    logger.info(
        f"Seeded latest multi-cloud dataset: {summary.get('resources_count', 0)} resources, "
        f"{summary.get('findings_count', 0)} findings."
    )

    logger.info("Database seeding completed successfully!")

if __name__ == "__main__":
    async def main():
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        db = client[settings.MONGODB_DATABASE]
        await seed_database_instance(db)
        client.close()
    asyncio.run(main())

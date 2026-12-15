import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings
from app.core.security import get_password_hash
from app.rule_engine.engine import RuleEngine
from app.rule_engine.registry import RuleRegistry

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("db_seed")

async def seed_database_instance(db):
    logger.info("Seeding database collections from synthetic data/data.json...")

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

    # 2. Seed Cloud Accounts
    accounts = [
        {
            "user_id": user_id,
            "provider": "aws",
            "display_name": "Production AWS Account",
            "status": "connected",
            "account_identifier": "412907386215",
            "region": "us-east-1",
            "credential_type": "assume_role",
            "provider_config": {
                "role_arn": "arn:aws:iam::412907386215:role/CloudAdvisorReadOnly",
                "external_id": "ca-ext-9988"
            },
            "last_verified_at": now,
            "created_at": now,
            "updated_at": now
        },
        {
            "user_id": user_id,
            "provider": "azure",
            "display_name": "Analytics Azure Subscription",
            "status": "connected",
            "account_identifier": "e2d4fb8a-81d4-487a-931a-11735b292cfe",
            "region": "westeurope",
            "credential_type": "client_secret",
            "provider_config": {
                "azure_tenant_id": "fbb80e19-01a7-4f1f-8319-f8cac7947548",
                "azure_client_id": "23ad0e53-21e0-4753-984e-e5993b118691"
            },
            "last_verified_at": now,
            "created_at": now,
            "updated_at": now
        },
        {
            "user_id": user_id,
            "provider": "gcp",
            "display_name": "Data Platform GCP Project",
            "status": "connected",
            "account_identifier": "acme-data-prod",
            "region": "us-central1",
            "credential_type": "service_account",
            "provider_config": {
                "gcp_project_id": "acme-data-prod"
            },
            "last_verified_at": now,
            "created_at": now,
            "updated_at": now
        }
    ]

    account_ids = {}
    for acc in accounts:
        res = await db.cloud_accounts.update_one(
            {"user_id": user_id, "provider": acc["provider"], "account_identifier": acc["account_identifier"]},
            {"$set": acc},
            upsert=True
        )
        saved = await db.cloud_accounts.find_one({
            "user_id": user_id,
            "provider": acc["provider"],
            "account_identifier": acc["account_identifier"]
        })
        account_ids[acc["provider"]] = str(saved["_id"])

    logger.info(f"Seeded cloud accounts: {list(account_ids.keys())}")

    # 3. Seed Rules into Registry
    await RuleRegistry.seed_rules(db)
    logger.info("Seeded default rules into Rule Registry.")

    # 4. Ingest & normalize updated multi-cloud synthetic data (AWS, Azure, GCP)
    from app.services.dataset_service import DatasetService
    await DatasetService.set_active_dataset_id(db, user_id, "retail_2900")
    summary = await DatasetService.ensure_dataset_seeded(db, "retail_2900", user_id)
    logger.info(
        f"Seeded updated multi-cloud dataset: {summary.get('resources_count', 0)} resources, "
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

import os
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from app.rule_engine.engine import RuleEngine
from app.providers.synthetic_loader import load_synthetic_provider_snapshot
from app.normalization.pipeline import ingest_and_normalize_snapshot

logger = logging.getLogger(__name__)

DATASET_REGISTRY = {
    "retail_2900": {
        "id": "retail_2900",
        "name": "Multi-Cloud Environment",
        "domain": "Cloud Operations",
        "description": "300 Multi-Cloud Resources across AWS, Azure, and GCP (365-day spiky daily cost & usage)",
        "file": "updated",
        "item_count": 300,
        "icon": "Store"
    },
    "banking_75": {
        "id": "banking_75",
        "name": "Enterprise Banking",
        "domain": "Banking & Payments",
        "description": "75 Banking Resources across AWS, Azure, and GCP (PCI-DSS / Core Banking)",
        "file": "banking",
        "item_count": 75,
        "icon": "Landmark"
    }
}

class DatasetService:

    @classmethod
    def get_registered_datasets(cls) -> List[Dict[str, Any]]:
        return list(DATASET_REGISTRY.values())

    @classmethod
    async def get_active_dataset_id(cls, db: AsyncIOMotorDatabase, user_id: str) -> str:
        """Fetches active dataset preference from MongoDB, defaults to retail_2900."""
        record = await db.active_datasets.find_one({"user_id": user_id})
        if record and record.get("dataset_id") in DATASET_REGISTRY:
            return record["dataset_id"]
        return "retail_2900"

    @classmethod
    async def set_active_dataset_id(cls, db: AsyncIOMotorDatabase, user_id: str, dataset_id: str) -> None:
        if dataset_id not in DATASET_REGISTRY:
            raise ValueError(f"Unknown dataset_id: {dataset_id}")
        await db.active_datasets.update_one(
            {"user_id": user_id},
            {"$set": {"dataset_id": dataset_id, "updated_at": datetime.now(timezone.utc)}},
            upsert=True
        )

    @classmethod
    async def list_datasets_with_status(cls, db: AsyncIOMotorDatabase, user_id: str) -> List[Dict[str, Any]]:
        active_id = await cls.get_active_dataset_id(db, user_id)
        result = []
        for ds_id, ds in DATASET_REGISTRY.items():
            loaded_count = await db.resources.count_documents({"dataset_id": ds_id})
            findings_count = await db.findings.count_documents({"dataset_id": ds_id})
            result.append({
                **ds,
                "is_active": (ds_id == active_id),
                "loaded_resources": loaded_count,
                "generated_findings": findings_count
            })
        return result

    @classmethod
    async def ensure_dataset_seeded(cls, db: AsyncIOMotorDatabase, dataset_id: str, user_id: str) -> Dict[str, Any]:
        """
        Ensures that the given dataset is populated into db.resources and that
        the RuleEngine has evaluated rules and populated db.findings.
        """
        if dataset_id not in DATASET_REGISTRY:
            dataset_id = "retail_2900"

        spec = DATASET_REGISTRY[dataset_id]
        now = datetime.now(timezone.utc)

        # 1. Check if resources are already seeded in MongoDB
        existing_res_count = await db.resources.count_documents({"dataset_id": dataset_id})
        if existing_res_count == 0:
            logger.info(f"Seeding dataset '{dataset_id}' from synthetic data/updated/* via Bronze->Silver pipeline...")

            providers = ["aws", "azure", "gcp"]
            acc_ids: Dict[str, str] = {}
            acc_identifiers = {
                "aws": "synthetic-aws-account",
                "azure": "synthetic-sub",
                "gcp": "synthetic-project",
            }
            regions = {
                "aws": "ap-south-1",
                "azure": "centralindia",
                "gcp": "asia-south1",
            }

            for prov in providers:
                acc_doc = await db.cloud_accounts.find_one({"user_id": user_id, "provider": prov})
                if not acc_doc:
                    new_acc = {
                        "user_id": user_id,
                        "provider": prov,
                        "display_name": f"{spec['name']} ({prov.upper()})",
                        "status": "connected",
                        "account_identifier": acc_identifiers[prov],
                        "region": regions[prov],
                        "credential_type": "synthetic_dataset",
                        "is_synthetic": True,
                        "provider_config": {"synthetic": True},
                        "last_verified_at": now,
                        "created_at": now,
                        "updated_at": now,
                    }
                    res = await db.cloud_accounts.insert_one(new_acc)
                    acc_ids[prov] = str(res.inserted_id)
                else:
                    acc_ids[prov] = str(acc_doc["_id"])

                raw_payload = load_synthetic_provider_snapshot(prov, dataset_id=dataset_id)
                await ingest_and_normalize_snapshot(
                    db=db,
                    payload=raw_payload,
                    user_id=user_id,
                    cloud_account_id=acc_ids[prov],
                    account_id=acc_identifiers[prov],
                    dataset_id=dataset_id,
                )

            # Tag normalized resources & daily telemetry with dataset_id
            await db.resources.update_many(
                {"user_id": user_id, "dataset_id": {"$exists": False}},
                {"$set": {"dataset_id": dataset_id}},
            )
            await db.daily_telemetry.update_many(
                {"user_id": user_id, "dataset_id": {"$exists": False}},
                {"$set": {"dataset_id": dataset_id}},
            )

            total_res = await db.resources.count_documents({"dataset_id": dataset_id})
            logger.info(f"Normalized {total_res} resources for dataset '{dataset_id}'.")

        # 2. Check if findings are already generated in db.findings
        existing_findings_count = await db.findings.count_documents({"dataset_id": dataset_id})
        if existing_findings_count == 0:
            logger.info(f"Evaluating Rule Engine for dataset '{dataset_id}'...")
            engine = RuleEngine(db)
            await engine.evaluate_all_for_user(user_id, dataset_id=dataset_id)
            findings_created = await db.findings.count_documents({"dataset_id": dataset_id})
            logger.info(f"Rule Engine generated {findings_created} findings for dataset '{dataset_id}'.")

        return {
            "dataset_id": dataset_id,
            "status": "ready",
            "name": spec["name"],
            "domain": spec["domain"],
            "resources_count": await db.resources.count_documents({"dataset_id": dataset_id}),
            "findings_count": await db.findings.count_documents({"dataset_id": dataset_id})
        }

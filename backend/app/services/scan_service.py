import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId

from app.providers.factory import ProviderFactory
from app.normalization.resource import ResourceNormalizer
from app.normalization.metrics import MetricsNormalizer
from app.normalization.cost import CostNormalizer
from app.normalization.pipeline import ingest_and_normalize_snapshot
from app.rule_engine.engine import RuleEngine
from app.rule_engine.registry import RuleRegistry
from app.schemas.account import ScanSummarySchema

logger = logging.getLogger(__name__)

class ScanService:

    @staticmethod
    async def execute_scan(
        db: AsyncIOMotorDatabase,
        user_id: str,
        cloud_account_id: str,
        full_sync: bool = False,
    ) -> ScanSummarySchema:
        # 1. Fetch Cloud Account
        try:
            account = await db.cloud_accounts.find_one({
                "_id": ObjectId(cloud_account_id),
                "user_id": user_id
            })
        except Exception:
            account = await db.cloud_accounts.find_one({
                "_id": cloud_account_id,
                "user_id": user_id
            })

        if not account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cloud account not found or access denied."
            )

        # 2. Get Connector & Verify
        connector = ProviderFactory.get_connector(account)
        verified = await connector.verify_connection()

        # Determine incremental daily sync window (latest synced date - 3 days)
        start_date: Optional[str] = None
        end_date: Optional[str] = None
        if not full_sync:
            latest_doc = await db.daily_telemetry.find_one(
                {"user_id": user_id, "provider": account["provider"].lower()},
                sort=[("date", -1)],
            )
            if latest_doc and latest_doc.get("date"):
                try:
                    latest_dt = datetime.strptime(latest_doc["date"][:10], "%Y-%m-%d").date()
                    start_date = (latest_dt - timedelta(days=3)).isoformat()
                except Exception:
                    start_date = None

        normalized_count = 0
        used_bulk_pipeline = False

        # 3. Prefer bulk Bronze -> Silver pipeline
        try:
            raw_snapshot = await connector.fetch_raw_snapshot(start_date=start_date, end_date=end_date)
            used_bulk_pipeline = True
            if not verified and not raw_snapshot.get("resource_inventory"):
                await db.cloud_accounts.update_one(
                    {"_id": account["_id"]},
                    {"$set": {"status": "error", "updated_at": datetime.utcnow()}}
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cloud account verification failed. Check credentials, role ARN, or API permissions."
                )

            await db.cloud_accounts.update_one(
                {"_id": account["_id"]},
                {"$set": {"status": "connected", "last_verified_at": datetime.utcnow(), "updated_at": datetime.utcnow()}}
            )

            ingest_stats = await ingest_and_normalize_snapshot(
                db=db,
                payload=raw_snapshot,
                user_id=user_id,
                cloud_account_id=str(account["_id"]),
                account_id=account.get("account_identifier", ""),
            )
            normalized_count = ingest_stats.get("resources_normalized", 0)
        except NotImplementedError:
            used_bulk_pipeline = False
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Bulk snapshot ingestion failed for {account.get('provider')}: {e}")
            raise

        # Legacy per-resource fallback for custom test mocks
        if not used_bulk_pipeline:
            try:
                raw_resources = await connector.get_resources()
            except Exception as e:
                logger.error(f"Error fetching resources from connector: {e}")
                raw_resources = []

            if not verified and not raw_resources:
                await db.cloud_accounts.update_one(
                    {"_id": account["_id"]},
                    {"$set": {"status": "error", "updated_at": datetime.utcnow()}}
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cloud account verification failed. Check credentials, role ARN, or API permissions."
                )

            await db.cloud_accounts.update_one(
                {"_id": account["_id"]},
                {"$set": {"status": "connected", "last_verified_at": datetime.utcnow(), "updated_at": datetime.utcnow()}}
            )

            for raw_res in raw_resources:
                res_id = raw_res.get("resource_id")
                if not res_id:
                    continue

                try:
                    raw_metrics = await connector.get_metrics(res_id)
                except Exception as e:
                    logger.warning(f"Failed to fetch metrics for {res_id}: {e}")
                    raw_metrics = {}

                try:
                    raw_cost = await connector.get_costs(res_id)
                except Exception as e:
                    logger.warning(f"Failed to fetch cost for {res_id}: {e}")
                    raw_cost = {}

                norm_metrics = MetricsNormalizer.normalize_metrics(raw_metrics)
                norm_cost = CostNormalizer.normalize_cost(raw_cost)

                normalized_doc = ResourceNormalizer.normalize_resource(
                    raw_resource=raw_res,
                    user_id=user_id,
                    cloud_account_id=str(account["_id"]),
                    provider=account["provider"],
                    account_id=account["account_identifier"],
                    metrics=norm_metrics,
                    cost=norm_cost
                )

                await db.resources.update_one(
                    {
                        "user_id": user_id,
                        "provider": normalized_doc["provider"],
                        "resource_id": normalized_doc["resource_id"]
                    },
                    {"$set": normalized_doc},
                    upsert=True
                )
                normalized_count += 1

        if hasattr(connector, "close") and callable(connector.close):
            connector.close()

        # 4. Seed Rules if empty & Run Rule Engine
        await RuleRegistry.seed_rules(db)
        rule_engine = RuleEngine(db)
        scan_results = await rule_engine.evaluate_account(user_id, str(account["_id"]))

        return ScanSummarySchema(
            status="completed",
            resources_scanned=normalized_count,
            rules_evaluated=scan_results.get("rules_evaluated", 0),
            findings_created=scan_results.get("findings_created", 0),
            findings_stored=scan_results.get("findings_stored", scan_results.get("findings_created", 0)),
            rule_matches_detected=scan_results.get("rule_matches_detected", 0),
            estimated_monthly_savings=scan_results.get("estimated_monthly_savings", 0.0)
        )

    @staticmethod
    async def sync_all_connected_accounts(db: AsyncIOMotorDatabase, full_sync: bool = False) -> int:
        """Daily sync helper: runs incremental scan across all connected cloud accounts."""
        accounts = await db.cloud_accounts.find({"status": "connected"}).to_list(length=None)
        synced = 0
        for acc in accounts:
            try:
                await ScanService.execute_scan(
                    db=db,
                    user_id=acc["user_id"],
                    cloud_account_id=str(acc["_id"]),
                    full_sync=full_sync,
                )
                synced += 1
            except Exception as e:
                logger.warning(f"Scheduled sync failed for account {acc.get('_id')}: {e}")
        return synced

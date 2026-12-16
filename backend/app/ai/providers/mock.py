import logging
from typing import Dict, Any, Optional

from app.ai.providers.base import BaseLLMProvider

logger = logging.getLogger(__name__)

class MockLLMProvider(BaseLLMProvider):
    """
    Mock LLM Provider for local development, automated testing, and offline modes.
    Returns deterministic, high-quality FinOps recommendations without making network calls.
    """
    def __init__(self, model_name: str = "mock-finops-v1", api_key: Optional[str] = None, base_url: Optional[str] = None):
        super().__init__(model_name=model_name, api_key=api_key, base_url=base_url)

    @property
    def provider_name(self) -> str:
        return "mock"

    async def generate_json(self, prompt: str, system_instruction: Optional[str] = None) -> Dict[str, Any]:
        prompt_lower = prompt.lower()
        
        # Determine recommendation based on keywords in context
        if "stop" in prompt_lower or "idle" in prompt_lower or "ec2-002" in prompt_lower or "vm-002" in prompt_lower:
            return {
                "action": "STOP",
                "target_sku": None,
                "estimated_monthly_savings": 120.0,
                "estimated_savings_percentage": 100.0,
                "risk_level": "LOW",
                "justification": "This server had no CPU or disk activity during the review period. Stopping it can lower running costs without deleting its data.",
                "remediation_steps": [
                    "Confirm with the owner that no scheduled task still needs it",
                    "Back up its attached disks",
                    "Stop it in the cloud console"
                ],
                "remediation_command": "aws ec2 stop-instances --instance-ids ${RESOURCE_ID}"
            }
        elif "ebs-001" in prompt_lower or "unattached" in prompt_lower or "disk-001" in prompt_lower:
            return {
                "action": "TERMINATE",
                "target_sku": None,
                "estimated_monthly_savings": 45.0,
                "estimated_savings_percentage": 100.0,
                "risk_level": "LOW",
                "justification": "This disk has not been connected to a server for over 14 days, but it still costs money.",
                "remediation_steps": [
                    "Check that you do not need this disk to restore data",
                    "Back up the disk before removing it",
                    "Remove the disk"
                ],
                "remediation_command": "aws ec2 delete-volume --volume-id ${RESOURCE_ID}"
            }
        elif "storage" in prompt_lower or "low-i/o" in prompt_lower or "ebs-002" in prompt_lower:
            return {
                "action": "STORAGE_DOWNGRADE",
                "target_sku": "gp3",
                "estimated_monthly_savings": 35.0,
                "estimated_savings_percentage": 30.0,
                "risk_level": "LOW",
                "justification": "Disk read and write activity is far below what the current storage type can handle. Switching to gp3 may lower the cost while keeping typical performance.",
                "remediation_steps": [
                    "Check the highest disk activity from the last 30 days",
                    "Switch to gp3 (3,000 read/write operations per second; 125 MB/s data speed)",
                    "Check disk performance for 48 hours after the change"
                ],
                "remediation_command": "aws ec2 modify-volume --volume-id ${RESOURCE_ID} --volume-type gp3"
            }
        else:
            # Default: Rightsizing compute or database
            return {
                "action": "RIGHTSIZE",
                "target_sku": "t4g.xlarge",
                "estimated_monthly_savings": 75.0,
                "estimated_savings_percentage": 45.0,
                "risk_level": "LOW",
                "justification": "CPU use averages below 20%, and memory use is low. A smaller, newer size could save 45% and still meet demand.",
                "remediation_steps": [
                    "Choose a quiet time to restart the server",
                    "Update the server size in your cloud configuration or in the cloud console",
                    "After resizing, make sure your application works normally and check its usage"
                ],
                "remediation_command": "aws ec2 modify-instance-attribute --instance-id ${RESOURCE_ID} --instance-type t4g.xlarge"
            }


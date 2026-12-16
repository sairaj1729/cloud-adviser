from app.services.analytics_service import (
    format_user_friendly_explanation,
    format_user_friendly_rule_name,
)


def test_rds_recommendation_copy_uses_plain_language():
    assert format_user_friendly_explanation(
        "Flags a running RDS database instance with low average CPU utilization below 35%."
    ) == "This RDS database averages below 35% CPU use."
    assert format_user_friendly_explanation(
        "Flags an RDS database generating active recurring monthly spend."
    ) == "This RDS database has an ongoing monthly cost."


def test_rds_rule_names_are_easier_to_scan():
    assert format_user_friendly_rule_name("Underutilized RDS Database") == "Low CPU use on RDS"
    assert format_user_friendly_rule_name("High-Cost RDS Database") == "Ongoing RDS cost"
    assert format_user_friendly_rule_name("AWS-EC2-001") == "AWS-EC2-001"

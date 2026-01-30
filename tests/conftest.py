"""
Test configuration and fixtures.
"""

import pytest
from datetime import date
from decimal import Decimal

from app.schemas.application import (
    GarageApplicationSchema,
    ApplicantSchema,
    DriverSchema,
    LocationSchema,
    UnderwritingSchema,
    OperationBreakdown,
    SalesOperationsSchema,
    ServiceOperationsSchema,
    InsuranceHistorySchema,
    RiskFactorsSchema,
    CoverageSchema,
)


@pytest.fixture
def valid_application() -> GarageApplicationSchema:
    """Create a valid complete application for testing"""
    return GarageApplicationSchema(
        applicant=ApplicantSchema(
            policy_period_from=date(2026, 2, 1),
            policy_period_to=date(2027, 2, 1),
            business_trade_name="ABC Motors LLC",
            business_entity_type="LLC",
            mailing_address="123 Main Street",
            city="Austin",
            county="Travis",
            state="TX",
            zip_code="78701",
            phone="512-555-1234",
            years_in_operation=5,
            years_experience=10,
            description_of_ops="Used car sales and basic auto repair services",
        ),
        underwriting=UnderwritingSchema(
            gross_receipts_sales=Decimal("500000"),
            gross_receipts_service=Decimal("200000"),
            operations_breakdown=[
                OperationBreakdown(type="private_passenger", repair_pct=Decimal(30), sales_pct=Decimal(70)),
            ],
        ),
        drivers=[
            DriverSchema(
                location_number=1,
                name="John Smith",
                date_of_birth=date(1980, 5, 15),
                driver_license_number="DL12345678",
                license_state="TX",
                has_cdl=False,
                auto_use_code="B",
                status_code=1,
            ),
        ],
        locations=[
            LocationSchema(
                location_number=1,
                address="123 Main Street, Austin, TX 78701",
                zip_code="78701",
                security_type="FENCE_AND_GATE",
            ),
        ],
        insurance_history=InsuranceHistorySchema(
            is_new_venture=False,
            no_prior_insurance=False,
            prior_carriers=[{"name": "Prior Insurance Co", "policy_year": 2025}],
            no_known_losses=True,
        ),
        risk_factors=RiskFactorsSchema(
            has_related_businesses=False,
            leases_plates=False,
            parks_on_street=False,
        ),
        sales_operations=SalesOperationsSchema(
            not_applicable=False,
            has_dealer_license=True,
            license_states=["TX"],
            retail_pct=Decimal(80),
            wholesale_pct=Decimal(15),
            broker_pct=Decimal(5),
            auto_plates=3,
            annual_sales=50,
            verifies_license=True,
            allows_extended_test_drives=False,
        ),
        service_operations=ServiceOperationsSchema(
            not_applicable=False,
            service_breakdown={
                "mechanical_repair": Decimal(60),
                "oil_change": Decimal(25),
                "tires": Decimal(15),
            },
        ),
        coverage=CoverageSchema(
            liability_per_accident=Decimal("1000000"),
            liability_aggregate=Decimal("2000000"),
        ),
    )


@pytest.fixture
def minimal_application() -> GarageApplicationSchema:
    """Create a minimal application with missing required fields"""
    return GarageApplicationSchema(
        applicant=ApplicantSchema(),
        drivers=[],
        locations=[],
    )


@pytest.fixture
def red_flag_application() -> GarageApplicationSchema:
    """Create an application with red flags"""
    return GarageApplicationSchema(
        applicant=ApplicantSchema(
            policy_period_from=date(2026, 2, 1),
            policy_period_to=date(2027, 2, 1),
            business_trade_name="XYZ Cars",  # Missing LLC suffix
            business_entity_type="LLC",
            mailing_address="456 Oak Ave",
            city="Houston",
            state="TX",
            zip_code="77001",
            phone="713-555-5678",
            years_in_operation=5,
            years_experience=5,
            description_of_ops="Car sales",
        ),
        drivers=[
            DriverSchema(
                name="Jane Doe",
                license_state="CA",  # Out of state - TX business
            ),
        ],
        locations=[
            LocationSchema(
                location_number=1,
                address="456 Oak Ave",
                security_type="NONE",
            ),
        ],
        risk_factors=RiskFactorsSchema(
            leases_plates=True,  # CRITICAL RED FLAG
            parks_on_street=True,  # WARNING
        ),
        sales_operations=SalesOperationsSchema(
            has_dealer_license=True,
            auto_plates=10,  # High ratio for 1 driver
            annual_sales=10,  # Hobbyist
            verifies_license=False,  # WARNING
            allows_extended_test_drives=True,  # CRITICAL RED FLAG
        ),
    )

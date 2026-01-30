"""
Field Mapper - Maps extracted PDF data to application schema.

Contains mappings for all form fields and transformation logic.
"""

import re
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from decimal import Decimal

logger = logging.getLogger(__name__)


class FieldMapper:
    """
    Maps extracted PDF data to the application schema.
    
    Handles:
    - Field name normalization
    - Data type conversion
    - Checkbox/boolean interpretation
    - Date parsing
    """
    
    # Form field name to schema path mapping (for descriptive field names)
    # This includes both original field names AND LlamaParse parsed field names
    FIELD_MAPPINGS: Dict[str, str] = {
        # Applicant Information - standard names
        "named_insured": "applicant.business_trade_name",
        "business_name": "applicant.business_trade_name",
        "business_trade_name": "applicant.business_trade_name",
        "trade_name": "applicant.business_trade_name",
        "dba": "applicant.business_trade_name",
        
        "address": "applicant.mailing_address",
        "mailing_address": "applicant.mailing_address",
        "street_address": "applicant.mailing_address",
        
        "city": "applicant.city",
        "county": "applicant.county",
        "state": "applicant.state",
        "zip": "applicant.zip_code",
        "zip_code": "applicant.zip_code",
        
        "phone": "applicant.phone",
        "telephone": "applicant.phone",
        "phone_number": "applicant.phone",
        
        "website": "applicant.website",
        "web_site": "applicant.website",
        "url": "applicant.website",
        
        "years_in_operation": "applicant.years_in_operation",
        "yrs_operation": "applicant.years_in_operation",
        
        "years_experience": "applicant.years_experience",
        "yrs_experience": "applicant.years_experience",
        "prior_experience": "applicant.years_experience",
        
        "description_of_operations": "applicant.description_of_ops",
        "describe_operations": "applicant.description_of_ops",
        "description_of_ops": "applicant.description_of_ops",
        
        # LlamaParse parsed field names (from _parse_llamaparse_to_fields)
        "inspection_contact": "applicant.inspection_contact",
        "policy_period_from": "applicant.policy_period_from",
        "policy_period_to": "applicant.policy_period_to",
        "gross_receipts_sales": "underwriting.gross_receipts_sales",
        "gross_receipts_service": "underwriting.gross_receipts_service",
        "entity_type": "applicant.business_entity_type",
        
        # Policy Period
        "policy_from": "applicant.policy_period_from",
        "policy_start": "applicant.policy_period_from",
        "effective_date": "applicant.policy_period_from",
        "from": "applicant.policy_period_from",
        
        "policy_to": "applicant.policy_period_to",
        "policy_end": "applicant.policy_period_to",
        "expiration_date": "applicant.policy_period_to",
        "to": "applicant.policy_period_to",
        
        # Entity Type checkboxes
        "individual": "applicant.business_entity_type",
        "partnership": "applicant.business_entity_type",
        "corporation": "applicant.business_entity_type",
        "llc": "applicant.business_entity_type",
        "other": "applicant.business_entity_type",
        
        # Underwriting
        "gross_receipts_sales": "underwriting.gross_receipts_sales",
        "gross_sales": "underwriting.gross_receipts_sales",
        
        "gross_receipts_service": "underwriting.gross_receipts_service",
        "gross_service": "underwriting.gross_receipts_service",
        
        # Sales Operations
        "dealer_license": "sales_operations.has_dealer_license",
        "annual_sales": "sales_operations.annual_sales",
        "number_of_sales": "sales_operations.annual_sales",
        
        "auto_plates": "sales_operations.auto_plates",
        "motorcycle_plates": "sales_operations.motorcycle_plates",
        "boat_plates": "sales_operations.boat_plates",
        "trailer_plates": "sales_operations.trailer_plates",
        
        "retail_pct": "sales_operations.retail_pct",
        "wholesale_pct": "sales_operations.wholesale_pct",
        "broker_pct": "sales_operations.broker_pct",
        
        # Coverage
        "liability_limit": "coverage.liability_per_accident",
        "liability_per_accident": "coverage.liability_per_accident",
        "garagekeepers_limit": "coverage.garagekeepers",
    }
    
    # Anvil PDF Schema - Semantic field IDs from Anvil API
    # These are clean, human-readable field identifiers
    ANVIL_FIELD_MAPPINGS: Dict[str, str] = {
        # Page 0 - Applicant Information
        "policyPeriodStartDate": "applicant.policy_period_from",
        "policyPeriodEndDate": "applicant.policy_period_to",
        "businessTradeName": "applicant.business_trade_name",
        "businessMailingAddress": "applicant.mailing_address",  # Composite field
        "state": "applicant.state",
        "phone": "applicant.phone",
        "inspectionContactPersonAndPhone": "applicant.inspection_contact",
        "yearsBusinessInOperation": "applicant.years_in_operation",
        "yearsOfExperienceInField": "applicant.years_experience",
        "priorExperienceAndSpecializedTraining": "applicant.experience_explanation",
        "descriptionOfOperations": "applicant.description_of_ops",
        "businessEntityType": "applicant.business_entity_type",
        "businessEntityOtherDescription": "applicant.business_entity_type_other",
        "websiteAddress": "applicant.website",
        "websiteAddress1": "applicant.website",  # Duplicate on page 5
        
        # Page 0 - Gross Receipts
        "totalGrossReceiptsDealerSales": "underwriting.gross_receipts_sales",
        "totalGrossReceiptsServiceRepairs": "underwriting.gross_receipts_service",
        
        # Page 0 - Operations Breakdown (percentages)
        "privatePassengerAutosRepairPercent": "operations_breakdown.private_passenger_repair_pct",
        "privatePassengerAutosSalesPercent": "operations_breakdown.private_passenger_sales_pct",
        "antiqueClassicAutosRepairPercent": "operations_breakdown.antique_classic_repair_pct",
        "antiqueClassicAutosSalesPercent": "operations_breakdown.antique_classic_sales_pct",
        "commercialVehiclesRepairPercent": "operations_breakdown.commercial_repair_pct",
        "commercialVehiclesSalesPercent": "operations_breakdown.commercial_sales_pct",
        "motorcycleAndOffRoadVehiclesRepairPercent": "operations_breakdown.motorcycle_repair_pct",
        "motorcycleAndOffRoadVehiclesSalesPercent": "operations_breakdown.motorcycle_sales_pct",
        "rVsRepairPercent": "operations_breakdown.rv_repair_pct",
        "rVsSalesPercent": "operations_breakdown.rv_sales_pct",
        "boatsRepairPercent": "operations_breakdown.boats_repair_pct",
        "boatsSalesPercent": "operations_breakdown.boats_sales_pct",
        "totalRepairPercent": "operations_breakdown.total_repair_pct",
        "totalSalesPercent": "operations_breakdown.total_sales_pct",
        
        # Page 1 - Driver Schedule (handled specially - see DRIVER_ANVIL_FIELDS)
        "allDriversValidLicense": "drivers_info.all_valid_licenses",
        "driverLicenseExplanation": "drivers_info.license_explanation",
        "useContractOrOccasionalDrivers": "drivers_info.uses_contract_drivers",
        "totalContractOrOccasionalDriversAnnually": "drivers_info.contract_drivers_annually",
        "totalTripsMadeAnnually": "drivers_info.total_trips_annually",
        "otherStatusDescription": "drivers_info.other_status_description",
        
        # Page 2 - Household Members & Drivers
        "allHouseholdMembersDisclosed": "drivers_info.all_household_disclosed",
        "allDriversListed": "drivers_info.all_drivers_listed",
        "undisclosedHouseholdMembersAndDriversDetails": "drivers_info.undisclosed_details",
        
        # Page 2 - Garage Locations
        "garageOperationLocation1": "location1_address",
        "garageOperationLocation2": "location2_address",
        "garageOperationLocation3": "location3_address",
        "garageOperationLocation4": "location4_address",
        "location1MobileOnly": "location1_mobile_only",
        "location2MobileOnly": "location2_mobile_only",
        "location3MobileOnly": "location3_mobile_only",
        "location4MobileOnly": "location4_mobile_only",
        
        # Page 2 - Insurance History
        "currentCarrierName": "insurance_history.current_carrier",
        "currentCarrierPolicyYear": "insurance_history.current_policy_year",
        "currentCarrierPremium": "insurance_history.current_premium",
        "priorCarrier1Name": "insurance_history.prior_carrier_1",
        "priorCarrier1PolicyYear": "insurance_history.prior_carrier_1_year",
        "priorCarrier1Premium": "insurance_history.prior_carrier_1_premium",
        "priorCarrier2Name": "insurance_history.prior_carrier_2",
        "priorCarrier2PolicyYear": "insurance_history.prior_carrier_2_year",
        "priorCarrier2Premium": "insurance_history.prior_carrier_2_premium",
        "lossHistorySelection": "insurance_history.loss_history_selection",
        "insuranceCancelledOrRefused": "insurance_history.cancelled_or_refused",
        "insuranceCancellationExplanation": "insurance_history.cancellation_explanation",
        
        # Page 2 - Loss History
        "loss1Date": "insurance_history.loss_1_date",
        "loss1Amount": "insurance_history.loss_1_amount",
        "loss1Description": "insurance_history.loss_1_description",
        "loss2Date": "insurance_history.loss_2_date",
        "loss2Amount": "insurance_history.loss_2_amount",
        "loss2Description": "insurance_history.loss_2_description",
        "loss3Date": "insurance_history.loss_3_date",
        "loss3Amount": "insurance_history.loss_3_amount",
        "loss3Description": "insurance_history.loss_3_description",
        
        # Page 3 - Other Business / Risk Factors
        "otherBusinessOwnership": "risk_factors.has_other_business",
        "otherBusinessNameAndPhysicalAddress": "risk_factors.other_business_name_address",
        "otherBusinessOperationDescription": "risk_factors.other_business_description",
        "relationshipBetweenBusinesses": "risk_factors.business_relationship",
        "sharedEmployeesBetweenBusinesses": "risk_factors.shares_employees",
        "insuranceElsewhereForOtherBusiness": "risk_factors.other_business_insured",
        "rentSpaceToAnotherBusiness": "risk_factors.rents_space",
        "natureOfRenterBusiness": "risk_factors.renter_business_nature",
        "rentersCarryOwnInsurance": "risk_factors.renters_insured",
        
        # Page 3 - Loaned Vehicles
        "vehiclesLoanedToCustomers": "risk_factors.loans_vehicles",
        "contractAgreementForLoanedVehicles": "risk_factors.loaned_vehicle_contract",
        "copyOfDriversLicenseObtained": "risk_factors.obtains_license_copy",
        "verifyCustomerHasAutoInsurance": "risk_factors.verifies_customer_insurance",
        "minimumAgeForLoanedVehicles": "risk_factors.minimum_age_loaned",
        
        # Page 3 - Premises
        "firearmsKeptOnPremises": "risk_factors.has_firearms",
        "dogsOnPremises": "risk_factors.has_dogs",
        "dogsKeptInPenAwayFromCustomers": "risk_factors.dogs_penned",
        
        # Page 3 - Towing
        "conductTowingOperations": "towing_operations.conducts_towing",
        "towForHire": "towing_operations.tow_for_hire",
        "numberOfTransporterOrRepairerPlates": "towing_operations.transporter_plates_count",
        "howTransporterOrRepairerPlatesAreUsed": "towing_operations.plates_usage",
        "transporterOrRepairerPlateNumbers": "towing_operations.plate_numbers",
        
        # Page 3 - Plates & Leasing
        "leaseRentOrLoanDealerTransporterPlates": "risk_factors.leases_plates",
        "leaseOrRentVehicles": "risk_factors.leases_vehicles",
        "leasingOrRentalOperationsCoveredElsewhere": "risk_factors.leasing_covered_elsewhere",
        "leasingOrRentalInsuranceCarrierPolicyNumberAndDates": "risk_factors.leasing_insurance_details",
        
        # Page 3 - Location Security (handled specially for locations array)
        "location1LotSecurityNone": "location1_security_none",
        "location1LotSecurityFenceGate": "location1_security_fence",
        "location1LotSecurityPostCable": "location1_security_post",
        "location1LotSecurityInBuilding": "location1_security_building",
        "location1LotSecurityOther": "location1_security_other",
        "location1LotSecurityOtherDescription": "location1_security_other_desc",
        
        "location2LotSecurityNone": "location2_security_none",
        "location2LotSecurityFenceGate": "location2_security_fence",
        "location2LotSecurityPostCable": "location2_security_post",
        "location2LotSecurityInBuilding": "location2_security_building",
        "location2LotSecurityOther": "location2_security_other",
        "location2LotSecurityOtherDescription": "location2_security_other_desc",
        
        # Page 3 - Key Security
        "keyCabinetInOfficeDuringBusinessHours": "key_security.cabinet_business_hours",
        "keyCabinetInOfficeWhenLotOrShopIsClosed": "key_security.cabinet_closed",
        "inOnVehicleDuringBusinessHours": "key_security.in_vehicle_business_hours",
        "inOnVehicleWhenLotOrShopIsClosed": "key_security.in_vehicle_closed",
        "vehicleMountedLockboxDuringBusinessHours": "key_security.lockbox_business_hours",
        "vehicleMountedLockboxWhenLotOrShopIsClosed": "key_security.lockbox_closed",
        "takenHomeDuringBusinessHours": "key_security.taken_home_business_hours",
        "takenHomeWhenLotOrShopIsClosed": "key_security.taken_home_closed",
        "keysRemovedFromVehicleMountedLockbox": "key_security.keys_removed_from_lockbox",
        
        # Page 4 - Sales Operations Questions
        "question21ParkCustomerVehiclesOnStreet": "risk_factors.parks_on_street",
        "question22StoreDisplayAutosAtDifferentLocation": "risk_factors.stores_at_different_location",
        "question22DetailsOfWhereAndHowOften": "risk_factors.different_location_details",
        "question23AOwnedVehicleRacingExhibitionExposure": "risk_factors.racing_exposure",
        "question23AVehicleTitledToNamedInsured": "risk_factors.racing_vehicle_titled",
        "question23BSponsorRacingRelatedActivities": "risk_factors.sponsors_racing",
        "question24HaveDealersLicense": "sales_operations.has_dealer_license",
        "question24LicensedStates": "sales_operations.licensed_states",
        "question25RetailPercentage": "sales_operations.retail_pct",
        "question25WholesalePercentage": "sales_operations.wholesale_pct",
        "question25BrokerPercentage": "sales_operations.broker_pct",
        "question26ImportOrExportVehicles": "sales_operations.imports_exports",
        "question26ImportExportDescription": "sales_operations.import_export_description",
        "question27OperateAnAuction": "sales_operations.operates_auction",
        "question28PlatesIssuedAutos": "sales_operations.auto_plates",
        "question28PlatesIssuedMotorcycles": "sales_operations.motorcycle_plates",
        "question28PlatesIssuedBoats": "sales_operations.boat_plates",
        "question28PlatesIssuedTrailers": "sales_operations.trailer_plates",
        "question30NewlyAcquiredAutosDrivenOver300RoadMiles": "sales_operations.drives_over_300_miles",
        "question31DeliverVehiclesToCustomersAfterSale": "sales_operations.delivers_after_sale",
        
        # Page 5 - Sales & Test Drive Policies
        "vehiclesSoldPerYear": "sales_operations.annual_sales",
        "percentageSoldSightUnseen": "sales_operations.sight_unseen_pct",
        "vehiclesSoldOnConsignmentPerYear": "sales_operations.consignment_sales",
        "sellSalvageOrTotalLoss": "sales_operations.sells_salvage",
        "repairSalvageBeforeSale": "sales_operations.repairs_salvage",
        "offerBuyHerePayHere": "sales_operations.buy_here_pay_here",
        "transferTitleAsLienholder": "sales_operations.title_as_lienholder",
        "repossessVehicles": "sales_operations.repossesses",
        "rideAlongOnTestDrives": "sales_operations.ride_along_test_drives",
        "verifyDriversLicense": "sales_operations.verifies_license",
        "allowExtendedTestDrives": "sales_operations.allows_extended_test_drives",
        "useAutosForRideshare": "risk_factors.uses_rideshare",
        
        # Page 5 - Service Operations
        "outsourceWork": "service_operations.outsources_work",
        "certificatesOfInsuranceObtained": "service_operations.obtains_coi",
        "subcontractedWorkDetails": "service_operations.subcontract_details",
        "signsPostedForWorkArea": "service_operations.signs_posted",
        
        # Page 6 - Gasoline & LPG
        "sellGasoline": "service_operations.sells_gasoline",
        "gasolineServiceType": "service_operations.gasoline_service_type",
        "gallonsSoldAnnually": "service_operations.gallons_annually",
        "sellLpg": "service_operations.sells_lpg",
        "lpgStorageTankProtectedByCollisionBarriers": "service_operations.lpg_barriers",
        "lpgNoSmokingSignsPosted": "service_operations.lpg_no_smoking_signs",
        "lpgStorageTankDistanceFromBuildingsAndVehicles": "service_operations.lpg_distance",
        "lpgOnlyQualifiedOperatorsFillTanks": "service_operations.lpg_qualified_operators",
        
        # Page 6 - Lift Kits & Paint
        "installLiftKitsOver6Inches": "service_operations.installs_lift_kits",
        "bodyLiftsPercentage": "service_operations.body_lifts_pct",
        "suspensionLiftsPercentage": "service_operations.suspension_lifts_pct",
        "liftKitTrainingAndExperience": "service_operations.lift_kit_training",
        "haveSprayPaintBooth": "service_operations.has_paint_booth",
        "paintBoothWellVentilated": "service_operations.paint_booth_ventilated",
        
        # Page 6 - Charging & Customer Vehicles
        "provideChargingStations": "service_operations.provides_charging",
        "chargingStationLocations": "service_operations.charging_locations",
        "driveCustomersVehiclesForPickupOrDelivery": "service_operations.drives_customer_vehicles",
        "driveCustomersVehiclesTimesPerWeek": "service_operations.drives_times_per_week",
        "driveCustomersVehiclesDistanceInMiles": "service_operations.drives_distance_miles",
        
        # Page 6 - Tire Operations
        "sellInstallOrServiceRacingTires": "service_operations.racing_tires",
        "sellInstallOrServiceRecapRetreadTires": "service_operations.recap_retread_tires",
        "performTireQualityControl": "service_operations.tire_quality_control",
        "doNotSellAnyTires": "service_operations.no_tire_sales",
        "sellNewTiresOver3YearsOld": "service_operations.sells_old_new_tires",
        "newestTiresOnRearAxle": "service_operations.newest_on_rear",
        "sellUsedTiresOver4YearsOld": "service_operations.sells_old_used_tires",
        
        # Page 6-7 - Coverage Requested
        "liabilityLimitPerAccident": "coverage.liability_per_accident",
        "liabilityLimitAggregate": "coverage.liability_aggregate",
        "liabilityDeductibleAmount": "coverage.liability_deductible",
        "medicalPaymentsLimitAmount": "coverage.medical_payments",
        "medicalPaymentsCoverageType": "coverage.medical_payments_type",
        
        # Page 7 - Garagekeepers Coverage
        "garagekeepersLocation1AverageVehicles": "garagekeepers.location1_avg_vehicles",
        "garagekeepersLocation1AverageValue": "garagekeepers.location1_avg_value",
        "garagekeepersLocation1MaximumValue": "garagekeepers.location1_max_value",
        "garagekeepersLocation1TotalLotLimit": "garagekeepers.location1_total_limit",
        
        # Page 7 - Dealers Physical Damage
        "location1AverageOfVehiclesOnLot": "dealers_pd.location1_avg_vehicles",
        "location1AverageValuePerVehicle": "dealers_pd.location1_avg_value",
        "location1MaximumValuePerVehicle": "dealers_pd.location1_max_value",
        "location1TotalLotLimit": "dealers_pd.location1_total_limit",
        
        # Page 8 - Optional Coverages
        "broadFormProductsLiability": "coverage.broad_form_products",
        "broadenedCoverageGarage": "coverage.broadened_garage",
        "cyberSuite": "coverage.cyber_suite",
        "driveOtherCarCoverage": "coverage.drive_other_car",
        "errorsAndOmissionsForAutoDealers": "coverage.errors_omissions",
        "falsePretense": "coverage.false_pretense",
        "fireLegalLiability": "coverage.fire_legal",
        "waiverOfSubrogation": "coverage.waiver_subrogation",
        
        # Page 12 - Signatures
        "applicantNamedInsuredDeclaration": "signatures.applicant_declaration",
        "applicantSignatureDate": "signatures.applicant_date",
        "areYouPersonallyFamiliarWithThisApplicantsOperations": "signatures.agent_familiar",
        "didYourOfficeControlThisRiskInThePastYear": "signatures.agent_controlled_risk",
        "agentsOrBrokersNameAndAddress": "signatures.agent_name_address",
        "agentBrokerTelephoneNumber": "signatures.agent_phone",
        "agentBrokerLicenseNumber": "signatures.agent_license",
        "agentBrokerSignatureDate": "signatures.agent_date",
    }
    
    # Anvil Driver Field Mappings - Row 1 through Row 15
    DRIVER_ANVIL_FIELDS: Dict[str, str] = {
        "employeeLocationNumber": "location",
        "employeeName": "name",
        "dateOfBirth": "date_of_birth",
        "driverLicenseNumber": "license_number",
        "stateOfLicense": "license_state",
        "cdlYN": "has_cdl",
        "autoUse": "auto_use",
        "papInPlaceYN": "has_pap",
        "violationsAccidentsPastThreeYears": "violations",
        "fullOrPartTime": "employment_type",
        "status": "status",
    }
    
    # Colony Specialty GAR-APP form field mappings (generic names like Text1, Text2, etc.)
    # Based on the standard Colony Specialty Garage Application form GAR-APP121-0525
    # Keys are normalized (lowercase, no dashes/underscores/spaces)
    COLONY_FORM_MAPPINGS: Dict[str, str] = {
        # Page 1 - Applicant Information (Text1, Text2 format)
        "text1": "applicant.policy_period_from",
        "text2": "applicant.policy_period_to", 
        "text3": "applicant.business_trade_name",
        "text4": "applicant.business_entity_type_other",
        "text5": "applicant.mailing_address",
        "text6": "applicant.city",
        "text7": "applicant.county",
        "text8": "applicant.state",
        "text9": "applicant.zip_code",
        "text10": "applicant.phone",
        "text11": "applicant.website",
        "text12": "applicant.inspection_contact",
        "text13": "applicant.years_in_operation",
        "text14": "applicant.years_experience",
        "text15": "applicant.experience_explanation",
        "text16": "applicant.description_of_ops",
        "text17": "underwriting.gross_receipts_service",
        "text18": "underwriting.gross_receipts_sales",
        
        # Entity type checkboxes
        "checkbox1": "entity_individual",
        "checkbox2": "entity_partnership",
        "checkbox3": "entity_corporation",
        "checkbox4": "entity_llc",
        "checkbox5": "entity_other",
        "checkbox6": "entity_llc",
        "checkbox7": "entity_llc",
        
        # Loss history checkboxes (Text1-Text16 format forms)
        "checkbox26": "insurance_history.no_known_losses",
        "checkbox27": "insurance_history.has_losses",
        
        # Check Box format (with space) - common in some Colony forms
        "checkbox8": "insurance_history.no_known_losses",  # Varies by form
        "checkbox9": "insurance_history.has_losses",
        "checkbox10": "insurance_history.no_prior_insurance",
        "checkbox11": "insurance_history.is_new_venture",
        
        # Text/Check Box format - Insurance History (Q6, Q7)
        "checkbox164": "insurance_history.no_known_losses",  # No Known Losses checkbox
        "checkbox165": "insurance_history.is_new_venture",   # New Venture checkbox
        "checkbox166": "insurance_history.has_losses",       # Losses Reported checkbox
        "checkbox168": "insurance_history.no_prior_insurance",
        "checkbox171": "same_as_mailing_loc1",  # Location 1 same as mailing
        "checkbox173": "same_as_mailing_loc1",  # Alternate for same as mailing
        
        # Security checkboxes for Location #1 (Q18) - Text# format
        "checkbox188": "location1_security_none",
        "checkbox189": "location1_security_fence",     # Fence & Gate
        "checkbox190": "location1_security_post",      # Post & Cable
        "checkbox191": "location1_security_building",  # In Building
        "checkbox192": "location1_security_other",     # Other
        
        # Liability coverage (Text# format) - various form versions
        "text87": "coverage.liability_per_accident",
        "text88": "coverage.liability_aggregate",
        "text89": "coverage.garagekeepers_limit",
        "text90": "coverage.liability_per_accident",
        "text91": "coverage.liability_aggregate",
        "text92": "coverage.garagekeepers_limit",
        "text120": "coverage.liability_per_accident",
        "text121": "coverage.liability_aggregate",
        "text122": "coverage.medical_payments",
        "text123": "coverage.garagekeepers_limit",
        
        # Location text fields (Text# format) - handled in _extract_locations instead
        # Don't use "locations.0.address" here as it causes list index issues
        
        # GAR-APP121-0423 format (GARAPP121-0423_* naming) - normalized without dashes/underscores
        "garapp12104231": "applicant.policy_period_from",
        "garapp12104232": "applicant.policy_period_to",
        "garapp12104233": "applicant.business_trade_name",
        "garapp12104234": "applicant.mailing_address",
        "garapp12104235": "applicant.city",
        "garapp12104236": "applicant.county",
        "garapp12104237": "applicant.state",
        "garapp12104238": "applicant.zip_code",
        "garapp12104239": "applicant.phone",
        "garapp121042310": "applicant.inspection_contact",
        "garapp121042311": "applicant.years_in_operation",
        "garapp121042312": "applicant.years_experience",
        "garapp121042313": "applicant.experience_explanation",
        "garapp121042314": "applicant.description_of_ops",
        "garapp121042318": "entity_llc",  # LLC checkbox
        "garapp121042322": "underwriting.gross_receipts_sales",
        "garapp1210423238": "applicant.location_address",  # Location 1 address (stored in applicant for now)
        "garapp1210423419": "sales_operations.annual_sales",
        "garapp1210423396": "sales_operations.auto_plates",
        "garapp1210423547": "coverage.liability_per_accident",
        "garapp1210423548": "coverage.liability_aggregate",
        "garapp1210423638": "coverage.garagekeepers_limit",
        "garapp1210423988": "applicant.signature_name",
        "garapp1210423989": "applicant.signature_date",
        
        # Common variations
        "textfield1": "applicant.policy_period_from",
        "textfield2": "applicant.policy_period_to",
        "textfield3": "applicant.business_trade_name",
    }
    
    # Driver field patterns for different form versions (normalized keys)
    DRIVER_FIELD_PATTERNS: Dict[str, Dict[str, List[str]]] = {
        # Text54-63 format (0525 version)
        "text_format": {
            "name": ["text54", "text64", "text74"],
            "dob": ["text55", "text65", "text75"],
            "dl_number": ["text56", "text66", "text76"],
            "license_state": ["text57", "text67", "text77"],
            "cdl": ["text58", "text68", "text78"],
            "auto_use": ["text59", "text69", "text79"],
            "pap": ["text60", "text70", "text80"],
            "violations": ["text61", "text71", "text81"],
            "employment": ["text62", "text72", "text82"],
            "status": ["text63", "text73", "text83"],
        },
        # GARAPP121-0423_60-70 format (0423 version) - normalized without dashes/underscores
        "garapp_format": {
            "location": ["garapp121042360", "garapp121042371", "garapp121042382"],
            "name": ["garapp121042361", "garapp121042372", "garapp121042383"],
            "dob": ["garapp121042362", "garapp121042373", "garapp121042384"],
            "dl_number": ["garapp121042363", "garapp121042374", "garapp121042385"],
            "license_state": ["garapp121042364", "garapp121042375", "garapp121042386"],
            "cdl": ["garapp121042365", "garapp121042376", "garapp121042387"],
            "auto_use": ["garapp121042366", "garapp121042377", "garapp121042388"],
            "pap": ["garapp121042367", "garapp121042378", "garapp121042389"],
            "violations": ["garapp121042368", "garapp121042379", "garapp121042390"],
            "employment": ["garapp121042369", "garapp121042380", "garapp121042391"],
            "status": ["garapp121042370", "garapp121042381", "garapp121042392"],
        },
    }
    
    # Checkbox field mappings (field name -> (true_value, schema_path))
    CHECKBOX_MAPPINGS: Dict[str, tuple] = {
        "entity_individual": ("INDIVIDUAL", "applicant.business_entity_type"),
        "entity_partnership": ("PARTNERSHIP", "applicant.business_entity_type"),
        "entity_corporation": ("CORPORATION", "applicant.business_entity_type"),
        "entity_llc": ("LLC", "applicant.business_entity_type"),
        "entity_other": ("OTHER", "applicant.business_entity_type"),
        
        "new_venture_yes": (True, "insurance_history.is_new_venture"),
        "new_venture_no": (False, "insurance_history.is_new_venture"),
        
        "no_prior_insurance": (True, "insurance_history.no_prior_insurance"),
        "no_known_losses": (True, "insurance_history.no_known_losses"),
        
        # Colony form checkbox mappings for loss history
        "checkbox26": (True, "insurance_history.no_known_losses"),  # No Known Losses checkbox
        "checkbox27": (True, "insurance_history.has_losses"),  # Losses Reported checkbox
        "check box26": (True, "insurance_history.no_known_losses"),
        "check box27": (True, "insurance_history.has_losses"),
        
        # Text/Check Box format - Insurance History (Q6, Q7)
        "checkbox164": (True, "insurance_history.no_known_losses"),  # No Known Losses
        "checkbox165": (True, "insurance_history.is_new_venture"),   # New Venture
        "checkbox166": (True, "insurance_history.has_losses"),       # Losses Reported
        "checkbox168": (True, "insurance_history.no_prior_insurance"),
        "checkbox180": (True, "insurance_history.no_known_losses"),  # Alternate
        "checkbox181": (True, "insurance_history.no_known_losses"),  # Alternate
        
        # Security checkboxes - Location #1 (Q18) - Note: These are handled in extractor._extract_locations
        # "checkbox188": ("None", "locations.0.security_type_none"),
        # "checkbox189": ("Fence & Gate", "locations.0.security_type_fence"),
        # "checkbox190": ("Post & Cable", "locations.0.security_type_post"),
        # "checkbox191": ("In Building", "locations.0.security_type_building"),
        # "checkbox192": ("Other", "locations.0.security_type_other"),
        
        "related_businesses_yes": (True, "risk_factors.has_related_businesses"),
        "related_businesses_no": (False, "risk_factors.has_related_businesses"),
        
        "loans_plates_yes": (True, "risk_factors.leases_plates"),
        "loans_plates_no": (False, "risk_factors.leases_plates"),
        
        "street_parking_yes": (True, "risk_factors.parks_on_street"),
        "street_parking_no": (False, "risk_factors.parks_on_street"),
        
        "extended_test_drives_yes": (True, "sales_operations.allows_extended_test_drives"),
        "extended_test_drives_no": (False, "sales_operations.allows_extended_test_drives"),
        
        "verifies_license_yes": (True, "sales_operations.verifies_license"),
        "verifies_license_no": (False, "sales_operations.verifies_license"),
    }
    
    # Text patterns for extracting data
    TEXT_PATTERNS: Dict[str, str] = {
        "business_name": r"(?:Named Insured|Business Name|Trade Name)[:\s]*([A-Za-z0-9\s\.,&-]+?)(?:\n|$)",
        "address": r"(?:Address|Mailing Address)[:\s]*([A-Za-z0-9\s\.,#-]+?)(?:\n|City)",
        "city": r"City[:\s]*([A-Za-z\s]+?)(?:\n|State|County)",
        "state": r"State[:\s]*([A-Z]{2})",
        "zip": r"(?:Zip|ZIP)[:\s]*(\d{5}(?:-\d{4})?)",
        "phone": r"(?:Phone|Tel)[:\s]*([\d\(\)\-\s]+)",
        "years_in_business": r"(?:Years in (?:Business|Operation))[:\s]*(\d+)",
        "years_experience": r"(?:Years (?:of )?Experience)[:\s]*(\d+)",
        "annual_sales": r"(?:Annual|Yearly)\s+(?:Sales|# ?Sold)[:\s]*(\d+)",
        "gross_receipts": r"(?:Gross Receipts)[:\s]*\$?([\d,]+)",
    }
    
    def map_to_schema(
        self,
        raw_text: str,
        form_fields: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Map extracted data to the application schema.
        
        Args:
            raw_text: Raw text extracted from PDF
            form_fields: Structured form field data
            
        Returns:
            Dict with schema-structured data
        """
        result = {
            "applicant": {},
            "underwriting": {},
            "insurance_history": {},
            "risk_factors": {},
            "sales_operations": {},
            "service_operations": {},
            "coverage": {},
            "locations": [],
            "drivers": [],
            "operations_breakdown": {},
            "garagekeepers": {},
            "dealers_pd": {},
            "towing_operations": {},
            "key_security": {},
            "drivers_info": {},
            "signatures": {},
        }
        
        # Track entity type for checkbox handling
        entity_type_found = False
        
        # Temporary storage for driver data from Anvil fields
        driver_rows: Dict[int, Dict[str, Any]] = {}
        
        # Temporary storage for location data from Anvil fields
        location_data: Dict[int, Dict[str, Any]] = {}
        
        # Process form fields first (higher confidence)
        for field_name, field_data in form_fields.items():
            normalized_name = self._normalize_field_name(field_name)
            value = field_data.get("value") if isinstance(field_data, dict) else field_data
            
            # Skip empty values
            if not value or str(value).strip() == "":
                continue
            
            # Debug: log key field mappings
            if normalized_name in ['text3', 'text5', 'text6', 'text8', 'text9']:
                logger.info(f"Processing key field: '{field_name}' -> normalized: '{normalized_name}' = '{value}'")
            
            # Check Anvil field mappings first (semantic field names)
            if field_name in self.ANVIL_FIELD_MAPPINGS:
                schema_path = self.ANVIL_FIELD_MAPPINGS[field_name]
                converted = self._convert_value(value, schema_path)
                self._set_nested_value(result, schema_path, converted)
                logger.debug(f"Anvil mapped: {field_name} -> {schema_path} = '{converted}'")
                continue
            
            # Check for Anvil driver row fields (e.g., employeeNameRow1, dateOfBirthRow5)
            driver_match = self._match_driver_field(field_name)
            if driver_match:
                row_num, field_type = driver_match
                if row_num not in driver_rows:
                    driver_rows[row_num] = {}
                driver_rows[row_num][field_type] = value
                continue
            
            # Check for Anvil location fields
            location_match = self._match_location_field(field_name)
            if location_match:
                loc_num, field_type, loc_value = location_match
                if loc_num not in location_data:
                    location_data[loc_num] = {}
                if loc_value is not None:
                    location_data[loc_num][field_type] = loc_value
                else:
                    location_data[loc_num][field_type] = value
                continue
            
            # Check Colony form mappings (generic names like Text1, Text3)
            if normalized_name in self.COLONY_FORM_MAPPINGS:
                schema_path = self.COLONY_FORM_MAPPINGS[normalized_name]
                
                # Handle entity type checkboxes specially
                if schema_path.startswith("entity_"):
                    if str(value).lower() in ['yes', 'true', 'x', '1', 'on'] and not entity_type_found:
                        entity_type = schema_path.replace("entity_", "").upper()
                        self._set_nested_value(result, "applicant.business_entity_type", entity_type)
                        entity_type_found = True
                else:
                    converted = self._convert_value(value, schema_path)
                    self._set_nested_value(result, schema_path, converted)
                    # Debug key fields
                    if 'business_trade_name' in schema_path or 'mailing_address' in schema_path:
                        logger.info(f"Mapped {normalized_name} -> {schema_path} = '{converted}'")
            
            # Check direct mappings (descriptive field names)
            elif normalized_name in self.FIELD_MAPPINGS:
                schema_path = self.FIELD_MAPPINGS[normalized_name]
                self._set_nested_value(result, schema_path, self._convert_value(value, schema_path))
            
            # Check checkbox mappings
            elif normalized_name in self.CHECKBOX_MAPPINGS:
                mapped_value, schema_path = self.CHECKBOX_MAPPINGS[normalized_name]
                if value and str(value).lower() in ['yes', 'true', 'x', '1', 'on']:
                    self._set_nested_value(result, schema_path, mapped_value)
        
        # Process collected driver rows into drivers array
        if driver_rows:
            result["drivers"] = self._process_driver_rows(driver_rows)
            logger.info(f"Processed {len(result['drivers'])} drivers from Anvil fields")
        
        # Process collected location data into locations array
        if location_data:
            result["locations"] = self._process_location_data(location_data)
            logger.info(f"Processed {len(result['locations'])} locations from Anvil fields")
        
        # Post-process state field (convert full name to abbreviation)
        state = result.get("applicant", {}).get("state")
        if state and len(state) > 2:
            result["applicant"]["state"] = self._convert_state_to_abbr(state)
        
        # Extract from raw text for missing fields
        self._extract_from_text(result, raw_text)
        
        # Debug: log final applicant data
        logger.info(f"Final applicant data: {result.get('applicant', {})}")
        
        return result
    
    def _match_driver_field(self, field_name: str) -> Optional[tuple]:
        """
        Match Anvil driver row fields (e.g., employeeNameRow1, dateOfBirthRow5).
        Returns (row_number, field_type) or None.
        """
        for anvil_prefix, schema_field in self.DRIVER_ANVIL_FIELDS.items():
            # Match pattern like "employeeNameRow1" or "dateOfBirthRow15"
            pattern = rf'^{anvil_prefix}Row(\d+)$'
            match = re.match(pattern, field_name)
            if match:
                row_num = int(match.group(1))
                return (row_num, schema_field)
        return None
    
    def _match_location_field(self, field_name: str) -> Optional[tuple]:
        """
        Match Anvil location fields and extract location number.
        Returns (location_number, field_type, value_override) or None.
        """
        # Location address fields
        addr_match = re.match(r'^garageOperationLocation(\d+)$', field_name)
        if addr_match:
            return (int(addr_match.group(1)), 'address', None)
        
        # Mobile only checkboxes
        mobile_match = re.match(r'^location(\d+)MobileOnly$', field_name)
        if mobile_match:
            return (int(mobile_match.group(1)), 'is_mobile_only', True)
        
        # Security checkboxes
        security_patterns = [
            (r'^location(\d+)LotSecurityNone$', 'security_none', 'None'),
            (r'^location(\d+)LotSecurityFenceGate$', 'security_fence', 'Fence & Gate'),
            (r'^location(\d+)LotSecurityPostCable$', 'security_post', 'Post & Cable'),
            (r'^location(\d+)LotSecurityInBuilding$', 'security_building', 'In Building'),
            (r'^location(\d+)LotSecurityOther$', 'security_other', 'Other'),
            (r'^location(\d+)LotSecurityOtherDescription$', 'security_other_desc', None),
        ]
        
        for pattern, field_type, value_override in security_patterns:
            match = re.match(pattern, field_name)
            if match:
                return (int(match.group(1)), field_type, value_override)
        
        return None
    
    def _process_driver_rows(self, driver_rows: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Process collected driver row data into proper driver objects."""
        drivers = []
        
        for row_num in sorted(driver_rows.keys()):
            row_data = driver_rows[row_num]
            
            # Skip rows without a name (empty rows)
            if not row_data.get('name') or not str(row_data['name']).strip():
                continue
            
            driver = {
                'name': str(row_data.get('name', '')).strip(),
                'date_of_birth': self._parse_date(row_data.get('date_of_birth')),
                'license_number': str(row_data.get('license_number', '')).strip() or None,
                'license_state': str(row_data.get('license_state', '')).strip() or None,
                'has_cdl': self._parse_boolean(row_data.get('has_cdl')),
                'auto_use': str(row_data.get('auto_use', '')).strip() or None,
                'has_pap': self._parse_boolean(row_data.get('has_pap')),
                'violations': str(row_data.get('violations', '')).strip() or None,
                'employment_type': str(row_data.get('employment_type', '')).strip() or None,
                'status': str(row_data.get('status', '')).strip() or None,
                'location': str(row_data.get('location', '')).strip() or None,
            }
            
            drivers.append(driver)
        
        return drivers
    
    def _process_location_data(self, location_data: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Process collected location data into proper location objects."""
        locations = []
        
        for loc_num in sorted(location_data.keys()):
            loc_info = location_data[loc_num]
            
            # Skip locations without an address
            address = loc_info.get('address')
            if not address or not str(address).strip():
                continue
            
            # Determine security type from checkboxes
            security_type = None
            security_other = None
            
            for sec_field, sec_value in [
                ('security_none', 'None'),
                ('security_fence', 'Fence & Gate'),
                ('security_post', 'Post & Cable'),
                ('security_building', 'In Building'),
                ('security_other', 'Other'),
            ]:
                if loc_info.get(sec_field):
                    security_type = sec_value
                    break
            
            if loc_info.get('security_other_desc'):
                security_other = str(loc_info['security_other_desc']).strip()
            
            location = {
                'address': str(address).strip(),
                'is_mobile_only': loc_info.get('is_mobile_only', False),
                'security_type': security_type,
                'security_other': security_other,
            }
            
            locations.append(location)
        
        return locations
    
    def _convert_state_to_abbr(self, state_name: str) -> str:
        """Convert full state name to 2-letter abbreviation"""
        state_map = {
            "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
            "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
            "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
            "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
            "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
            "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
            "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
            "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
            "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
            "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
            "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
            "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
            "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC",
        }
        
        cleaned = state_name.lower().strip()
        if cleaned in state_map:
            return state_map[cleaned]
        
        # If already an abbreviation or unknown, return as-is (uppercase)
        return state_name.upper()[:2] if len(state_name) >= 2 else state_name
    
    def _normalize_field_name(self, name: str) -> str:
        """Normalize field name for matching"""
        # Remove prefixes like "topmostSubform[0].Page1[0]."
        if '.' in name:
            name = name.split('.')[-1]
        
        # Remove bracket indices
        name = re.sub(r'\[\d+\]', '', name)
        
        # Convert to lowercase and remove all special chars (dashes, underscores, spaces)
        # This makes GARAPP121-0423_1 become garapp12104231
        name = name.lower().replace('-', '').replace('_', '').replace(' ', '')
        
        return name
    
    def _set_nested_value(
        self,
        obj: Dict,
        path: str,
        value: Any,
    ) -> None:
        """Set value at nested path in dict"""
        parts = path.split('.')
        current = obj
        
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        
        current[parts[-1]] = value
    
    def _convert_value(self, value: Any, schema_path: str) -> Any:
        """Convert value to appropriate type based on schema path"""
        if value is None or value == "":
            return None
        
        # Date fields
        if any(x in schema_path for x in ['date', 'period_from', 'period_to', 'dob']):
            return self._parse_date(value)
        
        # Numeric fields
        if any(x in schema_path for x in ['years', 'count', 'plates', 'sales', 'receipts', 'limit']):
            return self._parse_number(value)
        
        # Percentage fields
        if 'pct' in schema_path:
            return self._parse_percentage(value)
        
        # Boolean fields
        if any(x in schema_path for x in ['has_', 'is_', 'no_', 'loans', 'parks', 'allows', 'verifies']):
            return self._parse_boolean(value)
        
        # Default: return as string
        return str(value).strip() if value else None
    
    def _parse_date(self, value: str) -> Optional[str]:
        """Parse date value to ISO format"""
        if not value:
            return None
        
        value = str(value).strip()
        
        # Try common formats
        formats = [
            "%m/%d/%Y", "%m/%d/%y",
            "%Y-%m-%d",
            "%d-%m-%Y", "%d-%m-%y",
            "%m-%d-%Y", "%m-%d-%y",
            "%B %d, %Y",
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(value, fmt)
                return dt.date().isoformat()
            except ValueError:
                continue
        
        return None
    
    def _parse_number(self, value: Any) -> Optional[int]:
        """Parse numeric value"""
        if value is None:
            return None
        
        try:
            # Remove commas, $, etc.
            cleaned = re.sub(r'[^\d.-]', '', str(value))
            if '.' in cleaned:
                return int(float(cleaned))
            return int(cleaned) if cleaned else None
        except (ValueError, TypeError):
            return None
    
    def _parse_percentage(self, value: Any) -> Optional[Decimal]:
        """Parse percentage value"""
        if value is None:
            return None
        
        try:
            cleaned = re.sub(r'[^\d.]', '', str(value))
            return Decimal(cleaned) if cleaned else None
        except:
            return None
    
    def _parse_boolean(self, value: Any) -> Optional[bool]:
        """Parse boolean value"""
        if value is None:
            return None
        
        str_value = str(value).lower().strip()
        
        if str_value in ['yes', 'y', 'true', '1', 'x', 'on', 'checked']:
            return True
        elif str_value in ['no', 'n', 'false', '0', '', 'off', 'unchecked']:
            return False
        
        return None
    
    def _extract_from_text(
        self,
        result: Dict[str, Any],
        text: str,
    ) -> None:
        """Extract values from raw text using patterns"""
        # First, try to extract from markdown tables (LlamaParse output)
        self._extract_from_markdown(result, text)
        
        # Then try regex patterns for any missing fields
        for field_key, pattern in self.TEXT_PATTERNS.items():
            # Skip if already populated
            schema_path = self.FIELD_MAPPINGS.get(field_key)
            if schema_path:
                existing = self._get_nested_value(result, schema_path)
                if existing is not None:
                    continue
            
            # Try to extract from text
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).strip()
                if schema_path:
                    self._set_nested_value(
                        result,
                        schema_path,
                        self._convert_value(value, schema_path),
                    )
    
    def _extract_from_markdown(self, result: Dict[str, Any], text: str) -> None:
        """Extract values from LlamaParse markdown table format"""
        # Pattern for markdown table rows: | Key | Value |
        table_patterns = {
            r'\|\s*Business\s*(?:Trade\s*)?Name\s*\|\s*([^|]+)\|': "applicant.business_trade_name",
            r'\|\s*Trade\s*Name\s*\|\s*([^|]+)\|': "applicant.business_trade_name",
            r'\|\s*Mailing\s*Address\s*\|\s*([^|]+)\|': "applicant.mailing_address",
            r'\|\s*City\s*\|\s*([^|]+)\|': "applicant.city",
            r'\|\s*County\s*\|\s*([^|]+)\|': "applicant.county",
            r'\|\s*State\s*\|\s*([^|]+)\|': "applicant.state",
            r'\|\s*Zip\s*Code\s*\|\s*([^|]+)\|': "applicant.zip_code",
            r'\|\s*Phone\s*\|\s*([^|]+)\|': "applicant.phone",
            r'\|\s*Inspection\s*Contact[^|]*\|\s*([^|]+)\|': "applicant.inspection_contact",
            r'\|\s*Years\s*(?:of\s*)?Experience[^|]*\|\s*([^|]+)\|': "applicant.years_experience",
            r'\|\s*Years\s*(?:this\s*)?business[^|]*operation[^|]*\|\s*([^|]+)\|': "applicant.years_in_operation",
        }
        
        for pattern, schema_path in table_patterns.items():
            # Skip if already populated
            existing = self._get_nested_value(result, schema_path)
            if existing is not None and existing != "":
                continue
            
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).strip()
                # Clean up markdown artifacts
                value = value.replace('_', '').replace('\\', '').strip()
                if value and value not in ['%', '-', '']:
                    self._set_nested_value(
                        result,
                        schema_path,
                        self._convert_value(value, schema_path),
                    )
        
        # Extract description of operations
        desc_match = re.search(r'Description\s*of\s*Operations[:\s]*([^\n]+)', text, re.IGNORECASE)
        if desc_match:
            desc = desc_match.group(1).strip()
            if desc and not self._get_nested_value(result, "applicant.description_of_ops"):
                self._set_nested_value(result, "applicant.description_of_ops", desc)
        
        # Extract policy period
        policy_from = re.search(r'Policy\s*Period[^:]*:\s*From\s*([0-9/\-]+)', text, re.IGNORECASE)
        if policy_from:
            self._set_nested_value(result, "applicant.policy_period_from", self._parse_date(policy_from.group(1)))
        
        policy_to = re.search(r'To\s*([0-9/\-]+)', text, re.IGNORECASE)
        if policy_to:
            self._set_nested_value(result, "applicant.policy_period_to", self._parse_date(policy_to.group(1)))
        
        # Extract gross receipts
        sales_match = re.search(r'(?:Dealer|Sales)[:\s]*\$?\s*([\d,]+)', text, re.IGNORECASE)
        if sales_match:
            self._set_nested_value(result, "underwriting.gross_receipts_sales", self._parse_number(sales_match.group(1)))
        
        service_match = re.search(r'Service/Repairs[:\s]*\$?\s*([\d,]+)', text, re.IGNORECASE)
        if service_match:
            self._set_nested_value(result, "underwriting.gross_receipts_service", self._parse_number(service_match.group(1)))
    
    def _get_nested_value(self, obj: Dict, path: str) -> Any:
        """Get value at nested path"""
        parts = path.split('.')
        current = obj
        
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        
        return current

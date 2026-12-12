"""Knowledge-graph schema: node labels, relationship types and the intermediate
document model shared by parser -> extractor -> graph builder."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- node labels
class L(str, Enum):
    SPECIALTY = "Specialty"
    GUIDELINE = "Guideline"          # one ICMR STW (one PDF)
    SOURCE = "SourceDocument"        # the PDF: url, sha256, upload date
    CONDITION = "Condition"
    ICD10 = "ICD10Code"
    CARE_LEVEL = "CareLevel"         # Community / PHC / CHC / District Hospital / Tertiary
    SECTION = "Section"              # a heading block of a workflow at one care level
    STATEMENT = "Statement"          # atomic recommendation / bullet / table row (retrieval unit)
    DRUG = "Drug"
    DOSAGE = "DosageRegimen"         # drug + dose + route + frequency (+population) in one STW
    ADVERSE_EFFECT = "AdverseEffect"
    INVESTIGATION = "Investigation"
    CLINICAL_FEATURE = "ClinicalFeature"  # symptom / sign
    PROCEDURE = "Procedure"
    POPULATION = "Population"        # child, neonate, pregnant, adult, elderly ...


# Extra labels stacked on Statement nodes (Neo4j multi-label) for typed lookups
STATEMENT_KIND_LABEL = {
    "red_flags": "RedFlag",
    "referral": "ReferralCriterion",
    "drug_dosage": "DosageInstruction",
    "treatment": "TreatmentStep",
    "investigations": "DiagnosticStep",
    "clinical_features": "PresentationStep",
}


# ------------------------------------------------------------ relationship types
class R(str, Enum):
    HAS_GUIDELINE = "HAS_GUIDELINE"          # Specialty -> Guideline
    DERIVED_FROM = "DERIVED_FROM"            # Guideline -> SourceDocument
    ABOUT = "ABOUT"                          # Guideline -> Condition
    CODED_AS = "CODED_AS"                    # Condition -> ICD10Code
    ICD_PARENT = "ICD_PARENT"                # ICD10Code -> ICD10Code (G40.3 -> G40)
    HAS_SECTION = "HAS_SECTION"              # Guideline -> Section
    AT_CARE_LEVEL = "AT_CARE_LEVEL"          # Section -> CareLevel
    HAS_STATEMENT = "HAS_STATEMENT"          # Section -> Statement
    NEXT = "NEXT"                            # Statement -> Statement (workflow order)
    MENTIONS = "MENTIONS"                    # Statement -> Drug/Investigation/Feature/Procedure/Condition
    SPECIFIES = "SPECIFIES"                  # Statement -> DosageRegimen
    OF_DRUG = "OF_DRUG"                      # DosageRegimen -> Drug
    HAS_ADVERSE_EFFECT = "HAS_ADVERSE_EFFECT"  # Drug -> AdverseEffect
    APPLIES_TO = "APPLIES_TO"                # Statement/Dosage -> Population
    # condition-level summary edges (derived, carry provenance counts)
    PRESENTS_WITH = "PRESENTS_WITH"          # Condition -> ClinicalFeature
    TREATED_WITH = "TREATED_WITH"            # Condition -> Drug / Procedure
    DIAGNOSED_BY = "DIAGNOSED_BY"            # Condition -> Investigation
    RELATED_GUIDELINE = "RELATED_GUIDELINE"  # Guideline -> Guideline (cross-reference)


class SectionType(str, Enum):
    CLINICAL_FEATURES = "clinical_features"
    DIAGNOSIS = "diagnosis"
    INVESTIGATIONS = "investigations"
    TREATMENT = "treatment"
    DRUG_DOSAGE = "drug_dosage"
    RED_FLAGS = "red_flags"
    REFERRAL = "referral"
    PREVENTION = "prevention"          # counselling / advice / lifestyle
    FOLLOW_UP = "follow_up"
    EMERGENCY = "emergency"
    GENERAL = "general"


class CareLevel(str, Enum):
    COMMUNITY = "Community (ASHA/HWC)"
    PHC = "Primary Health Centre"
    CHC = "Community Health Centre"
    DH = "District Hospital"
    TERTIARY = "Tertiary / Medical College"
    ALL = "All levels"


# ------------------------------------------------------------ intermediate model
class Mention(BaseModel):
    text: str           # surface form in the source
    canonical: str      # normalised key
    type: str           # Drug | Investigation | ClinicalFeature | Procedure | Condition | Population
    start: int = -1


class Dosage(BaseModel):
    drug: str
    dose: str = ""
    route: str = ""
    frequency: str = ""
    duration: str = ""
    population: str = ""
    raw: str = ""
    adverse_effects: list[str] = Field(default_factory=list)


class Statement(BaseModel):
    id: str
    text: str
    order: int
    page: int = 0
    section_type: SectionType = SectionType.GENERAL
    care_level: CareLevel = CareLevel.ALL
    is_table_row: bool = False
    populations: list[str] = Field(default_factory=list)
    mentions: list[Mention] = Field(default_factory=list)
    dosages: list[Dosage] = Field(default_factory=list)


class Section(BaseModel):
    id: str
    heading: str
    section_type: SectionType
    care_level: CareLevel
    order: int
    statements: list[Statement] = Field(default_factory=list)


class GuidelineDoc(BaseModel):
    id: str                       # slug, e.g. "neurology-epilepsy"
    title: str
    specialty: str
    condition: str
    icd10: list[str] = Field(default_factory=list)
    source_url: str = ""
    source_sha256: str = ""
    published: Optional[str] = None   # ISO date derived from upload timestamp
    pages: int = 0
    sections: list[Section] = Field(default_factory=list)
    extraction_method: str = "rules"

    def statements(self):
        for s in self.sections:
            yield from s.statements

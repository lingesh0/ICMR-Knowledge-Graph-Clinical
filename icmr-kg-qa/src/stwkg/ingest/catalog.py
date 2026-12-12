"""STW source catalog.

Two sources of truth, merged:
1. SEED  - the individual STW PDFs listed on https://www.icmr.gov.in/standard-treatment-workflows-stws
           (snapshot Dec 2026, grouped by specialty). Guarantees reproducible builds.
2. LIVE  - `discover()` re-scrapes the listing page so newly published / updated STWs are picked up.

Bundles ("*_all.pdf", volume compilations, manuals) are excluded: they duplicate the
individual workflows and would create duplicate guidelines in the graph. This includes
"icmr_stw_ptb_eptb.pdf", a 32-page tuberculosis compilation whose filename carries no "_all" marker.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import asdict, dataclass

import httpx

from ..config import settings

BASE = "https://www.icmr.gov.in/icmrobject/uploads/STWs/"

SEED: dict[str, list[str]] = {
    "Cardiology": [
        "1768823343_cardiology_1-1.pdf", "1771492063_bradyarrthymia13_2_2.pdf", "1768823345_cardiology_1-3.pdf",
        "1768823342_cardiology_1-4.pdf", "1768823342_cardiology_1-6.pdf", "1768823342_cardiology_1-5.pdf",
        "1778941063_hypertensioninadults_final.pdf"],
    "ENT": [
        "1725952292_ent_acute_rhinosinusitis.pdf", "1725952351_ent_chronic_rhinosinusitis.pdf",
        "1725952351_ent_epistaxis.pdf", "1725952350_ent_hearing_impairment.pdf",
        "1725952350_ent_neck_space_infection.pdf", "1725952350_ent_otorrhoea.pdf",
        "1725952349_ent_pharyngitis_and_sore_throat.pdf"],
    "Nephrology": [
        "1784807239_acutekidneyinjury-updated.pdf", "1784807344_chronickidneydisease-updated.pdf",
        "1784807344_glomerulardiseases-updated.pdf", "1784807340_uti.pdf", "1784807343_hemodialysis-new2.pdf",
        "1784807341_peritonealdialysis-new1.pdf"],
    "Neurology": [
        "1725952346_neurology_acute_paralysis.pdf", "1725952345_neurology_dementia.pdf",
        "1725952345_neurology_epilepsy.pdf", "1725952344_neurology_headache.pdf",
        "1725952343_neurology_neuroinfections.pdf", "1725952342_neurology_stroke.pdf"],
    "Obstetrics & Gynaecology": [
        "1771568619_ante-natalmanagementofnormalpregnancy-7.pdf", "1768382529_updateddc.pdf",
        "1768382529_updateduterinefibroidsandpolyps.pdf", "1768382529_updatedheavymenstrualbleeding.pdf",
        "1768382528_updatedhysterectomyforbenigngynaecologicalconditions.pdf",
        "1768382528_updatedpostpartumhaemorrhage.pdf"],
    "Paediatrics": [
        "1725959608_paediatrics_acute_encephalitis_syndrome.pdf", "1725952338_paediatrics_dengue_fever.pdf",
        "1725952338_paediatrics_diarrhea.pdf", "1725952338_paediatrics_fever_in_children.pdf",
        "1725952338_paediatrics_sepsis_and_septic_shock_in_children.pdf",
        "1725952337_paediatrics_severe_acute_malnutrition.pdf", "1725952336_paediatrics_severe_pneumonia.pdf"],
    "Psychiatry": [
        "1725952335_psychiatry_alcohol_use_disorders.pdf", "1725952333_psychiatry_anxiety_disorder.pdf",
        "1725952332_psychiatry_child_behavioral_disorder.pdf", "1725952333_psychiatry_developmental_problems.pdf",
        "1725952332_psychiatry_childhood_emotional_disorders.pdf", "1725952332_psychiatry_depression.pdf",
        "1725952331_psychiatry_psychosis.pdf", "1725952330_psychiatry_somatoform_disorder.pdf"],
    "Pulmonology": [
        "1725963734_pulmonology_acute_respiratory_infections.pdf", "1725952329_pulmonology_asthma.pdf",
        "1725952329_pulmonology_chronic_obstructive_pulmonary_disease.pdf",
        "1725952328_pulmonology_respiratory_failure.pdf"],
    "Urology": [
        "1768800257_acuteurinaryretentioninmen3.pdf", "1768800256_grosshaematuria-2.pdf",
        "1765885318_maleinfertility2.pdf", "1768800256_renalanduretericstones3.pdf",
        "1768800255_scrotalswelling3.pdf"],
    "Tuberculosis": [
        "1725964690_1_adult_abdominal_tb_18032022.pdf", "1725964690_2_adult_lymphadenopathy_18032022.pdf",
        "1725964689_3_eptb-musculoskeletal_18032022.pdf", "1725964689_4_pericardial_tb_15032022.pdf",
        "1725964689_5_plural_tb_18032022.pdf", "1725964688_6_adult_tbm_21032022.pdf",
        "1725964688_7_skin_tuberculosis_18032022.pdf", "1725964688_8_fgtm_15032022.pdf",
        "1725964688_9_genitourinary_tuberculosis_16032022.pdf", "1725964687_10_intraocular_tuberculosis_15032022.pdf",
        "1725964686_2_ntep_18032022.pdf", "1725964686_3_antitubercular_therapy_hepatitis_18032022.pdf",
        "1725964685_1_microbiological_18032022.pdf",
        "1725964684_1_paediatric_abdominal_tb.pdf", "1725964684_2_paediatric_intrathoracis_tb.pdf",
        "1725964682_3_paediatric_ln_tb.pdf", "1725964681_4_paediatric_osteoarticular_tb.pdf",
        "1725964680_5_paediatric_tubercular_meningitis.pdf"],
    "Dermatology": [
        "1725967368_acne_roseacea.pdf", "1725967368_alopecia.pdf", "1725967368_bacterial_skin_infections.pdf",
        "1725967367_cutaneous_part_a.pdf", "1725967367_cutaneous_part_b.pdf", "1725967367_dermatophytoses.pdf",
        "1725967367_eczema.pdf", "1725967366_immunobullous.pdf", "1725967366_psoriasis.pdf",
        "1725967365_rational_use_of_topical_medications.pdf", "1725967365_scabies.pdf",
        "1725967365_urticaria_and_angioedema.pdf", "1725967364_varicella__herpes_zoster.pdf",
        "1725967363_vitiligo.pdf"],
    "Endocrinology": [
        "1726567249_diabetes_mellitus_type_1.pdf", "1726567245_diabetes_mellitus_type_2.pdf",
        "1726567244_diabetic_ketoacidosis.pdf", "1726567244_fragility_fractures.pdf",
        "1726567243_approach_to_hyponatremia.pdf", "1726567243_hypothyroidism.pdf"],
    "Gastroenterology": [
        "1726567564_gastrointestinal_bleed_part_a.pdf", "1726567564_gastrointestinal_bleed_part_b.pdf",
        "1726567564_jaundice.pdf", "1726567562_liver_failure.pdf"],
    "General Surgery": [
        "1726567743_appendicitis.pdf", "1726567743_common_bile_duct_stone.pdf", "1726567742_diabetic_foot.pdf",
        "1726567742_gall_stone_disease.pdf", "1726567741_ventral_hernia.pdf"],
    "Haematology": ["1726568229_sickle_cell_disease.pdf"],
    "Infertility": ["1726568410_female_infertility.pdf"],
    "Neonatology": [
        "1726568622_feeds_fluids_in_neonates.pdf", "1726568617_thermal_care_newborn.pdf",
        "1726568620_neonatal_emergency_triage.pdf", "1726568620_neonatal_hypoglycemia.pdf",
        "1726568620_neonatal_jaundice.pdf", "1726568620_neonatal_seizures.pdf",
        "1726568619_neonatal_transport.pdf", "1726568619_post_asphyxial.pdf",
        "1726568619_respiratory_distress.pdf", "1726568618_sepsis_neonates.pdf"],
    "Oncology": ["1726568905_breast_cancer.pdf", "1726568903_lip_and_oral_cancer.pdf", "1726568902_lung_cancer.pdf"],
    "Ophthalmology": ["1726569103_cataract.pdf", "1726569102_diabetic_retinopathy.pdf", "1726569102_glaucoma.pdf"],
    "Orthopaedics": [
        "1728474671_septic.pdf", "1728474669_supracondylar_fracture.pdf",
        "1726645316_1_ankle_fractures.pdf", "1726645316_2_distal_femur_fractures.pdf",
        "1726645316_3_fracture_distal_end_radius.pdf", "1726645315_4_fracture_neck_of_femur.pdf",
        "1726645315_5_hip_oa.pdf", "1726645314_6_intertrochanteric_femoral_fractures.pdf",
        "1726645314_7_low_back_pain.pdf", "1726645314_8_neck_pain.pdf", "1726645314_9_open_fracture.pdf",
        "1726645313_10_osteoarthritis.pdf", "1742815718_tibialplateaufractures.pdf"],
    "Paediatric Surgery": [
        "1726569369_acute_scrotum_in_children.pdf", "1726569368_congenital_inguinal_hernias.pdf",
        "1726569368_constipation.pdf", "1726569368_empyema_thoracis.pdf", "1726569367_undescended_testis.pdf"],
    "Cardiothoracic & Vascular Surgery": [
        "1726643579_1_acute_aortic_syndrome.pdf", "1726643577_2_acute_limb_ischemia.pdf",
        "1726643578_3_chest_trauma.pdf", "1726643577_4_chronic_lower_limb_ischemia.pdf",
        "1726643576_5_surgery_for_cad.pdf"],
    "Interventional Radiology": [
        "1726644030_1_image_guided_drainage_of_intra_abdominal_abscess.pdf",
        "1726644027_2_image_guided_management_of_haemoptysis.pdf",
        "1726644027_3_therapies_for_primary_liver_tumors.pdf",
        "1726644019_4_image_guided_management_of_obstructive_jaundice.pdf",
        "1726644021_5_image_guided_management_of_stroke.pdf",
        "1726644012_6_image_guided_management_of_vaginal_bleeding.pdf",
        "1726644017_7_image_guided_management_of_varicose_veins.pdf"],
    "Neurosurgery": ["1726645069_1_brain_tumors.pdf", "1726645069_2_head_injury.pdf", "1726645068_3_spinal_injury.pdf"],
    "Paediatric Cardiology": [
        "1726651147_1_acute_rheumatic_fever.pdf", "1726651147_2_critical_heart_disease_in_the_newborn.pdf",
        "1726651147_3_pediatric_heart_failure.pdf", "1726651146_4_kawasaki_disease_new.pdf",
        "1726651145_5_left_to_right_shunt_lesions.pdf", "1726651144_6_tachyarrhythmia.pdf"],
}

BUNDLE_PAT = re.compile(r"(_all|all\.pdf$|_vol_|vol\d|manual|compendium|_ent\.pdf$|/\d+_ent\.pdf|"
                        r"nephrology\.pdf$|endocrinology\.pdf$|cardiologyall|icmr_stw_ptb_eptb)", re.I)

# keyword -> specialty, used to classify newly discovered PDFs
SPECIALTY_HINTS = {
    "cardiology": "Cardiology", "hypertension": "Cardiology", "brady": "Cardiology", "ent_": "ENT",
    "kidney": "Nephrology", "dialysis": "Nephrology", "uti": "Nephrology", "neurology": "Neurology",
    "pregnan": "Obstetrics & Gynaecology", "haemorrhage": "Obstetrics & Gynaecology", "uterine": "Obstetrics & Gynaecology",
    "paediatrics_": "Paediatrics", "psychiatry": "Psychiatry", "pulmonology": "Pulmonology", "urinary": "Urology",
    "tb": "Tuberculosis", "tubercul": "Tuberculosis", "neonat": "Neonatology", "diabet": "Endocrinology",
    "cancer": "Oncology", "fracture": "Orthopaedics", "image_guided": "Interventional Radiology",
}


# Filenames of newer uploads are concatenated / versioned; map to the STW's printed title.
TITLE_OVERRIDES = {
    "bradyarrthymia": "Bradyarrhythmia", "hypertensioninadults": "Hypertension in Adults",
    "acutekidneyinjury": "Acute Kidney Injury", "chronickidneydisease": "Chronic Kidney Disease",
    "glomerulardiseases": "Glomerular Diseases", "hemodialysis": "Haemodialysis",
    "peritonealdialysis": "Peritoneal Dialysis", "uti": "Urinary Tract Infection",
    "ante-natalmanagementofnormalpregnancy": "Antenatal Management of Normal Pregnancy",
    "updateddc": "Dilatation and Curettage", "updateduterinefibroidsandpolyps": "Uterine Fibroids and Polyps",
    "updatedheavymenstrualbleeding": "Heavy Menstrual Bleeding",
    "updatedhysterectomyforbenigngynaecologicalconditions": "Hysterectomy for Benign Gynaecological Conditions",
    "updatedpostpartumhaemorrhage": "Postpartum Haemorrhage",
    "acuteurinaryretentioninmen": "Acute Urinary Retention in Men", "grosshaematuria": "Gross Haematuria",
    "maleinfertility": "Male Infertility", "renalanduretericstones": "Renal and Ureteric Stones",
    "scrotalswelling": "Scrotal Swelling", "tibialplateaufractures": "Tibial Plateau Fractures",
    "septic": "Septic Arthritis", "diabetes_mellitus_type_1": "Diabetes Mellitus Type 1",
    "diabetes_mellitus_type_2": "Diabetes Mellitus Type 2", "icmr_stw_ptb_eptb": "Pulmonary and Extrapulmonary Tuberculosis",
    "plural_tb": "Pleural Tuberculosis", "adult_tbm": "Adult Tuberculous Meningitis",
    "fgtm": "Female Genital Tuberculosis", "ntep": "NTEP Treatment Regimens",
    "microbiological": "Microbiological Diagnosis of Tuberculosis",
    "antitubercular_therapy_hepatitis": "Antitubercular Therapy Induced Hepatitis",
    "eptb-musculoskeletal": "Musculoskeletal Tuberculosis", "kawasaki_disease_new": "Kawasaki Disease",
    "post_asphyxial": "Post-Asphyxial Management of Newborn", "respiratory_distress": "Respiratory Distress in Newborn",
    "paediatric_intrathoracis_tb": "Paediatric Intrathoracic Tuberculosis", "paediatric_ln_tb": "Paediatric Lymph Node Tuberculosis",
    "hip_oa": "Hip Osteoarthritis", "cutaneous_part_a": "Cutaneous Adverse Drug Reactions Part A",
    "cutaneous_part_b": "Cutaneous Adverse Drug Reactions Part B", "surgery_for_cad": "Surgery for Coronary Artery Disease",
    "acne_roseacea": "Acne and Rosacea", "varicella__herpes_zoster": "Varicella and Herpes Zoster",
}


@dataclass
class CatalogEntry:
    id: str
    url: str
    filename: str
    specialty: str
    title_hint: str
    published: str | None
    generic_title: bool = False   # filename carries no topic (e.g. cardiology_1-3) -> use PDF title


def _title_from_filename(fn: str) -> str:
    raw = re.sub(r"^\d{9,11}_", "", fn.rsplit(".", 1)[0])
    key = re.sub(r"^\d+_|(-updated|-new\d*|_final|_\d{8}|\d+_\d+_\d+|-\d+|\d+)$", "", raw)
    for k in (raw, key, re.sub(r"\d+$", "", key)):
        if k in TITLE_OVERRIDES:
            return TITLE_OVERRIDES[k]
    stem = raw
    stem = re.sub(r"_\d{8}$", "", stem)                    # trailing dates 18032022
    stem = re.sub(r"^(\d+_)", "", stem)                   # numbering 1_
    stem = re.sub(r"^(neurology|psychiatry|pulmonology|paediatrics|ent)_", "", stem)
    stem = re.sub(r"(-updated|-new\d*|updated|final|-\d+|\d+$)", "", stem)
    return re.sub(r"[_\-]+", " ", stem).strip().title()


def _published(fn: str) -> str | None:
    m = re.match(r"^(\d{10})_", fn)
    if not m:
        return None
    return dt.datetime.fromtimestamp(int(m.group(1)), dt.timezone.utc).date().isoformat()


def _slug(specialty: str, title: str) -> str:
    s = f"{specialty} {title}".lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:80]


def make_entry(filename: str, specialty: str) -> CatalogEntry:
    title = _title_from_filename(filename)
    generic = bool(re.fullmatch(r"(cardiology|ent|nephrology|neurology)( \d+)*", title.lower()))
    if generic:  # keep distinct ids for e.g. cardiology_1-1 ... 1-6
        title = re.sub(r"^\d{9,11}_", "", filename.rsplit(".", 1)[0]).replace("_", " ").replace("-", " ").title()
    return CatalogEntry(id=_slug(specialty, title), url=BASE + filename, filename=filename,
                        specialty=specialty, title_hint=title, published=_published(filename), generic_title=generic)


def seed_catalog() -> list[CatalogEntry]:
    return [make_entry(fn, sp) for sp, files in SEED.items() for fn in files]


def discover(timeout: float | None = None) -> list[CatalogEntry]:
    """Scrape the live ICMR listing for STW PDFs not in the seed (new/updated workflows)."""
    known = {fn for files in SEED.values() for fn in files}
    html = httpx.get(settings.listing_url, timeout=timeout or settings.http_timeout_s,
                     follow_redirects=True).text
    found = []
    for href in sorted(set(re.findall(r'href="([^"]+/uploads/STWs/[^"]+\.pdf)"', html, re.I))):
        fn = href.rsplit("/", 1)[-1]
        if fn in known or BUNDLE_PAT.search(fn):
            continue
        sp = next((v for k, v in SPECIALTY_HINTS.items() if k in fn.lower()), "General")
        found.append(make_entry(fn, sp))
    return found


def build_catalog(live: bool = False) -> list[CatalogEntry]:
    entries = seed_catalog()
    if live:
        try:
            entries += discover()
        except Exception as exc:  # network optional; seed is authoritative
            print(f"[catalog] live discovery failed ({exc}); using seed only")
    # ids must be unique; same id + different file = newer revision of the same STW -> keep newest
    best: dict[str, CatalogEntry] = {}
    for e in entries:
        if e.id not in best or (e.published or "") > (best[e.id].published or ""):
            best[e.id] = e
    out = sorted(best.values(), key=lambda e: (e.specialty, e.id))
    settings.catalog_file.parent.mkdir(parents=True, exist_ok=True)
    settings.catalog_file.write_text(json.dumps([asdict(e) for e in out], indent=1), encoding="utf-8")
    return out


def load_catalog() -> list[CatalogEntry]:
    if not settings.catalog_file.exists():
        return build_catalog()
    return [CatalogEntry(**d) for d in json.loads(settings.catalog_file.read_text(encoding="utf-8"))]

"""Curated clinical lexicons used by the rule-based extractor AND query understanding.

Kept deliberately explicit (no model download needed) so the pipeline runs offline and
deterministically. The optional LLM extractor adds recall on top of these.
Sources: India NLEM-2022 generic names, common STW investigations and presenting features.
Canonical form = first item / dict value. Abbreviations in ABBREV are matched case-sensitively.
"""
from __future__ import annotations

import re
from functools import lru_cache

# ------------------------------------------------------------------ drugs (generic names)
DRUGS = """
paracetamol ibuprofen diclofenac aspirin naproxen mefenamic acid tramadol morphine fentanyl pethidine ketorolac
amoxicillin amoxicillin-clavulanate ampicillin benzathine penicillin benzylpenicillin penicillin cloxacillin
piperacillin-tazobactam cefixime cefuroxime ceftriaxone cefotaxime ceftazidime cefazolin cefalexin cefpodoxime cefoperazone
meropenem imipenem ertapenem gentamicin amikacin azithromycin clarithromycin erythromycin doxycycline tetracycline minocycline
ciprofloxacin levofloxacin ofloxacin moxifloxacin norfloxacin nitrofurantoin fosfomycin cotrimoxazole trimethoprim
metronidazole tinidazole clindamycin vancomycin teicoplanin linezolid colistin polymyxin b chloramphenicol
isoniazid rifampicin pyrazinamide ethambutol streptomycin bedaquiline delamanid pretomanid rifapentine
fluconazole itraconazole voriconazole terbinafine griseofulvin clotrimazole miconazole ketoconazole amphotericin b nystatin luliconazole
acyclovir valacyclovir famciclovir oseltamivir tenofovir entecavir sofosbuvir zidovudine lamivudine dolutegravir
albendazole mebendazole ivermectin permethrin praziquantel artesunate artemether-lumefantrine chloroquine primaquine quinine
sodium valproate valproate lamotrigine levetiracetam topiramate carbamazepine oxcarbazepine phenobarbitone phenytoin
fosphenytoin lacosamide clobazam clonazepam lorazepam midazolam diazepam thiopental propofol pentobarbital ketamine
donepezil rivastigmine memantine galantamine
amlodipine nifedipine telmisartan losartan olmesartan enalapril ramipril lisinopril captopril metoprolol atenolol bisoprolol
carvedilol propranolol labetalol hydralazine methyldopa clonidine prazosin chlorthalidone hydrochlorothiazide indapamide
furosemide torsemide spironolactone eplerenone nitroglycerin isosorbide dinitrate isosorbide mononitrate digoxin amiodarone
adenosine diltiazem verapamil ivabradine sacubitril-valsartan dobutamine dopamine noradrenaline norepinephrine adrenaline
epinephrine vasopressin atropine isoprenaline
atorvastatin rosuvastatin clopidogrel ticagrelor prasugrel heparin unfractionated heparin enoxaparin fondaparinux warfarin
acenocoumarol dabigatran apixaban rivaroxaban streptokinase tenecteplase alteplase urokinase tranexamic acid
metformin glimepiride gliclazide glibenclamide sitagliptin vildagliptin teneligliptin linagliptin dapagliflozin empagliflozin
canagliflozin pioglitazone acarbose voglibose insulin regular insulin insulin glargine insulin detemir insulin degludec
nph insulin insulin aspart insulin lispro levothyroxine carbimazole methimazole propylthiouracil hydrocortisone
prednisolone prednisone methylprednisolone dexamethasone betamethasone fludrocortisone budesonide fluticasone beclomethasone
salbutamol levosalbutamol terbutaline ipratropium tiotropium formoterol salmeterol montelukast theophylline doxofylline
aminophylline magnesium sulphate omalizumab
omeprazole pantoprazole esomeprazole rabeprazole ranitidine famotidine ondansetron domperidone metoclopramide
lactulose polyethylene glycol bisacodyl ursodeoxycholic acid octreotide terlipressin rifaximin propranolol
oral rehydration salts ors zinc vitamin a vitamin d cholecalciferol calcium carbonate folic acid iron ferrous sulphate
iron sucrose ferric carboxymaltose vitamin b12 cyanocobalamin thiamine pyridoxine vitamin k phytomenadione
oxytocin misoprostol carboprost methylergometrine mifepristone letrozole clomiphene progesterone dydrogesterone
medroxyprogesterone norethisterone ethinyl estradiol estradiol labetalol hydroxyprogesterone
sertraline fluoxetine escitalopram paroxetine citalopram amitriptyline imipramine nortriptyline mirtazapine venlafaxine
duloxetine bupropion trazodone haloperidol risperidone olanzapine quetiapine aripiprazole clozapine chlorpromazine
lithium divalproex disulfiram naltrexone acamprosate baclofen chlordiazepoxide methylphenidate atomoxetine
alprazolam buspirone promethazine trihexyphenidyl benztropine
hydroxyurea hydroxychloroquine methotrexate azathioprine mycophenolate cyclophosphamide tacrolimus cyclosporine rituximab
tamoxifen anastrozole trastuzumab cisplatin carboplatin paclitaxel docetaxel doxorubicin 5-fluorouracil capecitabine
gemcitabine pemetrexed erlotinib gefitinib osimertinib pembrolizumab
isotretinoin tretinoin adapalene benzoyl peroxide clindamycin gel mupirocin fusidic acid silver sulfadiazine
calcipotriol coal tar salicylic acid tacrolimus ointment clobetasol mometasone hydrocortisone cream minoxidil finasteride
cetirizine levocetirizine fexofenadine loratadine chlorpheniramine hydroxyzine bilastine
apremilast acitretin dapsone potassium permanganate calamine
timolol latanoprost brimonidine dorzolamide acetazolamide pilocarpine atropine eye drops tropicamide moxifloxacin eye drops
ranibizumab bevacizumab aflibercept triamcinolone
xylometazoline oxymetazoline saline nasal spray fluticasone nasal spray mometasone nasal spray
tamsulosin alfuzosin silodosin finasteride dutasteride solifenacin oxybutynin
sevelamer calcium acetate erythropoietin sodium bicarbonate potassium chloride calcium gluconate dextrose glucagon
normal saline ringer lactate mannitol hypertonic saline albumin
anti-snake venom tetanus toxoid tetanus immunoglobulin rabies vaccine bcg vaccine
nicotine replacement therapy varenicline
""".split("\n")

ABBREV_DRUG = {"PCM": "paracetamol", "VPA": "sodium valproate", "LEV": "levetiracetam", "CBZ": "carbamazepine",
               "PHT": "phenytoin", "INH": "isoniazid", "ORS": "oral rehydration salts", "ASV": "anti-snake venom",
               "LMWH": "enoxaparin", "UFH": "unfractionated heparin", "NTG": "nitroglycerin", "MgSO4": "magnesium sulphate",
               "OCP": "ethinyl estradiol", "TT": "tetanus toxoid", "RL": "ringer lactate", "NS": "normal saline",
               "ATT": "anti-tubercular therapy", "IMDZ": "midazolam", "IFA": "iron folic acid", "HCQ": "hydroxychloroquine",
               "ICS": "inhaled corticosteroid", "SABA": "salbutamol", "LABA": "formoterol", "PPI": "pantoprazole",
               "SSRI": "selective serotonin reuptake inhibitor"}

DRUG_SYNONYMS = {
    "acetaminophen": "paracetamol", "valproic acid": "sodium valproate", "valproate": "sodium valproate",
    "divalproex": "sodium valproate", "phenobarbital": "phenobarbitone", "frusemide": "furosemide",
    "albuterol": "salbutamol", "co-trimoxazole": "cotrimoxazole", "amoxyclav": "amoxicillin-clavulanate",
    "co-amoxiclav": "amoxicillin-clavulanate", "glyceryl trinitrate": "nitroglycerin", "gtn": "nitroglycerin",
    "rifampin": "rifampicin", "adrenaline": "epinephrine", "noradrenaline": "norepinephrine",
    "magnesium sulfate": "magnesium sulphate", "ferrous sulfate": "ferrous sulphate", "cholecalciferol": "vitamin d",
    "cyanocobalamin": "vitamin b12", "phytomenadione": "vitamin k", "ors": "oral rehydration salts",
    "ringer's lactate": "ringer lactate", "ringers lactate": "ringer lactate", "0.9% saline": "normal saline",
    "insulin regular": "regular insulin", "human regular insulin": "regular insulin", "penicillin g": "benzylpenicillin",
}

# ------------------------------------------------------------------ drug classes (useful for routing + query expansion)
DRUG_CLASSES = {
    "antiepileptic": ["sodium valproate", "lamotrigine", "levetiracetam", "topiramate", "carbamazepine", "oxcarbazepine",
                      "phenobarbitone", "phenytoin", "lacosamide", "clobazam"],
    "antihypertensive": ["amlodipine", "telmisartan", "losartan", "enalapril", "ramipril", "chlorthalidone",
                         "hydrochlorothiazide", "metoprolol", "labetalol", "nifedipine", "methyldopa"],
    "antibiotic": ["amoxicillin", "ceftriaxone", "azithromycin", "doxycycline", "ciprofloxacin", "gentamicin",
                   "metronidazole", "cefixime", "ampicillin", "vancomycin", "meropenem", "piperacillin-tazobactam"],
    "anti-tubercular": ["isoniazid", "rifampicin", "pyrazinamide", "ethambutol"],
    "antidiabetic": ["metformin", "glimepiride", "gliclazide", "sitagliptin", "dapagliflozin", "empagliflozin",
                     "insulin glargine", "regular insulin", "pioglitazone"],
    "uterotonic": ["oxytocin", "misoprostol", "carboprost", "methylergometrine"],
    "antidepressant": ["sertraline", "fluoxetine", "escitalopram", "amitriptyline", "mirtazapine"],
    "antipsychotic": ["haloperidol", "risperidone", "olanzapine", "quetiapine", "aripiprazole", "clozapine"],
    "bronchodilator": ["salbutamol", "levosalbutamol", "ipratropium", "tiotropium", "formoterol"],
    "anticoagulant": ["heparin", "enoxaparin", "warfarin", "apixaban", "rivaroxaban", "dabigatran"],
}

DRUG_SUFFIXES = ("mycin", "cillin", "floxacin", "cycline", "azole", "conazole", "pril", "sartan", "olol", "dipine",
                 "statin", "prazole", "tidine", "semide", "thiazide", "gliptin", "gliflozin", "azepam", "triptan",
                 "setron", "profen", "vir", "mab", "tinib", "parin", "platin", "taxel", "barbital", "barbitone",
                 "tropium", "terol", "lukast", "sone", "olone", "trexate", "oxacin")

# ------------------------------------------------------------------ investigations
INVESTIGATIONS = {
    "complete blood count": ["cbc", "complete blood count", "haemogram", "hemogram", "blood counts", "full blood count"],
    "haemoglobin": ["haemoglobin", "hemoglobin", "hb level"],
    "platelet count": ["platelet count", "platelets"],
    "haematocrit": ["haematocrit", "hematocrit", "pcv"],
    "peripheral smear": ["peripheral smear", "peripheral blood smear", "pbs"],
    "liver function test": ["lft", "lfts", "liver function test", "liver function tests"],
    "kidney function test": ["kft", "rft", "kidney function test", "renal function test", "renal function tests",
                             "serum creatinine", "blood urea", "creatinine", "egfr", "urea"],
    "serum electrolytes": ["serum electrolytes", "electrolytes", "serum sodium", "serum potassium"],
    "thyroid function test": ["tft", "thyroid function test", "thyroid function tests", "tsh", "free t4", "ft4"],
    "blood glucose": ["blood glucose", "blood sugar", "rbs", "random blood sugar", "fbs", "fasting blood sugar",
                      "ppbs", "glucometer", "glucotest", "capillary blood glucose", "cbg", "fasting plasma glucose"],
    "hba1c": ["hba1c", "glycated haemoglobin", "glycosylated hemoglobin"],
    "oral glucose tolerance test": ["ogtt", "oral glucose tolerance test", "glucose challenge test"],
    "lipid profile": ["lipid profile", "lipd profile", "serum cholesterol"],
    "vitamin d level": ["vit d levels", "vitamin d levels", "25-oh vitamin d"],
    "urine routine": ["urine routine", "urine r/m", "urinalysis", "urine microscopy", "urine analysis", "urine dipstick"],
    "urine culture": ["urine culture", "urine c/s"],
    "blood culture": ["blood culture", "blood c/s"],
    "culture and sensitivity": ["culture and sensitivity", "pus culture", "c/s"],
    "c-reactive protein": ["crp", "c-reactive protein"],
    "erythrocyte sedimentation rate": ["esr", "erythrocyte sedimentation rate"],
    "procalcitonin": ["procalcitonin"],
    "arterial blood gas": ["abg", "arterial blood gas"],
    "pulse oximetry": ["pulse oximetry", "oximetry", "spo2", "oxygen saturation"],
    "electrocardiogram": ["ecg", "ekg", "electrocardiogram", "12-lead ecg"],
    "echocardiography": ["echo", "echocardiography", "2d echo", "echocardiogram"],
    "troponin": ["troponin", "trop t", "trop i", "hs-troponin"],
    "chest x-ray": ["chest x-ray", "cxr", "x-ray chest", "chest radiograph"],
    "x-ray": ["x-ray", "xray", "radiograph", "skiagram"],
    "ultrasound": ["usg", "ultrasound", "ultrasonography", "sonography", "doppler", "fast scan"],
    "ct scan": ["ct", "ct scan", "computed tomography", "ncct", "cect", "hrct", "ct brain", "ct angiography"],
    "mri": ["mri", "magnetic resonance imaging", "mri brain", "mrcp"],
    "eeg": ["eeg", "electroencephalogram", "electroencephalography"],
    "nerve conduction study": ["ncs", "nerve conduction study", "emg", "electromyography"],
    "lumbar puncture csf analysis": ["csf analysis", "csf", "cerebrospinal fluid", "csf examination"],
    "dengue ns1 antigen": ["ns1", "ns1 antigen", "dengue ns1"],
    "dengue igm elisa": ["igm elisa", "dengue igm", "mac-elisa"],
    "malaria test": ["malaria rdt", "malaria smear", "malarial parasite", "mp smear", "rdt for malaria"],
    "widal test": ["widal", "typhidot"],
    "cbnaat": ["cbnaat", "genexpert", "xpert mtb/rif", "truenat", "naat"],
    "sputum afb smear": ["sputum afb", "sputum smear", "afb smear", "zn stain", "sputum microscopy"],
    "tuberculin skin test": ["mantoux", "tuberculin skin test", "tst", "igra"],
    "fnac": ["fnac", "fine needle aspiration cytology", "fine needle aspiration"],
    "biopsy": ["biopsy", "histopathology", "hpe", "core biopsy", "excision biopsy"],
    "endoscopy": ["endoscopy", "upper gi endoscopy", "ugi endoscopy", "colonoscopy", "egd", "sigmoidoscopy"],
    "spirometry": ["spirometry", "pulmonary function test", "pft", "peak expiratory flow", "pefr", "peak flow"],
    "audiometry": ["audiometry", "pure tone audiometry", "pta", "tympanometry", "oae", "bera"],
    "coagulation profile": ["coagulation profile", "pt/inr", "inr", "aptt", "prothrombin time", "bleeding time"],
    "serum albumin": ["serum albumin", "albumin level"],
    "serum bilirubin": ["serum bilirubin", "bilirubin", "tsb", "transcutaneous bilirubin"],
    "hiv test": ["hiv", "hiv test", "hiv serology"],
    "hepatitis b surface antigen": ["hbsag", "hepatitis b surface antigen"],
    "anti-hcv": ["anti-hcv", "hcv antibody"],
    "vdrl": ["vdrl", "rpr", "syphilis serology"],
    "blood grouping and cross matching": ["blood grouping", "cross matching", "grouping and cross-matching", "type and screen"],
    "semen analysis": ["semen analysis"],
    "hormone profile": ["fsh", "lh", "amh", "prolactin", "serum testosterone", "hormone profile"],
    "pap smear": ["pap smear", "via", "visual inspection with acetic acid", "hpv test"],
    "mammography": ["mammography", "mammogram"],
    "fundoscopy": ["fundoscopy", "fundus examination", "dilated fundus examination", "ophthalmoscopy", "oct",
                   "optical coherence tomography", "fundus photography"],
    "intraocular pressure": ["iop", "intraocular pressure", "tonometry", "gonioscopy", "perimetry", "visual field"],
    "visual acuity": ["visual acuity", "snellen chart"],
    "slit lamp examination": ["slit lamp", "slit-lamp examination"],
    "skin scraping koh": ["koh mount", "koh", "skin scraping", "wood's lamp", "tzanck smear", "dermoscopy"],
    "stool examination": ["stool examination", "stool routine", "stool microscopy", "stool culture", "stool for occult blood"],
    "serum amylase lipase": ["amylase", "lipase", "serum amylase", "serum lipase"],
    "lactate": ["serum lactate", "lactate"],
    "dexa scan": ["dexa", "bmd", "bone mineral density"],
    "urine pregnancy test": ["upt", "urine pregnancy test", "beta hcg", "β-hcg", "serum hcg"],
    "nt-probnp": ["bnp", "nt-probnp"],
    "angiography": ["angiography", "coronary angiography", "cag", "dsa", "ctpa"],
    "pleural fluid analysis": ["pleural fluid analysis", "ada", "adenosine deaminase", "thoracocentesis"],
    "ascitic fluid analysis": ["ascitic fluid analysis", "saag", "diagnostic paracentesis"],
    "uroflowmetry": ["uroflowmetry", "pvr", "post-void residual"],
    "psa": ["psa", "prostate specific antigen"],
    "developmental screening": ["developmental screening", "denver", "m-chat"],
    "screening questionnaire": ["phq-9", "gad-7", "audit", "mmse", "moca", "cage"],
}
ABBREV_INV = {"CT", "MRI", "ECG", "EKG", "EEG", "ABG", "CRP", "ESR", "CBC", "LFT", "KFT", "RFT", "TFT", "TSH", "RBS",
              "FBS", "PPBS", "USG", "CXR", "NS1", "PCV", "PFT", "PEFR", "IOP", "OCT", "INR", "PSA", "BMD", "UPT",
              "BNP", "ADA", "VIA", "TST", "IGRA", "FNAC", "HPE", "OAE", "PTA", "BERA", "KOH", "HbA1c", "SpO2", "CSF",
              "CAG", "DSA", "NCCT", "CECT", "HRCT", "MRCP", "EGD", "NCS", "EMG", "AUDIT", "MMSE", "MOCA", "PHQ-9",
              "GAD-7", "LH", "FSH", "AMH", "TSB", "OGTT", "CBG", "PVR", "SAAG", "TB"}

# ------------------------------------------------------------------ clinical features (symptoms & signs)
FEATURES = {
    "fever": ["fever", "pyrexia", "febrile", "high grade fever", "low grade fever"],
    "headache": ["headache", "cephalalgia"], "vomiting": ["vomiting", "emesis", "persistent vomiting"],
    "nausea": ["nausea"], "diarrhoea": ["diarrhoea", "diarrhea", "loose stools", "watery stools"],
    "constipation": ["constipation"], "abdominal pain": ["abdominal pain", "pain abdomen", "abdominal tenderness"],
    "cough": ["cough", "chronic cough", "productive cough"], "breathlessness": ["breathlessness", "dyspnoea", "dyspnea",
    "shortness of breath", "difficulty in breathing", "respiratory distress", "fast breathing", "tachypnoea", "tachypnea"],
    "chest pain": ["chest pain", "chest discomfort", "angina"], "palpitations": ["palpitations", "palpitation"],
    "syncope": ["syncope", "fainting", "blackout"], "wheeze": ["wheeze", "wheezing"], "stridor": ["stridor"],
    "chest indrawing": ["chest indrawing", "lower chest indrawing", "subcostal retractions"],
    "cyanosis": ["cyanosis"], "hypoxia": ["hypoxia", "hypoxemia", "low oxygen saturation"],
    "hypotension": ["hypotension", "low blood pressure", "shock"], "hypertension": ["raised blood pressure", "high blood pressure"],
    "tachycardia": ["tachycardia"], "bradycardia": ["bradycardia"],
    "altered sensorium": ["altered sensorium", "altered consciousness", "altered mental status", "unconsciousness",
                          "loss of consciousness", "drowsiness", "lethargy", "confusion", "unresponsive"],
    "seizures": ["seizure", "seizures", "convulsion", "convulsions", "fits", "jerky movements"],
    "weakness": ["weakness", "paralysis", "hemiparesis", "paraparesis", "quadriparesis", "loss of function"],
    "giddiness": ["giddiness", "dizziness", "vertigo"], "neck stiffness": ["neck stiffness", "neck rigidity", "meningeal signs"],
    "facial deviation": ["facial deviation", "facial droop", "slurred speech", "speech difficulty", "aphasia"],
    "memory loss": ["memory loss", "forgetfulness", "cognitive decline"],
    "rash": ["rash", "skin rash", "maculopapular rash", "petechiae", "purpura"], "itching": ["itching", "pruritus"],
    "bleeding": ["bleeding", "haemorrhage", "hemorrhage", "bleeding gums", "epistaxis", "malena", "melaena",
                 "haematemesis", "hematemesis", "haematuria", "hematuria", "hemoptysis", "haemoptysis"],
    "jaundice": ["jaundice", "icterus", "yellowish discoloration"], "pallor": ["pallor", "anaemia", "anemia"],
    "oedema": ["oedema", "edema", "pedal oedema", "pedal edema", "swelling of feet", "facial puffiness"],
    "dehydration": ["dehydration", "sunken eyes", "decreased skin turgor", "skin pinch goes back slowly", "dry mouth"],
    "decreased urine output": ["decreased urine output", "oliguria", "anuria", "reduced urine output"],
    "dysuria": ["dysuria", "burning micturition", "painful urination"], "frequency of urination": ["frequency", "urgency", "polyuria"],
    "urinary retention": ["urinary retention", "inability to pass urine"], "flank pain": ["flank pain", "renal colic", "loin pain"],
    "weight loss": ["weight loss", "loss of weight", "failure to thrive", "poor weight gain"],
    "loss of appetite": ["loss of appetite", "anorexia", "poor feeding", "not feeding well", "unable to feed", "refusal to feed"],
    "night sweats": ["night sweats"], "fatigue": ["fatigue", "tiredness", "malaise"],
    "lymphadenopathy": ["lymphadenopathy", "lymph node enlargement", "swollen lymph nodes"],
    "joint pain": ["joint pain", "arthralgia", "joint swelling"], "back pain": ["back pain", "low back pain", "neck pain"],
    "sore throat": ["sore throat", "throat pain", "odynophagia", "dysphagia"], "ear discharge": ["ear discharge", "otorrhoea", "otorrhea"],
    "ear pain": ["ear pain", "otalgia"], "hearing loss": ["hearing loss", "deafness", "hearing impairment"],
    "nasal obstruction": ["nasal obstruction", "nasal blockage", "nasal congestion", "nasal discharge", "rhinorrhoea"],
    "facial pain": ["facial pain", "facial pressure"], "blurred vision": ["blurred vision", "diminished vision",
    "loss of vision", "visual disturbance", "decreased vision"], "red eye": ["red eye", "redness of eye", "eye pain"],
    "sadness": ["low mood", "sadness", "depressed mood"], "anxiety": ["anxiety", "worry", "panic"],
    "sleep disturbance": ["sleep disturbance", "insomnia", "decreased sleep"], "suicidal ideation": ["suicidal ideation",
    "suicidal thoughts", "self-harm", "suicide risk"], "hallucinations": ["hallucinations", "delusions"],
    "hypothermia": ["hypothermia", "cold to touch"], "hypoglycaemia": ["hypoglycaemia", "hypoglycemia", "low blood sugar"],
    "polydipsia": ["polydipsia", "excessive thirst"], "abdominal distension": ["abdominal distension", "distension", "ascites"],
    "lump": ["lump", "mass", "breast lump", "swelling"], "non-healing ulcer": ["non-healing ulcer", "ulcer", "wound"],
    "pain": ["pain", "tenderness"], "deformity": ["deformity", "abnormal mobility", "crepitus"],
    "vaginal bleeding": ["vaginal bleeding", "per vaginal bleeding", "heavy menstrual bleeding", "menorrhagia", "pv bleeding"],
    "reduced fetal movements": ["reduced fetal movements", "decreased fetal movements"],
    "tremors": ["tremors", "tremor"], "incontinence": ["incontinence", "urine incontinence", "stool incontinence"],
    "irritability": ["irritability", "excessive crying", "inconsolable cry"], "bulging fontanelle": ["bulging fontanelle"],
    "capillary refill time prolonged": ["capillary refill time", "crt > 3", "prolonged crt", "cold extremities", "cold peripheries"],
}

# ------------------------------------------------------------------ procedures
PROCEDURES = {
    "intubation": ["intubation", "intubate", "endotracheal intubation"], "mechanical ventilation": ["mechanical ventilation",
    "ventilation", "ventilator", "niv", "non-invasive ventilation", "cpap", "bipap", "hfnc"],
    "oxygen therapy": ["oxygen therapy", "oxygen", "o2 inhalation", "supplemental oxygen"],
    "iv fluids": ["iv fluids", "intravenous fluids", "fluid bolus", "fluid resuscitation", "crystalloid"],
    "blood transfusion": ["blood transfusion", "transfusion", "prbc", "platelet transfusion", "ffp", "packed red cells"],
    "lumbar puncture": ["lumbar puncture"], "dialysis": ["dialysis", "haemodialysis", "hemodialysis", "peritoneal dialysis", "crrt"],
    "catheterization": ["catheterization", "catheterisation", "urinary catheter", "foley catheter", "suprapubic cystostomy"],
    "nasal packing": ["nasal packing", "anterior nasal packing", "posterior nasal packing"],
    "incision and drainage": ["incision and drainage", "i&d", "drainage"], "surgery": ["surgery", "surgical management", "operative management"],
    "cholecystectomy": ["cholecystectomy", "laparoscopic cholecystectomy"], "appendectomy": ["appendectomy", "appendicectomy"],
    "hernioplasty": ["hernioplasty", "herniorrhaphy", "hernia repair", "herniotomy"], "orchidopexy": ["orchidopexy", "orchiopexy"],
    "ercp": ["ercp"], "thrombolysis": ["thrombolysis", "thrombolytic therapy"], "thrombectomy": ["thrombectomy", "mechanical thrombectomy"],
    "pci": ["pci", "angioplasty", "primary pci", "ptca"], "cabg": ["cabg", "coronary artery bypass grafting", "bypass surgery"],
    "cardioversion": ["cardioversion", "defibrillation"], "pacemaker": ["pacemaker", "temporary pacing", "pacing"],
    "cpr": ["cpr", "cardiopulmonary resuscitation", "resuscitation", "bag and mask ventilation"],
    "chest tube insertion": ["chest tube", "intercostal drainage", "icd insertion", "thoracostomy"],
    "phototherapy": ["phototherapy"], "exchange transfusion": ["exchange transfusion"], "kangaroo mother care": ["kangaroo mother care", "kmc", "skin-to-skin"],
    "cataract surgery": ["cataract surgery", "phacoemulsification", "sics", "iol implantation"], "laser photocoagulation": ["laser photocoagulation", "prp", "laser therapy"],
    "trabeculectomy": ["trabeculectomy"], "tympanoplasty": ["tympanoplasty", "mastoidectomy"], "fess": ["fess", "functional endoscopic sinus surgery"],
    "hysterectomy": ["hysterectomy"], "myomectomy": ["myomectomy"], "dilatation and curettage": ["d&c", "dilatation and curettage"],
    "caesarean section": ["caesarean section", "cesarean section", "lscs", "c-section"], "manual removal of placenta": ["manual removal of placenta"],
    "bimanual uterine compression": ["bimanual compression", "uterine massage", "balloon tamponade", "ubt"],
    "embolization": ["embolization", "embolisation", "uae", "bae", "tace"], "debridement": ["debridement", "wound debridement"],
    "amputation": ["amputation"], "splinting": ["splint", "splinting", "slab", "plaster", "pop cast", "immobilization", "traction"],
    "closed reduction": ["closed reduction"], "open reduction internal fixation": ["orif", "open reduction internal fixation", "internal fixation", "k-wire"],
    "arthroplasty": ["arthroplasty", "joint replacement", "hemiarthroplasty"], "lithotripsy": ["eswl", "lithotripsy", "pcnl", "urs", "rirs"],
    "craniotomy": ["craniotomy", "decompressive craniectomy"], "psychotherapy": ["psychotherapy", "cbt", "cognitive behavioural therapy",
    "psychoeducation", "counselling", "counseling", "psychosocial intervention"], "physiotherapy": ["physiotherapy", "rehabilitation", "exercise therapy"],
    "chemotherapy": ["chemotherapy"], "radiotherapy": ["radiotherapy", "radiation therapy"], "mastectomy": ["mastectomy", "breast conserving surgery"],
    "vaccination": ["vaccination", "immunization", "immunisation"], "nebulization": ["nebulization", "nebulisation"],
    "ng tube feeding": ["ng tube", "nasogastric tube", "ogt", "tube feeding"], "paracentesis": ["paracentesis", "therapeutic tap"],
}

POPULATIONS = [
    ("Neonate", r"\b(neonat\w*|newborns?|preterm|low birth weight|lbw|vlbw)\b"),
    ("Infant", r"\b(infants?|<\s*1\s*(yr|year)|under one year)\b"),
    ("Child", r"\b(child(ren)?|paediatric|pediatric|adolescents?|under[- ]five|<\s*5\s*(yrs?|years))\b"),
    ("Pregnant woman", r"\b(pregnan\w*|antenatal|ante-natal|gestation\w*|trimester|obstetric|labou?r|deliver(y|ies))\b"),
    ("Lactating woman", r"\b(lactat\w*|breast\s?feed\w*|postpartum|post-partum|puerper\w*|after (delivery|childbirth|birth)|post.?delivery)\b"),
    ("Woman of childbearing age", r"\b(women of child ?bearing|childbearing age|reproductive age)\b"),
    ("Elderly", r"\b(elderly|geriatric|older adults?|>\s*(60|65)\s*(yrs?|years))\b"),
    ("Adult", r"\b(adults?)\b"),
]

# question words -> condition aliases used by the router (lay terms, abbreviations)
CONDITION_ALIASES = {
    "epilepsy": ["seizure", "seizures", "fits", "convulsion", "status epilepticus", "anti epileptic", "aed"],
    "hypertension": ["high blood pressure", "high bp", "htn", "bp control", "raised bp", "antihypertensive"],
    "diabetes mellitus type 2": ["type 2 diabetes", "t2dm", "diabetes", "sugar", "dm2", "high blood sugar"],
    "diabetes mellitus type 1": ["type 1 diabetes", "t1dm", "juvenile diabetes"],
    "diabetic ketoacidosis": ["dka", "ketoacidosis"],
    "dengue fever": ["dengue", "dengue shock", "low platelets with fever"],
    "postpartum haemorrhage": ["pph", "postpartum bleeding", "bleeding after delivery", "post partum hemorrhage",
                               "postpartum hemorrhage", "bleeding after childbirth", "atonic uterus", "uterine atony"],
    "chronic obstructive pulmonary disease": ["copd", "chronic bronchitis", "emphysema"],
    "asthma": ["wheezing", "bronchial asthma", "inhaler"],
    "stroke": ["paralysis of one side", "brain attack", "cva", "cerebrovascular accident", "hemiplegia"],
    "acute kidney injury": ["aki", "acute renal failure"], "chronic kidney disease": ["ckd", "chronic renal failure"],
    "urinary tract infection": ["uti", "burning urination", "cystitis", "pyelonephritis"],
    "severe acute malnutrition": ["sam", "malnutrition", "wasting", "rutf"],
    "diarrhea": ["diarrhoea", "loose motions", "gastroenteritis", "dehydration in children"],
    "severe pneumonia": ["pneumonia in children", "child pneumonia", "chest indrawing"],
    "sepsis and septic shock in children": ["septic shock", "sepsis in children", "paediatric sepsis"],
    "acute encephalitis syndrome": ["aes", "encephalitis", "japanese encephalitis", "brain fever"],
    "neonatal jaundice": ["newborn jaundice", "hyperbilirubinemia", "phototherapy in newborn"],
    "neonatal hypoglycemia": ["low sugar in newborn", "newborn hypoglycaemia"],
    "sepsis neonates": ["neonatal sepsis", "sepsis in newborn", "newborn sepsis"],
    "depression": ["depressive disorder", "low mood", "suicidal"], "psychosis": ["schizophrenia", "hallucination", "delusion"],
    "alcohol use disorders": ["alcohol dependence", "alcohol withdrawal", "drinking problem", "de-addiction"],
    "anxiety disorder": ["anxiety", "panic attack", "gad"], "dementia": ["memory loss", "alzheimer", "cognitive impairment"],
    "headache": ["migraine", "tension headache"], "hypothyroidism": ["thyroid", "low thyroid", "levothyroxine dose"],
    "hyponatremia": ["low sodium", "hyponatraemia", "serum sodium low"],
    "sickle cell disease": ["sickle cell", "scd", "vaso-occlusive crisis", "sickle cell anaemia"],
    "scabies": ["itching at night", "permethrin"], "dermatophytoses": ["ringworm", "tinea", "fungal skin infection"],
    "psoriasis": ["psoriatic"], "vitiligo": ["white patches", "leucoderma"], "acne and rosacea": ["acne", "pimples", "roseacea"],
    "urticaria and angioedema": ["urticaria", "hives", "angioedema"], "varicella and herpes zoster": ["chickenpox", "shingles", "herpes zoster", "varicella"],
    "epistaxis": ["nose bleed", "nosebleed", "bleeding from nose"], "otorrhoea": ["ear discharge", "csom", "otitis media"],
    "pharyngitis and sore throat": ["sore throat", "tonsillitis", "pharyngitis"], "hearing impairment": ["hearing loss", "deafness"],
    "acute rhinosinusitis": ["sinusitis", "acute sinusitis"], "neck space infection": ["deep neck infection", "ludwig"],
    "cataract": ["cloudy lens"], "glaucoma": ["raised eye pressure"], "diabetic retinopathy": ["retinopathy", "diabetic eye"],
    "appendicitis": ["appendix", "right iliac fossa pain"], "gall stone disease": ["gallstones", "cholelithiasis", "cholecystitis"],
    "common bile duct stone": ["choledocholithiasis", "cbd stone"], "diabetic foot": ["foot ulcer in diabetes"],
    "jaundice": ["hepatitis", "yellow eyes"], "liver failure": ["acute liver failure", "hepatic encephalopathy", "cirrhosis"],
    "gastrointestinal bleed": ["gi bleed", "upper gi bleed", "hematemesis", "melena", "variceal bleed"],
    "renal and ureteric stones": ["kidney stone", "renal stone", "urolithiasis", "ureteric colic"],
    "acute urinary retention in men": ["urinary retention", "bph", "cannot pass urine"],
    "head injury": ["traumatic brain injury", "tbi", "head trauma"], "spinal injury": ["spinal cord injury", "spine trauma"],
    "low back pain": ["backache", "sciatica"], "osteoarthritis": ["knee pain", "oa knee", "degenerative joint"],
    "acute rheumatic fever": ["rheumatic fever", "rhd", "rheumatic heart disease"], "kawasaki disease": ["kawasaki"],
    "breast cancer": ["carcinoma breast", "breast lump"], "lung cancer": ["carcinoma lung"], "lip and oral cancer": ["oral cancer", "mouth cancer"],
    "antenatal management of normal pregnancy": ["antenatal care", "anc", "pregnancy care", "anc visits", "normal pregnancy"],
    "heavy menstrual bleeding": ["menorrhagia", "aub", "abnormal uterine bleeding"],
    "female infertility": ["infertility in women", "pcos"], "male infertility": ["low sperm count", "azoospermia"],
    "respiratory failure": ["ards", "type 1 respiratory failure", "type 2 respiratory failure"],
    "acute respiratory infections": ["ari", "common cold", "influenza", "bronchitis"],
    "adult tuberculous meningitis": ["tbm", "tb meningitis"], "pericardial tb": ["tuberculous pericarditis", "pericardial tuberculosis"],
    "pleural tuberculosis": ["pleural tb", "tuberculous pleural effusion", "pleural effusion tb"],
    "antitubercular therapy induced hepatitis": ["att induced hepatitis", "dili", "drug induced liver injury", "att hepatitis"],
    "pulmonary and extrapulmonary tuberculosis": ["pulmonary tuberculosis", "tuberculosis", "tb treatment", "ptb", "eptb"],
    "fever in children": ["fever in child", "febrile child", "paediatric fever"],
    "fragility fractures": ["osteoporosis", "osteoporotic fracture"],
    "septic arthritis": ["infected joint", "pyogenic arthritis"], "bradyarrhythmia": ["heart block", "slow heart rate", "bradycardia"],
    "female genital tuberculosis": ["genital tb", "fgtb"], "ntep treatment regimens": ["ntep", "dots", "drug sensitive tb regimen"],
    "musculoskeletal tuberculosis": ["spinal tb", "pott's spine", "tb spine", "bone tb"],
    "cutaneous adverse drug reactions": ["drug rash", "sjs", "ten", "dress", "drug eruption"],
    "fracture neck of femur": ["hip fracture", "femoral neck fracture", "fractured femur"],
    "hip osteoarthritis": ["hip arthritis"], "dilatation and curettage": ["d&c", "curettage"],
    "uterine fibroids and polyps": ["fibroid", "leiomyoma", "endometrial polyp"],
    "gross haematuria": ["blood in urine", "hematuria"], "scrotal swelling": ["hydrocele", "varicocele", "testicular swelling"],
    "surgery for coronary artery disease": ["cabg", "bypass surgery"], "acute aortic syndrome": ["aortic dissection"],
}


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("–", "-")
    s = re.sub(r"[^a-z0-9%+/.\- ']", " ", s)
    return re.sub(r"\s+", " ", s).strip(" .-")


def singular(s: str) -> str:
    w = s.split(" ")
    last = w[-1]
    if len(last) > 4 and last.endswith("s") and not last.endswith(("ss", "is", "us", "sis", "ous")):
        w[-1] = last[:-1]
    return " ".join(w)


def _alt(terms) -> str:
    terms = sorted({t for t in terms if t}, key=len, reverse=True)
    return "|".join(re.escape(t) for t in terms)


# DRUGS is whitespace separated; multi-word generic names are recovered with this list.
MULTIWORD_DRUGS = [
    "mefenamic acid", "benzathine penicillin", "polymyxin b", "amphotericin b", "sodium valproate", "isosorbide dinitrate",
    "isosorbide mononitrate", "unfractionated heparin", "tranexamic acid", "regular insulin", "insulin glargine",
    "insulin detemir", "insulin degludec", "nph insulin", "insulin aspart", "insulin lispro", "magnesium sulphate",
    "polyethylene glycol", "ursodeoxycholic acid", "oral rehydration salts", "vitamin a", "vitamin d", "calcium carbonate",
    "folic acid", "ferrous sulphate", "iron sucrose", "ferric carboxymaltose", "vitamin b12", "vitamin k",
    "ethinyl estradiol", "benzoyl peroxide", "clindamycin gel", "fusidic acid", "silver sulfadiazine", "coal tar",
    "salicylic acid", "tacrolimus ointment", "hydrocortisone cream", "potassium permanganate", "atropine eye drops",
    "moxifloxacin eye drops", "saline nasal spray", "fluticasone nasal spray", "mometasone nasal spray", "calcium acetate",
    "sodium bicarbonate", "potassium chloride", "calcium gluconate", "normal saline", "ringer lactate", "hypertonic saline",
    "anti-snake venom", "tetanus toxoid", "tetanus immunoglobulin", "rabies vaccine", "bcg vaccine",
    "nicotine replacement therapy", "iron folic acid", "anti-tubercular therapy", "inhaled corticosteroid",
]


def drug_vocab() -> set[str]:
    words = set()
    text = " ".join(DRUGS)
    for mw in MULTIWORD_DRUGS:
        if mw in text:
            words.add(mw)
            text = text.replace(mw, " ")
    words |= {w for w in text.split() if len(w) > 2}
    words |= set(DRUG_SYNONYMS) | set(MULTIWORD_DRUGS)
    words |= {d for ds in DRUG_CLASSES.values() for d in ds}
    return words


@lru_cache(maxsize=1)
def matchers():
    """Return {type: (case-insensitive regex, case-sensitive abbrev regex, surface->canonical)}."""
    out = {}
    dv = drug_vocab()
    canon = {d: DRUG_SYNONYMS.get(d, d) for d in dv}
    out["Drug"] = (re.compile(rf"(?<![a-z0-9])({_alt(dv)})(?![a-z0-9])", re.I),
                   re.compile(rf"(?<![A-Za-z0-9])({_alt(ABBREV_DRUG)})(?![A-Za-z0-9])"),
                   {**canon, **{k.lower(): v for k, v in ABBREV_DRUG.items()}})
    for typ, table, abbrev in (("Investigation", INVESTIGATIONS, ABBREV_INV),
                               ("ClinicalFeature", FEATURES, set()), ("Procedure", PROCEDURES, set())):
        surf = {}
        for c, alts in table.items():
            for a in alts + [c]:
                surf[a.lower()] = c
        ci_terms = [s for s in surf if s.upper() not in abbrev and len(s) > 2]
        cs_terms = [a for a in abbrev if a.lower() in surf]
        out[typ] = (re.compile(rf"(?<![a-z0-9])({_alt(ci_terms)})(?![a-z0-9])", re.I),
                    re.compile(rf"(?<![A-Za-z0-9])({_alt(cs_terms)})(?![A-Za-z0-9])") if cs_terms else None,
                    surf)
    return out


SUFFIX_RE = re.compile(rf"\b([A-Za-z]{{4,}}(?:{'|'.join(DRUG_SUFFIXES)}))\b")
SUFFIX_STOP = {"response", "responses", "dose", "disease", "reason", "person", "season", "lesion", "lesions",
               "pulsone", "alone", "someone", "none", "everyone", "stone", "stones", "ozone", "bone", "tone", "zone",
               "phone", "hormone", "hormones", "cortisone", "chromosome", "ribosome", "pathways", "always", "airways",
               "provide", "virus", "previous", "nervous", "nervo", "observ", "conserv", "survival", "derivative"}


def find_mentions(text: str) -> list[tuple[str, str, str, int]]:
    """Return (type, surface, canonical, start) for all lexicon hits; longest-match-wins, no overlaps."""
    hits = []
    for typ, (ci, cs, surf) in matchers().items():
        for rx in (ci, cs):
            if rx is None:
                continue
            for m in rx.finditer(text):
                s = m.group(1)
                hits.append((typ, s, surf.get(s.lower(), s.lower()), m.start(1), m.end(1)))
    for m in SUFFIX_RE.finditer(text):   # unseen drugs by INN stem (e.g. new gliflozins)
        w = m.group(1).lower()
        if w not in SUFFIX_STOP and not any(h[3] <= m.start(1) < h[4] for h in hits):
            hits.append(("Drug", m.group(1), w, m.start(1), m.end(1)))
    hits.sort(key=lambda h: (h[3], -(h[4] - h[3])))
    out, last_end = [], -1
    for h in hits:
        if h[3] >= last_end:
            out.append(h[:4])
            last_end = h[4]
    return out


AGE_RE = re.compile(r"\b(\d{1,3})\s*[- ]?\s*(day|week|month|year|yr)s?[- ]?(old)?\b", re.I)


def populations(text: str) -> list[str]:
    out = [name for name, pat in POPULATIONS if re.search(pat, text, re.I)]
    for m in AGE_RE.finditer(text):                      # "6 year old", "3-day-old", "8 months"
        n, unit = int(m.group(1)), m.group(2).lower()
        if not m.group(3) and unit in ("day", "week", "year", "yr"):
            continue                                      # "fever for 3 days" is a duration, not an age
        age_years = n / 365 if unit == "day" else n / 52 if unit == "week" else n / 12 if unit == "month" else n
        label = ("Neonate" if age_years < 28 / 365 else "Infant" if age_years < 1 else "Child" if age_years < 18
                 else "Elderly" if age_years >= 60 else "Adult")
        if label not in out:
            out.append(label)
    return out

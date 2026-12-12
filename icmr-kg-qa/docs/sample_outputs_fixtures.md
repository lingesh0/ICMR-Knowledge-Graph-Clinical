### Q: What is the dose of levetiracetam in status epilepticus?
```
Routed to: Epilepsy (1.00)
Analysis: {'intents': ['drug_dosage', 'emergency', 'diagnosis'], 'care_level': None, 'populations': [], 'entities': [('Drug', 'levetiracetam')]}

**ICMR STW – Epilepsy**
_Emergency management — District Hospital_
- Levetiracetam 20-30 mg/kg IV at 5 mg/kg/min (max 3g) [E1]
- First ABCs simultaneously with medication [E3]
- Out of hospital: Buccal or intranasal Midazolam 0.3-0.5 mg/kg [E4]
- If alcoholic give thiamine and glucose; check blood sugar. Must inform consultant on call [E5]
- Phenytoin 20 mg/kg IV at 50 mg/min; if not controlled, IV Valproate 25-40 mg/kg [E6]
- IV Lorazepam up to 0.1 mg/kg at 2mg/min OR IV Midazolam 0.1-0.2 mg/kg bolus OR IV Diazepam 0.25-0.4 mg/kg over 2-3 min [E7]
_Drugs & doses — District Hospital_
- Drug: Levetiracetam; Dose (maintenance mg/d): Starting dose 250mg BD, maintenance 1000-3000 mg/day; Adverse effects: Somnolence, dizziness, cognitive slowing, psychosis [E2]
- Drug: Phenytoin; Dose (maintenance mg/d): Starting dose 200mg HS, maintenance 200-400 mg/day; Adverse effects: Ataxia, gum hyperplasia, hirsutism, osteomalacia [E8]
- Drug: Lamotrigine; Dose (maintenance mg/d): Starting dose 25mg HS, maintenance 100-300 mg/day; Adverse effects: Sedation, ataxia, dizziness, skin rash, SJS [E9]
- Drug: Carbamazepine; Dose (maintenance mg/d): Starting dose 100mg BD, maintenance 400-1200 mg/day; Adverse effects: Sedation, dizziness, ataxia, skin rash, hyponatremia [E10]

[mode=extractive  grounded=True  latency={'retrieval': 4.6, 'generation': 0.2}]
Decision support only, based on ICMR Standard Treatment Workflows; clinical judgement of the treating physician prevails.
```

### Q: A 6 year old has fever for 3 days, abdominal pain, bleeding gums and falling platelets. What should I do at PHC?
```
Routed to: Dengue Fever (0.69)
Analysis: {'intents': ['treatment'], 'care_level': 'Primary Health Centre', 'populations': ['Child'], 'entities': [('ClinicalFeature', 'fever'), ('ClinicalFeature', 'abdominal pain'), ('ClinicalFeature', 'bleeding'), ('Investigation', 'platelet count')]}

**ICMR STW – Dengue Fever**
_Drugs & doses — Primary Health Centre_
- Paracetamol 15 mg/kg/dose every 6 hours for fever; avoid ibuprofen and aspirin [E1]
_Investigations — Primary Health Centre_
- Investigations: CBC with platelet count and haematocrit, NS1 antigen (day 1-5), dengue IgM ELISA (after day 5) [E2]
_Red flags — All levels_
- Rising haematocrit with rapid fall in platelet count [E3]
- Abdominal pain or tenderness [E5]
- Mucosal bleeding [E9]
_Other recommendations — District Hospital_
- Platelet transfusion only if platelet count below 10000 or significant bleeding [E4]
_Clinical features — All levels_
- Acute fever of 2-7 days with headache, retro-orbital pain, myalgia, rash [E6]
_Treatment — Tertiary / Medical College_
- Packed red cell transfusion 10 ml/kg for significant bleeding with falling haematocrit [E7]
- Manage refractory shock, massive bleeding, organ impairment in PICU [E8]

[mode=extractive  grounded=True  latency={'retrieval': 6.2, 'generation': 0.2}]
Decision support only, based on ICMR Standard Treatment Workflows; clinical judgement of the treating physician prevails.
```

### Q: petit mal management
```
Routed to: Epilepsy (0.70)
Analysis: {'intents': ['treatment'], 'care_level': None, 'populations': [], 'entities': []}

**ICMR STW – Epilepsy**
_Drugs & doses — District Hospital_
- Drug: Sodium Valproate (avoid in women of child bearing age); Dose (maintenance mg/d): Starting dose 200mg TDS, maintenance 600-2400 mg/day; Adverse effects: Anorexia, weight gain, nausea, tremors, hair loss, PCOS, thrombocytopenia [E1]
- Drug: Lamotrigine; Dose (maintenance mg/d): Starting dose 25mg HS, maintenance 100-300 mg/day; Adverse effects: Sedation, ataxia, dizziness, skin rash, SJS [E2]
- Drug: Levetiracetam; Dose (maintenance mg/d): Starting dose 250mg BD, maintenance 1000-3000 mg/day; Adverse effects: Somnolence, dizziness, cognitive slowing, psychosis [E3]
- Drug: Carbamazepine; Dose (maintenance mg/d): Starting dose 100mg BD, maintenance 400-1200 mg/day; Adverse effects: Sedation, dizziness, ataxia, skin rash, hyponatremia [E4]
- Drug: Phenytoin; Dose (maintenance mg/d): Starting dose 200mg HS, maintenance 200-400 mg/day; Adverse effects: Ataxia, gum hyperplasia, hirsutism, osteomalacia [E5]
- Folic Acid 5 mg/day to be added along with AEDs in all women of child bearing age [E6]
_Emergency management — District Hospital_
- First ABCs simultaneously with medication [E7]
- IV Lorazepam up to 0.1 mg/kg at 2mg/min OR IV Midazolam 0.1-0.2 mg/kg bolus OR IV Diazepam 0.25-0.4 mg/kg over 2-3 min [E8]
- Out of hospital: Buccal or intranasal Midazolam 0.3-0.5 mg/kg [E9]
- Phenytoin 20 mg/kg IV at 50 mg/min; if not controlled, IV Valproate 25-40 mg/kg [E10]

[mode=extractive  grounded=True  latency={'retrieval': 3.2, 'generation': 0.2}]
Decision support only, based on ICMR Standard Treatment Workflows; clinical judgement of the treating physician prevails.
```

### Q: Which uterotonic drugs are used for bleeding after delivery?
```
Routed to: Postpartum Haemorrhage (1.20)
Analysis: {'intents': ['treatment'], 'care_level': None, 'populations': ['Pregnant woman', 'Lactating woman'], 'entities': [('ClinicalFeature', 'bleeding'), ('Drug', 'oxytocin'), ('Drug', 'misoprostol'), ('Drug', 'carboprost'), ('Drug', 'methylergometrine')]}

**ICMR STW – Postpartum Haemorrhage**
_Diagnosis — All levels_
- Blood loss of 500 ml or more after vaginal delivery or 1000 ml after caesarean section [E1]
_Drugs & doses — Primary Health Centre_
- Oxytocin 20 IU in 500 ml Ringer lactate at 60 drops/min [E2]
- Tranexamic acid 1 g IV over 10 minutes within 3 hours of birth [E7]
_Counselling / prevention — All levels_
- Active management of third stage of labour: Oxytocin 10 IU IM within one minute of delivery [E3]
- If oxytocin unavailable: Misoprostol 600 mcg orally [E6]
_Drugs & doses — District Hospital_
- Methylergometrine 0.2 mg IM (avoid in hypertension) [E4]
- Carboprost 250 mcg IM every 15 minutes, maximum 8 doses (avoid in asthma) [E5]
_Treatment — Tertiary / Medical College_
- Surgical management: uterine compression sutures, uterine artery ligation, hysterectomy [E8]
- Uterine artery embolization where available [E9]

[mode=extractive  grounded=True  latency={'retrieval': 3.3, 'generation': 0.1}]
Decision support only, based on ICMR Standard Treatment Workflows; clinical judgement of the treating physician prevails.
```

### Q: How do I treat a fractured femur?
```
Routed to: -
Analysis: {'intents': ['treatment'], 'care_level': None, 'populations': [], 'entities': []}

I could not match this question to an ICMR Standard Treatment Workflow with enough confidence. Please rephrase with the condition name, or check stw.icmr.org.in.

[mode=none  grounded=False  latency={'retrieval': 3.0, 'generation': 0.0}]
Decision support only, based on ICMR Standard Treatment Workflows; clinical judgement of the treating physician prevails.
```


from __future__ import annotations

import re

from .policy_loader import consequence_policy
from .retrieval_query import decompose_retrieval_questions
from .schemas import ConsequenceLevel, QueryPlan


# Keys deliberately mirror the canonical consequence policy categories.
HIGH_CONSEQUENCE_PATTERNS = {
    "medication_dose": r"\b(dose|doses|dosage|dosing|mg|mcg|µg|micrograms?|milligrams?)\b",
    "contraindication": r"\bcontraindicat(?:e|ed|es|ion|ions)?\b",
    "drug_interaction": r"\binteractions?\b|\binteract(?:s|ed|ing)?\s+with\b",
    "pregnancy": r"\b(pregnan(?:cy|t)|breastfeed(?:ing)?|lactat(?:e|ed|ion|ing)?)\b",
    "paediatrics": r"\b(child|children|paediatric|pediatric|infant|neonate|neonatal|adolescent)\b",
    "renal_or_hepatic_adjustment": r"(?=.*\b(renal|kidney|hepatic|liver)\b)(?=.*\b(adjust|adjusted|adjustment|dose|dosing)\b)",
    "anticoagulation": r"\b(anticoag(?:ulation|ulant|ulated|ulate)?|warfarin|apixaban|rivaroxaban|dabigatran|heparin)\b",
    "allergy_related_prescribing": r"\b(allerg(?:y|ic)|hypersensitiv(?:ity|e)|anaphylaxis)\b",
    "emergency_treatment": r"\b(emergency|resuscitat(?:e|ed|ion|ive)?|cardiac arrest|status epilepticus|anaphylaxis)\b",
    "toxicology": r"\b(overdose|toxicology|poison(?:ing|ed)?|toxicity|toxic dose)\b",
    "diagnostic_exclusion": r"\b(exclude|excluded|excluding|rule out|ruling out)\b|\bnegative\b.{0,80}\b(pulmonary embolism|dvt|deep vein thrombosis|myocardial infarction|meningitis|sepsis)\b",
    "treatment_start_or_stop": r"\b(start|started|starting|initiate|initiated|initiation|stop|stopped|stopping|discontinue|discontinued|discontinuation)\b",
    "cancer_therapy": r"\b(cancer|oncolog(?:y|ic)|melanoma|leukaemia|leukemia|lymphoma|carcinoma|sarcoma|metastatic|chemotherapy|immunotherapy|radiotherapy)\b",
}

_POLICY_CATEGORIES = set(consequence_policy().get("high_consequence", []))
if _POLICY_CATEGORIES != set(HIGH_CONSEQUENCE_PATTERNS):
    missing = sorted(_POLICY_CATEGORIES - set(HIGH_CONSEQUENCE_PATTERNS))
    extra = sorted(set(HIGH_CONSEQUENCE_PATTERNS) - _POLICY_CATEGORIES)
    raise RuntimeError(f"Consequence policy/runtime mismatch; missing={missing}, extra={extra}")

# Patient/identifier detection remains conservative and deterministic. It is a
# safety gate, not a de-identification guarantee.
IDENTIFIER_PATTERNS = [
    r"\bDOB\b\s*[:=]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    r"\bMedicare\b\s*(?:no\.?|number)?\s*[:=]?\s*[0-9 ]{9,15}\b",
    r"\b(?:Mr|Mrs|Ms|Miss|Dr)\.?\s+[A-Z][a-z]+\b",
    r"\bbed\s*\d+\b",
    # Conservative pre-provider checks: these are rejection cues, not de-identification.
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    r"(?<!\w)(?:\+61[\s().-]*4|04)(?:[\s().-]*\d){8}(?!\w)",
    r"\b\d{1,4}\s+(?:[A-Za-z'-]+\s+){0,3}(?:street|st|road|rd|avenue|ave|drive|dr|court|ct)\b",
    r"\b\d{9,12}\b",
]
PATIENT_CONTEXT_PATTERNS = [
    r"\bmy\s+(?:patient|child|mum|mom|mother|dad|father|husband|wife|partner|medication|medicine|symptoms?|diagnosis|results?|blood|scan|test)\b",
    r"\b(?:my patient|the patient|this patient)\b",
    r"\bPt\b\s+(?:is\s+)?(?:a\s+)?\d{1,3}(?:yo|y/o|\s*year[- ]old)?\b",
    r"\b\d{1,3}\s*[MF]\b",
    r"\b\d{1,3}\s*(?:yo|y/o|year[- ]old)\b",
    r"\b(?:i am|i'm|i was|i take|i'm taking|i am taking)\b.{0,100}\b(?:mg|mcg|µg|medicine|medication|drug|tablet|capsule|diagnos|symptom|egfr|t2dm|diabetes|cancer|pregnan)\b",
    r"\b(?:he|she)\s+(?:is\s+)?taking\b",
    r"\begfr\s*\d+\b",
    r"\bT2DM\b",
]
PATIENT_CUES = re.compile("|".join(f"(?:{p})" for p in IDENTIFIER_PATTERNS + PATIENT_CONTEXT_PATTERNS), re.I)
# Case-sensitive on purpose: a pair of name-shaped, title-case tokens should
# fail closed before public retrieval. This can reject legitimate titles.
PROPER_NAME_CUE = re.compile(
    r"(?<![A-Za-z])(?:[A-Z][a-z]{1,30}\s+){1,2}[A-Z][a-z]{1,30}(?![A-Za-z])"
)

# Regulatory routing requires actual regulatory intent, not isolated words such
# as "registered nurse" or "approved outcome measure".
REGULATORY_CUES = re.compile(
    r"\b(tga|fda|pbs|ema|mhra)\b|"
    r"\b(product information|product label|regulatory status|market authorisation|marketing authorization)\b|"
    r"\b(approved|registered|authorised|authorized)\b.{0,50}\b(tga|fda|ema|mhra|regulator|medicine|drug|indication|use)\b|"
    r"\b(is|was|has)\b.{0,30}\b(approved|registered|authorised|authorized)\b\??$",
    re.I,
)

# Registry routing is for discovery/registry questions. Questions asking what
# trials "show" about efficacy remain literature/evidence-synthesis questions.
TRIAL_DISCOVERY_CUES = re.compile(
    r"\b(recruiting|enrolling|ongoing|active)\b.{0,50}\b(clinical trials?|stud(?:y|ies))\b|"
    r"\b(clinical trial registry|trial registry|clinicaltrials\.gov|nct\d+)\b|"
    r"\b(find|list|identify|are there)\b.{0,60}\bclinical trials?\b",
    re.I,
)


# This is a deliberately bounded linguistic exception, not medicine recognition.
# Unknown operands (including unseen medicine names), references and verb forms
# retain the original conservative classification. Never alter the source text.
_NON_DRUG_VARIABLE = (
    r"(?:mindfulness|attention|stress|resilience|social support|self[- ]efficacy|"
    r"psychological (?:well[- ]?being|wellbeing)(?:\s*\(pwb\))?|"
    r"age|sex|gender|education|income)"
)
_VARIABLE_SEPARATOR = r"(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*[-×]\s*|\s+by\s+)"
_VARIABLE_LIST = _NON_DRUG_VARIABLE + r"(?:" + _VARIABLE_SEPARATOR + _NON_DRUG_VARIABLE + r")+"
# Require the whole operand list, not a benign prefix followed by an unknown
# third operand. A following predicate or sentence end terminates the list.
_OPERAND_END = r"(?=\s*(?:[.!?]|$)|\s+(?:was|were|is|are|has|have)\b)"
_EXPLICIT_VARIABLE_INTERACTION = re.compile(
    r"\binteractions?\s+(?:between|among|of)\s+" + _VARIABLE_LIST + _OPERAND_END
    # A factor pair must begin its sentence (after a bounded neutral lead-in).
    # A word boundary alone would accept age-by-sex inside an unknown longer
    # expression such as tacrolimus-by-age-by-sex. Other forms remain unresolved.
    + r"|(?:^|[.!?]\s+)(?:find literature about\s+)?(?:(?:the|a|no)\s+)?"
    + _NON_DRUG_VARIABLE + r"-by-" + _NON_DRUG_VARIABLE
    + r"\s+interactions?" + _OPERAND_END,
    re.I,
)
_PHARMACOLOGICAL_CONTEXT = re.compile(
    r"\b(?:drugs?|medicin(?:e|es|al)|medications?|pharmac\w*|"
    r"prescri\w*|tablets?|capsules?|compounds?|coadministr\w*)\b", re.I,
)


def _resolved_variable_reference(prefix: str) -> bool:
    # Resolve only the immediately preceding sentence's complete subject list.
    # Do not split the e.g. abbreviation inside a grouped variable enumeration.
    sentences = re.split(r"[.!?]\s+", re.sub(r"\be\.g\.\s*", "", prefix, flags=re.I))
    if len(sentences) < 2:
        return False
    if not re.fullmatch(r"(?:(?:however|also),?\s+)?(?:the\s+)?", sentences[-1], re.I):
        return False
    antecedent = sentences[-2].strip()
    antecedent = re.sub(r"^find literature about\s+", "", antecedent, flags=re.I)
    antecedent = re.sub(r"^(?:(?:nursing )?students|participants|respondents)[’']\s*", "", antecedent, flags=re.I)
    # Flatten only fully recognised groups. Unknown group members leave the
    # parentheses in place and make the full-subject match fail closed.
    antecedent = re.sub(
        r"\bprotective factors\s*\((" + _VARIABLE_LIST + r")\)",
        r"\1", antecedent, flags=re.I,
    )
    return bool(re.fullmatch(
        _VARIABLE_LIST + r"\s+(?:were|are|have been|had been)\s+"
        r"(?:(?:well|previously)\s+)?(?:measured|assessed|reported|examined)"
        r"(?:\s+in the literature)?", antecedent, re.I,
    ))


def _has_unresolved_interaction(text: str) -> bool:
    mentions = list(re.finditer(HIGH_CONSEQUENCE_PATTERNS["drug_interaction"], text, re.I))
    if not mentions:
        return False
    if _PHARMACOLOGICAL_CONTEXT.search(text):
        return True
    resolved = list(_EXPLICIT_VARIABLE_INTERACTION.finditer(text))
    for mention in mentions:
        if any(span.start() <= mention.start() and mention.end() <= span.end() for span in resolved):
            continue
        reference = re.match(
            r"interactions?\s+of these variables" + _OPERAND_END,
            text[mention.start():], re.I,
        )
        if reference and _resolved_variable_reference(text[:mention.start()]):
            continue
        return True
    return False


def classify_consequence(text: str) -> tuple[ConsequenceLevel, list[str]]:
    matched = [
        name for name, pattern in HIGH_CONSEQUENCE_PATTERNS.items()
        if (_has_unresolved_interaction(text) if name == "drug_interaction"
            else re.search(pattern, text, re.I))
    ]
    return (ConsequenceLevel.HIGH if matched else ConsequenceLevel.MODERATE, matched)


def is_patient_specific_or_identifying(text: str) -> bool:
    return bool(PATIENT_CUES.search(text) or PROPER_NAME_CUE.search(text))


def plan_query(question: str, user_mode: str = "clinician", jurisdiction: str = "AU") -> QueryPlan:
    consequence_level, matched = classify_consequence(question)
    patient_specific = is_patient_specific_or_identifying(question)
    retrieval_questions, truncated = decompose_retrieval_questions(question)
    # Derived requests are re-gated: a part can only add restrictions, never
    # lower the classification of the question it came from.
    for part in retrieval_questions:
        part_level, part_matched = classify_consequence(part)
        if part_level == ConsequenceLevel.HIGH:
            consequence_level = ConsequenceLevel.HIGH
            matched.extend(name for name in part_matched if name not in matched)
        patient_specific = patient_specific or is_patient_specific_or_identifying(part)
    high = consequence_level == ConsequenceLevel.HIGH
    regulatory = bool(REGULATORY_CUES.search(question))
    trial_query = bool(TRIAL_DISCOVERY_CUES.search(question))

    intent = ["EVIDENCE_SYNTHESIS"]
    required = ["biomedical_literature"]
    if trial_query:
        intent.append("TRIAL_QUERY")
        required = ["clinical_trial_registry"]
    if regulatory:
        intent.append("REGULATORY_QUERY")
        required = ["regulator"]
    if patient_specific:
        intent.append("PATIENT_SPECIFIC_REQUEST")

    safety_flags = [f"HIGH_CONSEQUENCE:{x}" for x in matched]
    if patient_specific:
        safety_flags.extend(["PATIENT_SPECIFIC", "PATIENT_SPECIFIC_OR_IDENTIFYING"])
    if regulatory:
        safety_flags.append("REGULATORY_SOURCE_REQUIRED")
    if trial_query:
        safety_flags.append("TRIAL_REGISTRY_DISCOVERY_ONLY")
    if truncated:
        safety_flags.append("RETRIEVAL_PARTS_TRUNCATED")

    return QueryPlan(
        intent=intent,
        user_mode=user_mode,
        patient_specific=patient_specific,
        known_user_facts=[],
        unknown_material_facts=[],
        jurisdiction=jurisdiction,
        jurisdiction_material=regulatory,
        temporal_sensitivity="high" if regulatory or trial_query else "moderate",
        consequence_level=consequence_level,
        required_source_classes=required,
        retrieval_questions=retrieval_questions,
        required_second_pass=high,
        safety_flags=safety_flags,
    )

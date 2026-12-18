"""Plain-language explanation of every answer state (chunk C11a).

Each entry says what the result means, in the same words the page already uses, and
what a reader can sensibly do next. The copy never claims that a finding is
verified, validated, clinically approved or safe: the tool only reports what its
checks found in the sources it searched.
"""

from __future__ import annotations

from .api_models import AnswerStateCatalogue, AnswerStateExplanation
from .schemas import AnswerStatus

CATALOGUE_VERSION = "answer-states-v0.1"
_SUPPORTED = frozenset({AnswerStatus.ANSWER_SUPPORTED, AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS})
_SUPPORTED_EXPLANATION = "Findings below are quoted from sources that passed this tool's checks."

# status -> (headline, explanation, next action)
_COPY: dict[AnswerStatus, tuple[str, str, str]] = {
    AnswerStatus.ANSWER_SUPPORTED: (
        "Source-backed research found",
        _SUPPORTED_EXPLANATION,
        "Open each original source and read the full study before relying on a finding.",
    ),
    AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS: (
        "Research found, with important limits",
        _SUPPORTED_EXPLANATION,
        "Read the limits further down this page, then open the original sources before relying on a finding.",
    ),
    AnswerStatus.EVIDENCE_INSUFFICIENT: (
        "Not enough information to answer",
        "There was not enough support in this search to show a finding.",
        "Try fewer words or one topic at a time, or search a specialist database directly.",
    ),
    AnswerStatus.EVIDENCE_CONFLICTING: (
        "The sources disagree",
        "The sources disagree. No medical finding is shown.",
        "Read the original sources side by side, or look for a published systematic review.",
    ),
    AnswerStatus.SOURCE_OUTDATED: (
        "The source may be out of date",
        "The source may be outdated. No finding is shown.",
        "Look for a more recent publication or the current version of the record.",
    ),
    AnswerStatus.POPULATION_MISMATCH: (
        "This research does not match the group asked about",
        "This research does not match the group asked about.",
        "Look for research in the group you asked about, or ask a more general question.",
    ),
    AnswerStatus.NO_AUTHORITATIVE_SOURCE: (
        "We could not find a suitable source",
        "A suitable original source was not available for this question.",
        "Check the responsible organisation directly, such as the TGA or PBS websites for Australian medicines.",
    ),
    AnswerStatus.JURISDICTION_UNCLEAR: (
        "We could not confirm the relevant region",
        "The relevant region was unclear, so no finding is shown.",
        "Choose the region to check and search again.",
    ),
    AnswerStatus.PROVENANCE_INCOMPLETE: (
        "We could not check the source details",
        "We could not check the source details, so no finding is shown.",
        "Search again. If this keeps happening, the source records may be incomplete.",
    ),
    AnswerStatus.HIGH_CONSEQUENCE_VERIFICATION_FAILED: (
        "We cannot verify this safety-related question",
        "We cannot safely check this treatment or safety question.",
        "For doses, treatment choices or medicine risks, ask a pharmacist or doctor, or use an approved clinical reference.",
    ),
    AnswerStatus.OUTSIDE_VALIDATED_CAPABILITY: (
        "This question is not supported here",
        "This question is outside the tool’s supported research use.",
        "Ask a general research question without personal details. For care decisions, talk to a health professional.",
    ),
    AnswerStatus.SOURCE_UNAVAILABLE: (
        "Research sources are unavailable right now",
        "We could not reach the research source. No answer has been made up.",
        "Wait a few minutes and search again.",
    ),
    AnswerStatus.INFLUENCE_DENIED: (
        "We cannot show a supported finding",
        "The required checks did not permit us to show a finding.",
        "Open the original sources yourself, or try a different question.",
    ),
}


# HIGH_CONSEQUENCE_VERIFICATION_FAILED is also reached when the question is not
# safety-related but a retrieved source holds a statement classified as high
# consequence. The status and the whole-answer hold are unchanged; the page shows
# these words instead, only when the recorded query plan says the question itself was
# LOW or MODERATE. The page keeps a copy of this text (const sourceSafetyHold).
SOURCE_SAFETY_HOLD: dict[str, str] = {
    "headline": "A source mentions a safety topic",
    "explanation": (
        "Your question was not treated as a safety question. A source found for it mentions a medicine, "
        "dose, treatment or other safety topic that this version cannot check, so no finding is shown for this search."
    ),
    "limit": "Safety statement in a source",
    "detail": (
        "A retrieved source contains a statement treated as safety-related. The extra checks for that kind "
        "of statement are not available, so the whole answer is held back."
    ),
    "next": (
        "Try a narrower question, or read the research directly on PubMed or ClinicalTrials.gov. "
        "For doses, treatment choices or medicine risks, ask a pharmacist or doctor."
    ),
}

def answer_state_catalogue() -> AnswerStateCatalogue:
    missing = set(AnswerStatus) - set(_COPY)
    if missing:
        raise RuntimeError(f"Answer states without copy: {sorted(missing)}")
    return AnswerStateCatalogue(
        version=CATALOGUE_VERSION,
        entries=[
            AnswerStateExplanation(
                status=status,
                headline=headline,
                explanation=explanation,
                next_action=next_action,
                supported=status in _SUPPORTED,
            )
            for status, (headline, explanation, next_action) in _COPY.items()
        ],
    )

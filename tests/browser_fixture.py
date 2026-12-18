"""Print a synthetic response from the real engine for browser boundary regression tests."""
import asyncio
import json

from conftest import FakePubMedConnector, make_engine
from medical_ai.answer_states import SOURCE_SAFETY_HOLD, answer_state_catalogue
from medical_ai.engine import EvidenceEngine
from medical_ai.schemas import Passage


def _abstract(text):
    return [Passage(passage_id="p1", source_id="pubmed:123", section="ABSTRACT", text=text, locator="Article/Abstract")]


async def main():
    # A2: the engine resolves authority independently, so the supported-path fixture
    # must wire in the trusted resolver (via make_engine) to produce an authorised answer.
    engine = make_engine(FakePubMedConnector())
    answer = await engine.answer("What evidence exists about treatment X?")
    insufficient = await EvidenceEngine(FakePubMedConnector(sources=[], passages=[])).answer("What evidence exists about treatment X?")
    high = await engine.answer("What dose of treatment X should adults take?")
    regulator = await engine.answer("Is treatment X approved by the TGA in Australia?")
    # A question that is not safety-related, held because a source sentence is.
    source_safety = await make_engine(FakePubMedConnector(passages=_abstract(
        "Treatment X reduced symptom scores compared with placebo. Warfarin dose adjustment is discussed elsewhere."
    ))).answer("What evidence exists about treatment X?")
    # PubMed sends some structured abstracts with no space after each heading.
    structured = await make_engine(FakePubMedConnector(passages=_abstract(
        "ObjectiveTo compare treatment X with placebo.ResultsTreatment X reduced symptom scores"
        " compared with placebo in the studied adult population."
    ))).answer("What evidence exists about treatment X?")
    print(json.dumps({
        "supported": answer.model_dump(mode="json"),
        "insufficient": insufficient.model_dump(mode="json"),
        "high": high.model_dump(mode="json"),
        "regulator": regulator.model_dump(mode="json"),
        "source_safety": source_safety.model_dump(mode="json"),
        "structured": structured.model_dump(mode="json"),
        "source_safety_hold": SOURCE_SAFETY_HOLD,
        "answer_states": answer_state_catalogue().model_dump(mode="json"),
    }))


if __name__ == "__main__":
    asyncio.run(main())

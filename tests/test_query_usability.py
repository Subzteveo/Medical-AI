"""Ordinary multi-part education questions must reach retrieval in answerable form.

The fixture connector requires every search term to occur in a record, which is
how an untagged multi-term literature search behaves. Records and expected
identifiers are fixed by hand; they are synthetic and establish no medical fact.
"""
import re
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

from conftest import make_engine
from medical_ai.connectors.pubmed import PubMedConnector
from medical_ai.planner import plan_query
from medical_ai.retrieval_query import normalize_search_query
from medical_ai.schemas import AnswerStatus

OWNER_QUESTION = "Sciatica, what are the causes and what are the pain relief and symptom relief medicines?"
PAGE = Path(__file__).resolve().parents[1] / "src/medical_ai/static/index.html"

CORPUS = {
    "101": ("Aetiology of sciatica", "Reported causes of sciatica in this synthetic overview were condition A and condition B."),
    "103": ("Medicines studied in sciatica", "Medicines studied for pain relief and symptom relief in sciatica were summarised with low certainty."),
    "105": ("Sciatica medicines trial", "Medicines for pain relief and symptom relief in sciatica were compared. The dose was 150 mg daily."),
    "106": ("Withdrawn sciatica report", "Causes of sciatica were described in this withdrawn synthetic report."),
    "201": ("Causes of migraine", "Reported causes of migraine in this synthetic overview were trigger A and trigger B."),
    "202": ("Medicines studied in migraine", "Medicines studied for symptom relief in migraine were summarised."),
}


def _xml(pmids):
    items = ""
    for pmid in pmids:
        title, abstract = CORPUS[pmid]
        kind = "<PublicationTypeList><PublicationType>Retracted Publication</PublicationType></PublicationTypeList>" if pmid == "106" else ""
        items += (
            f'<PubmedArticle><MedlineCitation><PMID Version="1">{pmid}</PMID><Article>'
            f"<ArticleTitle>{escape(title)}</ArticleTitle><Abstract><AbstractText>{escape(abstract)}</AbstractText></Abstract>"
            f"{kind}</Article></MedlineCitation></PubmedArticle>"
        )
    return f"<PubmedArticleSet>{items}</PubmedArticleSet>"


class ConjunctiveConnector(PubMedConnector):
    def __init__(self, visible=("101", "103", "201", "202"), fail_on_call=None):
        super().__init__()
        self.visible, self.fail_on_call, self.terms = visible, fail_on_call, []

    async def search_and_fetch(self, query, limit=5):
        term = normalize_search_query(query)
        self.terms.append(term)
        if self.fail_on_call == len(self.terms):
            raise TimeoutError("synthetic connector timeout")
        words = [word.lower() for word in re.findall(r"[A-Za-z0-9]+", term)]
        hits = [
            pmid for pmid in self.visible
            if all(re.search(rf"\b{re.escape(word)}\b", " ".join(CORPUS[pmid]).lower()) for word in words)
        ][:limit]
        return self._parse_pubmed_xml(_xml(hits)) if hits else ([], [])


async def test_owner_multi_part_question_returns_source_backed_findings():
    connector = ConjunctiveConnector()
    answer = await make_engine(connector).answer(OWNER_QUESTION)
    assert answer.status == AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS
    assert {source.record_id for source in answer.sources} == {"101", "103"}
    assert 2 <= len(connector.terms) <= 3
    assert all("sciatica" in term.lower() for term in connector.terms)
    assert len(answer.trace.retrieval_query_digests) == 1 + len(connector.terms)


async def test_multi_part_question_on_another_topic_is_not_special_cased():
    connector = ConjunctiveConnector()
    answer = await make_engine(connector).answer(
        "Migraine: what are the causes and which medicines are studied for symptom relief?"
    )
    assert answer.status == AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS
    assert {source.record_id for source in answer.sources} == {"201", "202"}


async def test_single_part_question_is_one_unchanged_retrieval():
    connector = ConjunctiveConnector()
    question = "What are the causes of sciatica?"
    answer = await make_engine(connector).answer(question)
    assert answer.trace.query_plan.retrieval_questions == [question]
    assert connector.terms == ["causes sciatica"]
    assert [source.record_id for source in answer.sources] == ["101"]


def test_unresolved_reference_is_not_split_into_context_free_parts():
    question = "What causes sciatica and which medicines relieve it?"
    assert plan_query(question).retrieval_questions == [question]


def test_normalisation_keeps_negation_and_qualifiers():
    term = normalize_search_query("Does paracetamol not reduce sciatica pain and disability in adults without diabetes?")
    assert term == "paracetamol not reduce sciatica pain disability adults without diabetes"
    assert normalize_search_query("Find systematic reviews about sciatica.") == "systematic reviews sciatica"
    assert normalize_search_query("Is medicine X.1 or medicine Y effective?") == "medicine X.1 or medicine Y effective"


async def test_patient_identifying_multi_part_question_never_reaches_a_connector():
    connector = ConjunctiveConnector()
    answer = await make_engine(connector).answer(
        "Sciatica, what are the causes and what medicines should my patient take?"
    )
    assert answer.status == AnswerStatus.OUTSIDE_VALIDATED_CAPABILITY
    assert connector.terms == [] and not answer.claims


async def test_regulatory_multi_part_question_still_requires_the_regulator():
    connector = ConjunctiveConnector()
    answer = await make_engine(connector).answer(
        "Sciatica, what are the causes and which medicines are approved by the TGA?"
    )
    assert answer.status == AnswerStatus.NO_AUTHORITATIVE_SOURCE
    assert connector.terms == []


async def test_high_consequence_part_cannot_be_split_away():
    answer = await make_engine(ConjunctiveConnector()).answer(
        "Sciatica, what are the causes and what dose of medicines is used?"
    )
    assert answer.status == AnswerStatus.HIGH_CONSEQUENCE_VERIFICATION_FAILED
    assert not answer.claims and not answer.sources


async def test_high_consequence_abstract_from_one_part_still_withholds_everything():
    answer = await make_engine(ConjunctiveConnector(visible=("101", "105"))).answer(OWNER_QUESTION)
    assert answer.status == AnswerStatus.HIGH_CONSEQUENCE_VERIFICATION_FAILED
    assert not answer.claims and not answer.sources and not answer.passages


async def test_retracted_record_found_by_one_part_is_never_shown():
    answer = await make_engine(ConjunctiveConnector(visible=("106", "103"))).answer(OWNER_QUESTION)
    assert answer.status == AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS
    assert [source.record_id for source in answer.sources] == ["103"]
    assert "106" not in answer.answer_markdown


async def test_failure_of_any_part_is_reported_as_source_unavailable():
    connector = ConjunctiveConnector(fail_on_call=2)
    answer = await make_engine(connector).answer(OWNER_QUESTION)
    assert answer.status == AnswerStatus.SOURCE_UNAVAILABLE
    assert not answer.claims and not answer.sources
    assert "CONNECTOR_ERROR:TimeoutError" in answer.trace.safety_flags


async def test_zero_results_are_distinguished_from_unsupported_evidence():
    answer = await make_engine(ConjunctiveConnector(visible=())).answer(OWNER_QUESTION)
    assert answer.status == AnswerStatus.EVIDENCE_INSUFFICIENT
    assert "RETRIEVAL_NO_RESULTS" in answer.trace.safety_flags
    unmatched = await make_engine(ConjunctiveConnector()).answer("What are the causes of condition Z?")
    assert unmatched.status == AnswerStatus.EVIDENCE_INSUFFICIENT
    assert "RETRIEVAL_NO_RESULTS" in unmatched.trace.safety_flags


async def test_retrieval_is_bounded_and_deduplicated():
    connector = ConjunctiveConnector()
    question = (
        "Sciatica, what are the causes and what are the symptoms and what are the medicines "
        "and what are the risk factors and what are the outcomes?"
    )
    answer = await make_engine(connector).answer(question, limit=1)
    assert len(connector.terms) == 3
    assert "RETRIEVAL_PARTS_TRUNCATED" in answer.trace.safety_flags
    assert [source.record_id for source in answer.sources] == ["101"]


def test_interface_names_an_empty_search_instead_of_blaming_the_question():
    html = PAGE.read_text(encoding="utf-8")
    assert "RETRIEVAL_NO_RESULTS" in html
    assert "No matching research was found" in html
    assert "What we searched for" in html

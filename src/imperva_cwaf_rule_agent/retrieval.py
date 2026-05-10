"""Retrieval verification for Imperva CWAF rule drafting."""

from __future__ import annotations

import re
from collections import defaultdict

from imperva_cwaf_rule_agent.models import (
    Citation,
    RAGContext,
    RequestAnalysis,
    RetrievalAssessment,
    RetrievedDocument,
)

_BACKTICK_TOKEN_PATTERN = re.compile(r"`([^`]+)`")
_OPERATOR_CONTEXT_PATTERN = re.compile(r"\boperator\b|\bsyntax\b", re.IGNORECASE)


class RetrievalVerifier:
    """Validate whether retrieved documentation can safely support rule generation."""

    def verify(
        self,
        context: RAGContext,
        analysis: RequestAnalysis | None = None,
        required_topic: str | None = None,
    ) -> RetrievalAssessment:
        if not context.documents:
            return RetrievalAssessment(
                can_generate=False,
                issues=("empty-retrieval",),
            )

        cwaf_documents = tuple(document for document in context.documents if self.is_cwaf_document(document))
        product_mismatches = tuple(
            document.product for document in context.documents if not self.is_cwaf_document(document)
        )

        issues: list[str] = []
        if not cwaf_documents:
            issues.append("product-mismatch")

        contradictions = self.find_contradictions(cwaf_documents)
        if contradictions:
            issues.append("contradictory-syntax")

        topic = required_topic or self.infer_required_topic(analysis)
        citation = self.find_citation(RAGContext(cwaf_documents), topic)
        if cwaf_documents and citation is None:
            issues.append("missing-citation")

        return RetrievalAssessment(
            can_generate=not issues,
            issues=tuple(issues),
            cwaf_documents=cwaf_documents,
            product_mismatches=product_mismatches,
            contradictions=contradictions,
            citation=citation if not issues else None,
        )

    def is_cwaf_document(self, document: RetrievedDocument) -> bool:
        product = document.product.lower()
        return "cwaf" in product or "cloud waf" in product

    def find_citation(
        self,
        context: RAGContext,
        required_topic: str | None = None,
    ) -> Citation | None:
        cwaf_documents = tuple(document for document in context.documents if self.is_cwaf_document(document))
        if not cwaf_documents:
            return None

        if required_topic is None:
            return Citation.from_document(cwaf_documents[0])

        topic_terms = self._topic_terms(required_topic)
        for document in cwaf_documents:
            haystack = f"{document.section_title} {document.content}".lower()
            if all(term in haystack for term in topic_terms):
                return Citation.from_document(document)
        return None

    def find_contradictions(self, documents: tuple[RetrievedDocument, ...]) -> tuple[str, ...]:
        operator_tokens_by_section: dict[str, set[str]] = defaultdict(set)
        original_tokens_by_section: dict[str, set[str]] = defaultdict(set)

        for document in documents:
            if not _OPERATOR_CONTEXT_PATTERN.search(document.content):
                continue
            section_key = self._normalize_section(document.section_title)
            for token in _BACKTICK_TOKEN_PATTERN.findall(document.content):
                if self._looks_like_operator(token):
                    operator_tokens_by_section[section_key].add(token.lower())
                    original_tokens_by_section[section_key].add(token)

        contradictions = []
        for section_key, normalized_tokens in operator_tokens_by_section.items():
            if len(normalized_tokens) > 1:
                tokens = ", ".join(sorted(original_tokens_by_section[section_key]))
                contradictions.append(f"{section_key}: conflicting operators {tokens}")
        return tuple(contradictions)

    def infer_required_topic(self, analysis: RequestAnalysis | None) -> str | None:
        if analysis is None:
            return None
        first_change = analysis.requested_changes[0].description.lower()
        if "rate limit" in first_change:
            return "rate limit operators"
        if "cidr" in first_change or "path" in first_change or analysis.path is not None:
            return "filter operators"
        return None

    def _topic_terms(self, required_topic: str) -> tuple[str, ...]:
        return tuple(term for term in re.split(r"\W+", required_topic.lower()) if term)

    def _normalize_section(self, section_title: str) -> str:
        return " ".join(section_title.lower().split())

    def _looks_like_operator(self, token: str) -> bool:
        if "/" in token or " " in token:
            return False
        return bool(re.search(r"[A-Za-z]", token))


def verify_retrieval(
    context: RAGContext,
    analysis: RequestAnalysis | None = None,
    required_topic: str | None = None,
) -> RetrievalAssessment:
    """Convenience wrapper for default retrieval verification."""

    return RetrievalVerifier().verify(context, analysis=analysis, required_topic=required_topic)

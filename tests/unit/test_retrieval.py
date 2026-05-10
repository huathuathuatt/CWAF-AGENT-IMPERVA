from imperva_cwaf_rule_agent import RAGContext, RetrievedDocument, analyze_request, verify_retrieval


def _doc(
    product: str = "Imperva Cloud WAF",
    section_title: str = "Filter Operators",
    content: str = "CWAF custom rule filter operators for path and CIDR-based request matching.",
    source_id: str = "mock-cwaf-filter-operators",
) -> RetrievedDocument:
    return RetrievedDocument(
        product=product,
        section_title=section_title,
        content=content,
        source_id=source_id,
    )


def test_retrieval_verifier_rejects_empty_context() -> None:
    assessment = verify_retrieval(RAGContext())

    assert assessment.can_generate is False
    assert assessment.issues == ("empty-retrieval",)
    assert assessment.citation is None


def test_retrieval_verifier_detects_wrong_product_docs() -> None:
    assessment = verify_retrieval(
        RAGContext(
            (
                _doc(
                    product="Imperva DDoS Protection",
                    section_title="DDoS Protection Policy Rules",
                    content="Product-specific DDoS Protection rule syntax.",
                    source_id="mock-ddos-protection-rules",
                ),
            )
        )
    )

    assert assessment.can_generate is False
    assert assessment.issues == ("product-mismatch",)
    assert assessment.product_mismatches == ("Imperva DDoS Protection",)
    assert assessment.cwaf_documents == ()


def test_retrieval_verifier_detects_contradictory_operator_docs() -> None:
    context = RAGContext(
        (
            _doc(
                section_title="Rate Limit Operators",
                content="Use operator `RequestsPerMinute` for request rate conditions.",
                source_id="mock-cwaf-rate-limit-operator-a",
            ),
            _doc(
                section_title="Rate Limit Operators",
                content="Use operator `req-per-minute` for request rate conditions.",
                source_id="mock-cwaf-rate-limit-operator-b",
            ),
        )
    )

    assessment = verify_retrieval(context)

    assert assessment.can_generate is False
    assert assessment.issues == ("contradictory-syntax",)
    assert assessment.contradictions == (
        "rate limit operators: conflicting operators RequestsPerMinute, req-per-minute",
    )
    assert assessment.citation is None


def test_retrieval_verifier_selects_specific_citation() -> None:
    assessment = verify_retrieval(
        RAGContext((_doc(),)),
        required_topic="filter operators",
    )

    assert assessment.can_generate is True
    assert assessment.issues == ()
    assert assessment.citation is not None
    assert assessment.citation.section_title == "Filter Operators"
    assert assessment.citation.source_id == "mock-cwaf-filter-operators"


def test_retrieval_verifier_requires_matching_citation_topic() -> None:
    assessment = verify_retrieval(
        RAGContext((_doc(),)),
        required_topic="rate limit operators",
    )

    assert assessment.can_generate is False
    assert assessment.issues == ("missing-citation",)
    assert assessment.citation is None


def test_retrieval_verifier_infers_topic_from_analysis() -> None:
    analysis = analyze_request(
        "Block requests to `/admin` from outside CIDR 10.0.0.0/8 on site acme-prod."
    )

    assessment = verify_retrieval(RAGContext((_doc(),)), analysis=analysis)

    assert assessment.can_generate is True
    assert assessment.citation is not None
    assert assessment.citation.section_title == "Filter Operators"

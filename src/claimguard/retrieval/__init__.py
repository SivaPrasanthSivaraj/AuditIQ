"""Policy rule retrieval (the RAG step): exact rule lookup plus full-text related passages."""

from claimguard.retrieval.policy import PolicyRetriever, load_rule_texts

__all__ = ["PolicyRetriever", "load_rule_texts"]

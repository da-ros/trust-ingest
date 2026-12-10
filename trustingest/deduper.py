"""Duplicate detection: URL normalization, canonical URLs, content hashing."""

import hashlib
from urllib.parse import urlparse

from simhash import Simhash

from trustingest.schemas import DuplicateResult, ExtractionResult
from trustingest.url_normalizer import normalize_url


class Deduper:
    def __init__(self, simhash_threshold: int = 3) -> None:
        self.simhash_threshold = simhash_threshold
        self._seen_urls: dict[str, str] = {}  # normalized/canonical -> first url
        self._content_hashes: dict[str, str] = {}
        self._simhashes: list[tuple[int, str]] = []

    def _content_hash(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def _simhash_value(self, text: str) -> int:
        tokens = text.lower().split()
        return Simhash(tokens).value

    def check(
        self,
        url: str,
        extraction: ExtractionResult | None,
    ) -> DuplicateResult:
        normalized = normalize_url(url)
        canonical = normalize_url(extraction.canonical_url) if extraction and extraction.canonical_url else normalized

        identity_key = canonical or normalized

        if identity_key in self._seen_urls:
            original = self._seen_urls[identity_key]
            if original != url:
                return DuplicateResult(
                    url=url,
                    is_duplicate=True,
                    duplicate_of=original,
                    duplicate_reason="same_canonical_url",
                )

        if not extraction or not extraction.main_content:
            self._seen_urls.setdefault(identity_key, url)
            return DuplicateResult(url=url, is_duplicate=False)

        content_hash = self._content_hash(extraction.main_content)

        if content_hash in self._content_hashes:
            return DuplicateResult(
                url=url,
                is_duplicate=True,
                duplicate_of=self._content_hashes[content_hash],
                duplicate_reason="exact_content_hash",
                content_hash=content_hash,
            )

        simhash_val = self._simhash_value(extraction.main_content)
        for existing_val, existing_url in self._simhashes:
            if Simhash(existing_val).distance(Simhash(simhash_val)) <= self.simhash_threshold:
                return DuplicateResult(
                    url=url,
                    is_duplicate=True,
                    duplicate_of=existing_url,
                    duplicate_reason="near_duplicate_simhash",
                    content_hash=content_hash,
                    simhash=str(simhash_val),
                )

        self._seen_urls[identity_key] = url
        self._content_hashes[content_hash] = url
        self._simhashes.append((simhash_val, url))

        return DuplicateResult(
            url=url,
            is_duplicate=False,
            content_hash=content_hash,
            simhash=str(simhash_val),
        )

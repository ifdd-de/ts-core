"""Compare a value with the bounds of its property, in the unit of the bounds.

The bounds of a property (``sh:minInclusive``, ``sh:maxInclusive``) hold in
the unit its vocabulary names with ``qudt:hasUnit``. A sample in another
applicable unit (kW where the bounds are in W) is converted before the
comparison, with the factors of the unit service:

    SI value = value * qudt:conversionMultiplier + qudt:conversionOffset

A missing ``qudt:conversionOffset`` is 0, as in QUDT. The unit service is
only asked when the units differ; its documents are kept like vocabularies
(``IFDD_TS_VOCABULARY_CACHE_TTL``), failures are not kept.

Errors: a unit below ``IFDD_UNIT_URL`` without a conversion, or a unit
outside it, is a :class:`~.vocabulary.VocabularyError` (422); a unit service
that cannot be read is :class:`~.vocabulary.VocabularyUnavailable` (502).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

import httpx
from cachetools import TTLCache
from pyld import jsonld

from .config import get_settings
from .http import get_client
from .vocabulary import (
    PropertyRule,
    VocabularyError,
    VocabularyUnavailable,
    _no_remote_contexts,
)

QUDT = "http://qudt.org/schema/qudt/"
MULTIPLIER = QUDT + "conversionMultiplier"
OFFSET = QUDT + "conversionOffset"


@dataclass(frozen=True)
class Conversion:
    """How a unit relates to the SI unit of its quantity kind."""

    multiplier: Decimal
    offset: Decimal = Decimal(0)

    def to_si(self, value: Decimal) -> Decimal:
        return value * self.multiplier + self.offset

    def from_si(self, value: Decimal) -> Decimal:
        return (value - self.offset) / self.multiplier


_cache: Optional[TTLCache] = None


def reset_cache() -> None:
    """Forget all unit documents (for tests)."""
    global _cache
    _cache = None


def _get_cache() -> TTLCache:
    global _cache
    if _cache is None:
        _cache = TTLCache(maxsize=64, ttl=get_settings().IFDD_TS_VOCABULARY_CACHE_TTL)
    return _cache


def namespace_of(unit: str) -> str:
    """The unit IRI up to its last ``/``.

    Raises:
        VocabularyError: The IRI is not below ``IFDD_UNIT_URL``.
    """
    base = get_settings().IFDD_UNIT_URL.rstrip("/") + "/"
    cut = unit.rfind("/")
    if not unit.startswith(base) or cut < len(base) - 1 or cut == len(unit) - 1:
        raise VocabularyError(f"unit {unit!r} is not below the unit service {base}")
    return unit[: cut + 1]


def _decimal(values) -> Optional[Decimal]:
    """The first ``@value`` of an expanded property as a finite decimal, or None."""
    for value in values or ():
        raw = value.get("@value") if isinstance(value, dict) else None
        if raw is None or isinstance(raw, bool):
            continue
        try:
            number = Decimal(str(raw))
        except InvalidOperation:
            continue
        if number.is_finite():
            return number
    return None


def parse_units(document: dict) -> dict[str, Conversion]:
    """The conversions of the units in a document of the unit service, by IRI.

    Units without a (non-zero) ``qudt:conversionMultiplier`` are left out.

    Raises:
        VocabularyUnavailable: The document is not valid JSON-LD.
    """
    try:
        nodes = jsonld.expand(document, {"documentLoader": _no_remote_contexts})
    except jsonld.JsonLdError as error:
        raise VocabularyUnavailable(f"the unit document is not usable JSON-LD: {error}") from None
    out = {}
    for node in nodes:
        multiplier = _decimal(node.get(MULTIPLIER))
        if "@id" not in node or not multiplier:
            continue
        out[node["@id"]] = Conversion(multiplier, _decimal(node.get(OFFSET)) or Decimal(0))
    return out


async def _load(namespace: str) -> dict[str, Conversion]:
    settings = get_settings()
    try:
        response = await get_client().get(
            namespace,
            headers={"Accept": "application/ld+json, application/json"},
            timeout=settings.IFDD_TS_VOCABULARY_TIMEOUT,
        )
    except httpx.HTTPError as error:
        raise VocabularyUnavailable(f"units {namespace}: {error!r}") from None
    if response.status_code == 404:
        raise VocabularyError(f"the unit service has no units {namespace!r}")
    if response.status_code != 200:
        raise VocabularyUnavailable(f"units {namespace}: HTTP {response.status_code}")
    try:
        document = response.json()
    except ValueError:
        raise VocabularyUnavailable(f"units {namespace}: not JSON") from None
    if not isinstance(document, dict):
        raise VocabularyUnavailable(f"units {namespace}: not a JSON-LD document")
    return parse_units(document)


async def conversion_for(unit: str) -> Conversion:
    """The conversion of a unit, from the (cached) document of its namespace.

    Raises:
        VocabularyError: Not below the unit service, or no conversion for it.
        VocabularyUnavailable: The unit service could not be read.
    """
    namespace = namespace_of(unit)
    cache = _get_cache()
    conversions = cache.get(namespace)
    if conversions is None:
        conversions = await _load(namespace)
        cache[namespace] = conversions
    conversion = conversions.get(unit)
    if conversion is None:
        raise VocabularyError(f"the unit service gives no conversion for {unit!r}")
    return conversion


def _name(unit: str) -> str:
    return unit.rsplit("/", 1)[-1]


async def check_sample(rule: PropertyRule, unit: str, value: float) -> None:
    """Check unit and bounds of a sample; convert the value if its unit differs.

    Raises:
        VocabularyError: The unit is not applicable, cannot be converted, or
            the value lies outside the bounds.
        VocabularyUnavailable: The unit service could not be read.
    """
    rule.check_unit(unit)
    if not rule.bounded or rule.bounds_unit is None or unit == rule.bounds_unit:
        rule.check_bounds(value)
        return
    source = await conversion_for(unit)
    target = await conversion_for(rule.bounds_unit)
    converted = float(target.from_si(source.to_si(Decimal(repr(value)))))
    rule.check_bounds(
        converted,
        shown=f"value {value} {_name(unit)} (= {converted:g} {_name(rule.bounds_unit)})",
    )

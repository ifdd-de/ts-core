"""Bounds hold in the unit of qudt:hasUnit; a value in another unit is converted first.

The vocabulary below is shaped like the ones the model writes: active power
in W or kW with bounds in W, a temperature in degree Celsius or kelvin with
bounds in kelvin. The unit service (fake) gives the conversions.
"""

from decimal import Decimal

import httpx
import pytest

from ifdd.ts.core.config import configure
from ifdd.ts.core.units import Conversion, conversion_for, namespace_of, parse_units
from ifdd.ts.core.vocabulary import VocabularyError, VocabularyUnavailable, parse_vocabulary
from support import DEG_C, NAMESPACE, STORE_T, UNIT_URL, UNITS, VOCABULARY, sample, settings

BASE = "/tsapi/stores"
W, KILO_W, K = (f"{UNIT_URL}/unit/{u}" for u in ("W", "KiloW", "K"))
POWER = NAMESPACE + "activePower"
INDOOR = NAMESPACE + "indoorTemperature"
LOOSE = NAMESPACE + "loosePower"

BOUNDED = {
    "@context": {
        **VOCABULARY["@context"],
        "boundsUnit": {"@id": "qudt:hasUnit", "@type": "@id"},
    },
    "@graph": [
        *VOCABULARY["@graph"],
        {"@id": POWER, "@type": "rdf:Property", "applicableUnit": [W, KILO_W],
         "sh:minInclusive": 0, "sh:maxInclusive": 10000, "boundsUnit": W},
        {"@id": INDOOR, "@type": "rdf:Property", "applicableUnit": [DEG_C, K],
         "sh:minInclusive": 273.15, "sh:maxInclusive": 323.15, "boundsUnit": K},
        # Bounds and two units, but no unit of the bounds (not written by the model).
        {"@id": LOOSE, "@type": "rdf:Property", "applicableUnit": [W, KILO_W],
         "sh:maxInclusive": 10},
    ],
}


@pytest.fixture
def bounded(api, services):
    services.vocabulary = BOUNDED
    return api


def write(client, **change):
    return client.post(f"{BASE}/{STORE_T}/samples", json=sample(**change))


# --- parsing ---------------------------------------------------------------


def test_the_vocabulary_names_the_unit_of_the_bounds():
    configure(settings())
    rules = parse_vocabulary(BOUNDED)
    assert rules[POWER].bounds_unit == W
    assert rules[INDOOR].bounds_unit == K
    assert rules[LOOSE].bounds_unit is None


def test_conversions_of_the_unit_service():
    conversions = parse_units(UNITS)
    assert conversions[KILO_W] == Conversion(Decimal("1000.0"))
    assert conversions[DEG_C] == Conversion(Decimal("1.0"), Decimal("273.15"))
    assert f"{UNIT_URL}/unit/PERCENT_RH" not in conversions  # no multiplier


def test_a_unit_outside_the_unit_service_is_refused():
    configure(settings())
    with pytest.raises(VocabularyError, match="not below the unit service"):
        namespace_of("https://elsewhere/v1/unit/W")


# --- writing -----------------------------------------------------------------


@pytest.mark.parametrize(("unit", "value"), [(KILO_W, 9.5), (KILO_W, 10), (W, 10000), (KILO_W, 0)])
def test_values_within_the_bounds_in_either_unit(bounded, unit, value):
    response = write(bounded, ifdd_property=POWER, ifdd_unit=unit, value=value)
    assert response.status_code == 200, response.text


def test_kilowatt_above_the_bounds_in_watt_is_refused(bounded, services):
    response = write(bounded, ifdd_property=POWER, ifdd_unit=KILO_W, value=12)
    assert response.status_code == 422
    assert "value 12.0 KiloW (= 12000 W)" in response.json()["detail"]
    assert "above 10000" in response.json()["detail"]
    assert not services.vm_requests("/api/v1/import")


def test_the_offset_counts(bounded):
    """Bounds in kelvin, values in degree Celsius: 0 °C is 273.15 K."""
    assert write(bounded, ifdd_property=INDOOR, ifdd_unit=DEG_C, value=21).status_code == 200
    response = write(bounded, ifdd_property=INDOOR, ifdd_unit=DEG_C, value=-1)
    assert response.status_code == 422
    assert "below 273.15" in response.json()["detail"]


def test_the_unit_of_the_bounds_needs_no_unit_service(bounded, services):
    services.down.add("unit")
    assert write(bounded, ifdd_property=POWER, ifdd_unit=W, value=5000).status_code == 200
    assert not services.unit_requests()


def test_the_unit_service_is_asked_once_per_namespace(bounded, services):
    for value in (1, 2, 3):
        assert write(bounded, ifdd_property=POWER, ifdd_unit=KILO_W, value=value).status_code == 200
    assert len(services.unit_requests()) == 1


def test_unit_service_down_is_502(bounded, services):
    services.down.add("unit")
    response = write(bounded, ifdd_property=POWER, ifdd_unit=KILO_W, value=1)
    assert response.status_code == 502
    assert not services.vm_requests("/api/v1/import")


def test_a_unit_without_conversion_is_refused(bounded, services):
    services.units = {**UNITS, "@graph": [n for n in UNITS["@graph"] if n["@id"] != KILO_W]}
    response = write(bounded, ifdd_property=POWER, ifdd_unit=KILO_W, value=1)
    assert response.status_code == 422
    assert "no conversion" in response.json()["detail"]


def test_bounds_without_their_unit_are_compared_as_sent(bounded, services):
    """Without qudt:hasUnit nothing is converted (the model never writes this)."""
    assert write(bounded, ifdd_property=LOOSE, ifdd_unit=W, value=10).status_code == 200
    assert write(bounded, ifdd_property=LOOSE, ifdd_unit=W, value=11).status_code == 422
    assert not services.unit_requests()


def test_samples_without_bounds_are_unchanged(bounded, services):
    """The climate properties of the other tests: one unit, no unit service."""
    assert write(bounded).status_code == 200
    assert not services.unit_requests()


# --- the unit service --------------------------------------------------------


async def test_an_unknown_namespace_of_units_is_refused(services):
    configure(settings())
    services.install()
    with pytest.raises(VocabularyError, match="has no units"):
        await conversion_for(f"{UNIT_URL}/other/W")


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(200, text="<html>"), "not JSON"),
        (httpx.Response(200, json=[]), "not a JSON-LD document"),
        (httpx.Response(200, json={"@context": "https://remote/context.jsonld"}), "not usable JSON-LD"),
    ],
)
async def test_an_unusable_unit_service_is_unavailable(services, monkeypatch, response, message):
    configure(settings())
    services.install()
    handle = services.handle
    monkeypatch.setattr(services, "handle",
                        lambda request: response if str(request.url).startswith(UNIT_URL) else handle(request))
    services.install()
    with pytest.raises(VocabularyUnavailable, match=message):
        await conversion_for(KILO_W)


async def test_failures_of_the_unit_service_are_not_kept(services):
    configure(settings())
    services.install()
    services.down.add("unit")
    with pytest.raises(VocabularyUnavailable):
        await conversion_for(KILO_W)
    services.down.clear()
    assert await conversion_for(KILO_W) == Conversion(Decimal("1000.0"))

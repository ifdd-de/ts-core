"""A property with several applicable units, shaped like the vocabularies the model writes.

Active power may come in W or kW; a unit of another quantity kind (V·A,
apparent power) is refused.
"""

import pytest

from ifdd.ts.core.config import configure
from ifdd.ts.core.vocabulary import VocabularyError, parse_vocabulary
from support import TYPE_URL, UNIT_URL, settings

NAMESPACE = f"{TYPE_URL}/power.ops.example.ifdd.de/"
ACTIVE_POWER = NAMESPACE + "activePower"
W, KILO_W, V_A = (f"{UNIT_URL}/unit/{u}" for u in ("W", "KiloW", "V-A"))

VOCABULARY = {
    "@context": {
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "owl": "http://www.w3.org/2002/07/owl#",
        "qudt": "http://qudt.org/schema/qudt/",
        "quantityKind": {"@id": "qudt:hasQuantityKind", "@type": "@id"},
        "applicableUnit": {"@id": "qudt:applicableUnit", "@type": "@id", "@container": "@set"},
    },
    "@graph": [
        {"@id": NAMESPACE, "@type": "owl:Ontology"},
        {
            "@id": ACTIVE_POWER,
            "@type": "rdf:Property",
            "quantityKind": f"{UNIT_URL}/quantitykind/ActivePower",
            "applicableUnit": [W, KILO_W],
        },
    ],
}


@pytest.fixture(autouse=True)
def _settings():
    configure(settings())


def test_both_scales_are_applicable():
    rule = parse_vocabulary(VOCABULARY)[ACTIVE_POWER]
    assert rule.units == {W, KILO_W}
    rule.check(W, 4800)
    rule.check(KILO_W, 4.8)


def test_unit_of_another_quantity_kind_is_refused():
    rule = parse_vocabulary(VOCABULARY)[ACTIVE_POWER]
    with pytest.raises(VocabularyError, match="not applicable"):
        rule.check(V_A, 4800)

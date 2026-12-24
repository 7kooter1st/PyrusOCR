"""Keep unrelated people and vehicles out of the same Pyrus field group."""
from collections import defaultdict


def identifiers(doc):
    values = {k: "".join(str(v).upper().split()) for k, v in doc["fields"].items() if v}
    if doc["document_type"] == "passport":
        keys = ("series", "number", "birth_date", "first_name", "last_name", "middle_name")
        links = (("series", "number"), ("last_name", "first_name", "birth_date"))
    else:
        keys = ("vin_pin", "machine_number", "chassis_number")
        links = tuple((k,) for k in keys)
    identity = {k: values[k] for k in keys if k in values}
    tokens = {tuple((k, identity[k]) for k in group) for group in links
              if all(k in identity for k in group)}
    return identity, tokens


def separate(documents):
    groups = defaultdict(list)
    for index, doc in enumerate(documents):
        if doc["fields"]:
            scope = "person" if doc["document_type"] == "passport" else "vehicle"
            groups[scope].append(index)
    excluded, conflicts = set(), []
    for scope, indexes in groups.items():
        if len(indexes) < 2:
            continue
        observed = defaultdict(set)
        tokens = {}
        for i in indexes:
            identity, tokens[i] = identifiers(documents[i])
            for key, value in identity.items():
                observed[key].add(value)
        mismatch = sorted(k for k, values in observed.items() if len(values) > 1)
        if mismatch:
            rejected = set(indexes)
        else:
            # One source can stand alone. Merge only pages linked by an identifier.
            anchor = max(indexes, key=lambda i: (bool(tokens[i]), len(documents[i]["fields"])))
            linked = {anchor}
            known = tokens[anchor].copy()
            while True:
                more = {i for i in indexes if i not in linked and tokens[i] & known}
                if not more:
                    break
                linked.update(more)
                for i in more:
                    known.update(tokens[i])
            rejected = set(indexes) - linked
        if rejected:
            excluded.update(rejected)
            conflicts.append(dict(scope=scope, keys=mismatch,
                                  reason="identity_conflict" if mismatch else "identity_unverified",
                                  sources=[{k: documents[i][k] for k in ("attachment_id", "page")}
                                           for i in sorted(rejected)]))
    return excluded, conflicts

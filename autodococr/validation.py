"""Cross-field checks never calculate missing vehicle properties."""
from .contracts import FieldState

def validate_relations(values, infos):
    maximum = values.get("max_permissible_mass_kg")
    curb = values.get("curb_mass_kg")
    if maximum is not None and curb is not None and curb > maximum:
        for name in ("max_permissible_mass_kg", "curb_mass_kg"):
            values[name] = None
            infos[name].status = FieldState.invalid
            infos[name].reason = "mass_inconsistency"

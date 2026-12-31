"""Read official V1.20 pinout locally; vendor files are not shipped in this repo."""
import csv
import hashlib
import sys
from pathlib import Path

import openpyxl

root = Path(__file__).resolve().parent
file = Path(sys.argv[1])
assert hashlib.sha256(file.read_bytes()).hexdigest() == "29c58207aff9b93c40f27d18f5206c34fde5eeb23012124069034bb1abf4c86c"
rows = list(openpyxl.load_workbook(file, data_only=True).active.values)
module = {}
for i, row in enumerate(rows):
    if not isinstance(row[1], int):
        continue
    c = 3 if i > 204 else 2 if row[1] > 100 else 1
    p = row[1] - (100 if c == 2 else 0)
    module[c, p] = row[0]
assert len(module) == 300
aliases = {
    **{(1, p): ("+5V_INPUT", "5V_DCIN") for p in (77, 79, 81, 83, 85, 87)},
    **{(1, p): ("VCC_3V3_S0", "VCCIO6") for p in (84, 86)},
    (1, 89): ("SARADC_VIN1_KEY/RECOVERY", "WL_NDIS"),
    (3, 53): ("SARADC_VIN5_BOM_ID", "SARADC_VIN6_1V8"),
}
# Module schematic V1.20 sheets 21 and 23 verify connected labels for these
# exact aliases. This does not imply unused pins are now approved as NC.
matrix = list(csv.DictReader((root / "cm4-contacts.csv").open()))
assert len(matrix) == 300
seen = set()
for r in matrix:
    key = int(r["connector"]), int(r["physical_pin"])
    actual = r["reference_net"], module[key]
    if actual[0] != actual[1]:
        assert aliases.get(key) == actual, (key, actual)
        seen.add(key)
    assert r["module_v120_net"] == actual[1]
assert seen == set(aliases)
print("300/300 module contacts: 290 exact labels, 10 documented aliases; electrical disposition remains under review.")

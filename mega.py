from calculo import *

BASE = [True, True, True]
UNION = [False, False, False]

parse = {
        "nodes" : {
            "A": [0, 0],
            "B": [3, 0],
            "C": [7, 1],
            "D": [0, 3],
            "E": [3, 3],
            "F": [7, 3]
            },
        "supports" : {
            "A": BASE,
            "B": BASE,
            "C": BASE,
            "D": UNION,
            "E": UNION,
            "F": UNION
            },
        "sections" : {
            "Pilar" : [30, 30],
            "Beam" : [30, 60]
            },
        "members" : {
            "AD" : ["A", "D", "Pilar"],
            "BE" : ["B", "E", "Pilar"],
            "CF" : ["C", "F", "Pilar"],
            "DE" : ["D", "E", "Beam"],
            "EF" : ["E", "F", "Beam"]
            }
        }

model = FEModel2D.autocad_import(parse)

for name, member in model.members.items():
    if member.section.name == "Beam":
        model.add_member_dist_load(name, "FY", -40, -40, case="c")
model.add_load_combo("concargas", {"c" : 1})
model.analyze_linear()

model.show_momentos("concargas")

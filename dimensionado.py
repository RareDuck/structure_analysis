from calculo import *














# EJEMPLO
model = FEModel2D()

nodes = {
    "A": [0, 0],
    "B": [3, 0],
    "C": [7, 1],
    "D": [0, 3],
    "E": [3, 3],
    "F": [7, 3]}

for node in list(nodes):
    x = nodes[node][0]
    y = nodes[node][1]
    model.add_node(node, x, y)
    if nodes[node][1] != 3:
        model.def_support(node, True, True, True)
    else:
        model.def_support(node, False, False, False)

model.add_rectangular_section("Pilar", 0.25, 0.25, 3.5)
model.add_rectangular_section("Beam", 0.25, 0.40, 3.5)

beams = {
    "AD": "Pilar",
    "BE": "Pilar",
    "CF": "Pilar",
    "DE": "Beam",
    "EF": "Beam"
}
for beam in list(beams):
    start = beam[0]
    end = beam[1]
    section = beams[beam]
    model.add_member(beam, start, end, "HA25", section)
    if section == "Beam":
        model.add_member_dist_load(beam, "FY", -100, -100, case="concargas")

model.add_load_combo("Concargas", {"concargas": 1})

model.analyze_linear()

a = model.members["DE"].get_rebar_a("Concargas", 30)
s = model.members["DE"].get_rebar_s("Concargas", 2)






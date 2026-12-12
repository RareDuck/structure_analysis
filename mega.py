from calculo import *

BASE = [True, True, True]
UNION = [False, False, False]

path = "PORTICO_1.txt"

model = FEModel2D.autocad_import(path)


for name, section in model.sections.items():
    section.c = 3.5
        

model.add_load_combo("RIGIDEZ", {"concarga" : 1.35, "sobrecarga" : 1.5})
model.analyze_linear()



model.show_momentos("RIGIDEZ")
model.size_all("RIGIDEZ")

for name, member in model.members.items():
    print(f"BARRA {name}")
    print(member.area_long)
    cortante = member.get_rebar_a("RIGIDEZ", 15)
    print(f"cortante = {cortante}")
    print("")

from Pynite import FEModel3D
from Pynite.Rendering import Renderer
from Pynite.PhysMember import PhysMember
from Pynite.Section import Section
from math import sqrt
from scipy.optimize import brentq

# PROJECT MACROS
# Material and security constants
FCK = 2.5
FYK = 50.0
FYK_2 = 40.0

GAMMA_C = 1.5
GAMMA_S = 1.15

FCD = FCK / GAMMA_C
FYD = FYK / GAMMA_S
FYD_2 = FYK_2 / GAMMA_S

# Section naming sufix constants
BEAM = "VIGA"
PILAR = "PILAR"

# Steel rebar data 
#   € / m
REBAR_PRICES = {
    6: 0.29,
    8: 0.45,
    10: 0.64,
    12: 0.87,
    16: 1.55,
    20: 2.42,
    25: 3.39
}
#   mm
REBAR_DIAMETER = {6, 8, 10, 12, 16, 20, 25}
#   kg / m³
REBAR_DENSITY = 7850

# MIN_MAX STRATEGY
MIN_TRANS_REBAR_S = 15 # cm
MAX_TRANS_REBAR_S = 30 # cm


# CUSTOM MODEL CLASS
class FEModel2D(FEModel3D):
    def __init__(self):
        super().__init__()
        E = 31_000_000  # kN/m²
        nu = 0.2
        G = E / (2 * (1 + nu))
        rho = 25        # kN/m³

        self.add_material("HA25", E, G, nu, rho)


    @classmethod
    def autocad_import(cls, file_path: str, c=0) -> FEModel2D:
        file = open(file_path, "r")
        text = file.read()
        file.close()
        content = {}
        exec(text, content)
        content = content["parse"]
        model = cls()
        for name, point in content["nodes"].items():
            model.add_node(name, point[0], point[1])
        for name, sup in content["supports"].items():
            model.def_support(name, sup[0], sup[1], sup[2])
        for name, sides in content["sections"].items():
            model.add_rectangular_section(name, sides[0], sides[1], c)
        for name, nodes in content["members"].items():
            model.add_member(name, nodes[0], nodes[1], "HA25", nodes[2])
        for name, lst in content["node_loads"].items():
            model.add_node_load(lst[0], lst[1], lst[2], case=lst[3])
        for name, lst in content["member_loads"]["point"].items():
            model.add_member_pt_load(lst[0], lst[1], lst[2], lst[3], case=lst[4])
        for name, lst in content["member_loads"]["distributed"].items():
            model.add_member_dist_load(lst[0], lst[1], lst[2], lst[3], lst[4], lst[5], case=lst[6])
        return model


    def add_node(self, name:str, X: float, Y: float):
        super().add_node(name, X, Y, 0)


    def add_member(self, name: str, node_1: str, node_2:str , material: str, section: str) -> None:
        n1 = self.nodes[node_1]
        n2 = self.nodes[node_2]
        self.members[name] = Member2D(self, name, n1, n2, material, section)
        self.solution = None


    def add_member_uniform_load(self, name: str, direction: str, value: float, case: str="Case_1") -> None:
        self.add_member_dist_load(name, direction, value, value, case=case)

    def def_support(self, node_name: str, support_DX: bool, support_DY: bool, support_RZ: bool):
        super().def_support(node_name, support_DX, support_DY, True, True, True, support_RZ)


    def add_rectangular_section(self, nombre: str, b: float, h: float, c=0):
        if nombre in self.sections:
            raise NameError(f"Error: section name '{nombre}' already exists.")
        self.sections[nombre] = RectangularSection(self, nombre, b, h, c)
        self.solution = None


    # FOR THIS METHOD TO WORK ITS VERY IMPORTANT FOR THE 
    # PILAR AND BEAM MACROS TO BE ACCORDING TO THE SECTION
    # NAMING CONSTANTS DESCRIBED ABOVE, FOR PROPPER NAMING,
    # USE {BEAM + "_1"} AS SECTION NAME 
    def size_all(self, combo):
        for mem in list(self.members):
            beam = self.members[mem]
            beam.area_long = {}
            if beam.section.name.startswith(PILAR):
                for n in [1, 2]:
                    area = beam.get_areas_long(combo, n)
                    if n == 1:
                        beam.area_long["support_1"] = {"compression" : area[0],
                                                "tension" : area[1]}
                    elif n == 2:
                        beam.area_long["support_2"] = {"compression" : area[0],
                                                "tension" : area[1]}
            elif beam.section.name.startswith(BEAM):
                for n in [1, 2, 3]:
                    area = beam.get_areas_long(combo, n)
                    if n == 1:
                        beam.area_long["support_1"] = {"compression" : area[0],
                                                "tension" : area[1]}
                    elif n == 2:
                        beam.area_long["support_2"] = {"compression" : area[0],
                                                "tension" : area[1]}
                    else:
                        beam.area_long["midspan"] = {"compression" : area[0],
                                                "tension" : area[1]}

    
    # SAVE DIAGRAMS AS PNG
    def print_model(self, combo, nombre, diagram, scale):
        visor = Renderer(self)
        visor.combo_name = combo
        visor.diagram_scale = scale
        visor.member_diagrams = diagram
        visor.render_loads = False
        visor.annotation_size = 0.05
        visor.theme = "print"
        visor.screenshot(nombre + ".png", interact=False, reset_camera=True)


    def print_cortantes(self, combo, nombre, scale=5):
        self.print_model(combo, nombre, "Fy", scale)


    def print_axiles(self, combo, nombre, scale=5):
        self.print_model(combo, nombre, "Fx", scale)


    def print_momentos(self, combo, nombre, scale=5):
        self.print_model(combo, nombre, "Mz", scale)


    # SHOW DIAGRAMAS 
    def show_model(self, combo:str, diagram:str, scale):
        visor = Renderer(self)
        visor.combo_name = combo
        visor.diagram_scale = scale
        visor.member_diagrams = diagram
        visor.render_loads = False
        visor.annotation_size = 0.05
        visor.theme = "print"
        visor.render_model()

    def show_cortantes(self, combo:str, scale=5):
        self.show_model(combo, "Fy", scale)

    def show_axiles(self, combo:str, scale=5):
        self.show_model(combo, "Fx", scale)

    def show_momentos(self, combo:str, scale=5):
        self.show_model(combo, "Mz", scale)

#CUSTOM MEMBER CLASS
class Member2D(PhysMember):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.area_long = {}
        self.area_trans = {}


    def get_axial_x(self, value: float, combo: str) -> float:
        return brentq(lambda x: self.axial(x, combo) - value, 0, self.L)


    def get_shear_x(self, value: float, combo: str) -> float:
        return brentq(lambda x: self.shear("Fy", x, combo) - value, 0, self.L)


    def get_moment_x(self, value: float, combo: str) -> float:
        return brentq(lambda x: self.moment("Mz", x) - value, 0, self.L)


    def get_areas_long(self, combo: str, option=3) -> list[float]:
        Med = abs(self.__get_med(combo, option))
        Ned = abs(self.axial(0, combo)) #Kn
        h = self.section.h * 100 #cm
        b = self.section.b * 100 #cm
        c = self.section.c #cm
        d = self.section.d #cm
        d_d2 = self.section.d_d2 # cm
        e0 = Med / Ned

        if e0 <= d_d2 / 2:
            out = self.__compresion_compuesta(abs(Med), Ned, h, b, d, d_d2, c, e0)
        else:
            out = self.__flexion_compuesta(abs(Med), Ned, h, b, d, d_d2, e0)
        return out


    def __get_med(beam, combo: str, option: int) -> float:
        if option == 1:
            Med = beam.moment("Mz", 0, combo) * 100 #kn cm
        elif option == 2:
            Med = beam.moment("Mz", beam.L(), combo) * 100 #kn cm
        else:
            mom_1 = beam.moment("Mz", 0, combo)
            mom_2 = beam.moment("Mz", beam.L(), combo)
            if mom_1 == beam.max_moment("Mz", combo) or mom_2 == beam.max_moment("Mz", combo):
                Med = beam.min_moment("Mz", combo) * 100 #kn cm
            else:
                Med = beam.max_moment("Mz", combo) * 100 #kn cm
        return Med

    @staticmethod
    def __compresion_compuesta(Med, Ned, h, b, d, d_d2, c, e0):
        e = d_d2 / 2 - e0
        area = []
        y = c + sqrt(c**2 + (Ned * e) / (0.5 * b * FCD))
        us2 = Ned - FCD * b * y
        if y > h:
            area.append(((Ned - b * h * FCD) / 2 - Med / d_d2) / FYD)
            area.append(((Ned - b * h * FCD) / 2 + Med / d_d2) / FYD)
        else:
            area.append(0)
            area.append(max(0, us2 / FYD))
        return area
    
    @staticmethod
    def __flexion_compuesta(Med, Ned, h, b, d, d_d2, e0) -> list[float]:
        e = e0 + d_d2 / 2
        Med = Ned * e
        Mlim = 0.375 * b * d**2 * FCD
        area = []
        if Med < Mlim:
            area.append(0)
            y = d * (1 - sqrt(1 - (Ned * e) / (0.5 * b * d**2 * FCD)))
            us1 = FCD * b * y - Ned
            area.append(us1 / FYD)
        else:
            us2 = (Ned * e - Mlim) / d_d2
            area.append(us2 / FYD)
            us1 = 0.5 * b * d * FCD + us2 - Ned
            area.append(us1 / FYD)
        return area


    def get_rebar_s(self, combo: str, area: float) -> float:
        c = self.section.c
        d = self.section.d
        z = 0.9 * d
        fywk = 0.8 * FYD_2
        Vrd = self.__get_vrd(combo)
        s = (area * z * fywk) / Vrd
        return s


    def get_rebar_a(self, combo: str, s: float) -> float:
        c = self.section.c
        d = self.section.d
        z = 0.9 * d
        fywk = 0.8 * FYD_2
        Vrd = self.__get_vrd(combo)
        A = (s * Vrd) / (z * fywk)
        return A


    def get_max_s(self) -> float:
        a = 30.0
        b = 0.75 * self.section.d
        return (min(a, b))

    def __get_vrd(self, combo: str) -> float:
        vmin = abs(self.min_shear("Fy", combo))
        vmax = self.max_shear("Fy", combo)
        return max(vmin, vmax)


# CUSTOM SECTION CLASS
class RectangularSection(Section):
    def __init__(self, model, name: str, b: float, h: float, c: float):
        A = b * h
        Iy = h * b**3 / 12
        Iz = b * h**3 / 12
        super().__init__(model, name, A, Iy, Iz, 1)
        self.c = c # cm
        self.b = b # m
        self.h = h # m
        self.d = h * 100 - c # cm
        self.d_d2 = h * 100 - 2 * c # cm
        self.w = b * 100 * (h * 100)**2 / 6 # cm







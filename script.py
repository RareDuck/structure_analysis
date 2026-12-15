#!/usr/bin/env python3
"""Importa un pórtico de AutoCAD y genera un PDF: tres diagramas globales y una ficha por barra.

Uso: ./script.py ESTRUCTURA_1.txt
     ./script.py PORTICO_1.txt -o informe.pdf --recubrimiento 3.5
Colocar este archivo junto a calculo.py. Solo importar TXT de confianza:
autocad_import ejecuta el contenido mediante exec().
"""
import argparse
import ast
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')  # No necesita abrir una ventana gráfica.
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, Circle
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
import numpy as np

COMBO = 'RIGIDEZ'
FACTORES = {'concarga': 1.35, 'sobrecarga': 1.5}

# Estilo aprobado de los diagramas GLOBALES (grosores, textos y offsets en pt).
# Los tres comparten las líneas de M; las escalas se conservan por separado.
ESTILO_DIAGRAMAS = {
    'structure': 0.30, 'outline': 0.20, 'connector': 0.10,
    'font': 8, 'offset': 7, 'endOffset': 8, 'decimals': 2,
    'opacity': 0.15, 'fill': True, 'ends': True, 'extrema': True,
    'zeros': False, 'dots': 0.5, 'supports': True, 'background': False,
    'invert': False, 'colors': 'gris',
}
DIAGRAMAS = {
    'M': dict(ESTILO_DIAGRAMAS, scale=1.05, font=6),  # Solo momentos globales.
    'V': dict(ESTILO_DIAGRAMAS, scale=1.00),
    'N': dict(ESTILO_DIAGRAMAS, scale=1.00),
}


def numero(value):
    """Formato de esfuerzos, conservando el signo de PyNite."""
    return f'{0 if abs(value) < .005 else value:.2f}'.replace('.', ',')


def xy(node):
    return np.array([node.X, node.Y], dtype=float)


def geometria(member):
    a, b = xy(member.i_node), xy(member.j_node)
    L = float(member.L())
    if L <= 0:
        raise ValueError(f'Barra {member.name} de longitud nula')
    t = (b - a) / L
    return a, b, L, t, np.array([-t[1], t[0]])


def marco(model):
    points = np.array([xy(n) for n in model.nodes.values()])
    if not len(points) or not model.members:
        raise ValueError('El modelo no contiene barras y nodos.')
    lo, hi = points.min(axis=0), points.max(axis=0)
    span = max(float(np.max(hi - lo)), .01)
    shortest = min(float(m.L()) for m in model.members.values())
    return lo, hi, span, shortest


def pagina(model, path, title, subtitle, page, footer):
    lo, hi, span, shortest = marco(model)
    # Todos los diagramas globales se imprimen en A4 vertical.
    fig = plt.figure(figsize=(210/25.4, 297/25.4), facecolor='white')
    fig.text(.075, .970, 'CÁLCULO ESTRUCTURAL  /  PÓRTICOS 2D', fontsize=9, weight='bold', color='#526276')
    fig.text(.075, .935, title, fontsize=23, weight='bold', color='#172b40')
    fig.text(.075, .902, f'{path.stem}  ·  {subtitle}', fontsize=10, color='#526276')
    fig.add_artist(Line2D([.075, .925], [.885, .885], transform=fig.transFigure, color='#b6c4d2', lw=.8))
    ax = fig.add_axes([.03, .068, .94, .806])
    ax.set_aspect('equal', adjustable='box')
    pad = max(span * .012, shortest * .05)
    ax.set_xlim(lo[0] - pad, hi[0] + pad)
    ax.set_ylim(lo[1] - pad, hi[1] + pad)
    # Sin ejes, cuadrículas, nombres ni letras dentro del dibujo.
    ax.set_axis_off()
    fig.text(.075, .047, footer, fontsize=8, color='#526276', linespacing=1.45)
    fig.add_artist(Line2D([.075, .925], [.035, .035], transform=fig.transFigure, color='#b6c4d2', lw=.8))
    fig.text(.075, .015, 'RIGIDEZ · 1,35 concarga + 1,50 sobrecarga · análisis lineal', fontsize=8, color='#526276')
    fig.text(.925, .015, f'{page:02d} / {3 + len(model.members):02d}', ha='right', fontsize=9, weight='bold', color='#172b40')
    return fig, ax


def dibujar_ejes(ax, model, cfg):
    """Dibuja solo la geometría, los puntos y los empotramientos."""
    _, _, _, shortest = marco(model)
    for m in model.members.values():
        a, b, _, _, _ = geometria(m)
        ax.plot([a[0], b[0]], [a[1], b[1]], color='#151515',
                lw=cfg['structure'], zorder=3)
    for node in model.nodes.values():
        x, y = xy(node)
        if cfg['dots'] > 0:
            ax.plot(x, y, marker='o', markersize=2*cfg['dots'],
                    markeredgewidth=0, color='#151515', zorder=5)
        if not cfg['supports']:
            continue
        dx, dy, rz = (bool(getattr(node, 'support_'+k, False))
                      for k in ('DX', 'DY', 'RZ'))
        r = shortest * .06
        if dx and dy and rz:
            ax.plot([x-r, x+r], [y, y], color='#151515',
                    lw=cfg['structure'], zorder=5)
            if cfg['connector'] > 0:
                for k in np.linspace(-r, r, 5):
                    ax.plot([x+k, x+k-r*.4], [y, y-r*.55], color='#151515',
                            lw=cfg['connector'], zorder=5)
        # No se inventan símbolos para restricciones parciales.


def muestras(member, kind, combo):
    L = float(member.L())
    xx = list(np.linspace(0, L, 251))
    # Incluye ambos lados de cargas puntuales si PyNite expone PtLoads.
    for load in getattr(member, 'PtLoads', []):
        x = float(load[2])
        if 0 < x < L:
            eps = max(L * 1e-8, 1e-10)
            xx.extend([max(0,x-eps), x, min(L,x+eps)])
    for load in getattr(member, 'DistLoads', []):
        for x in load[3:5]:
            if 0 <= float(x) <= L:
                xx.append(float(x))
    xx = np.array(sorted(set(xx)))
    if kind == 'M':
        yy = [member.moment('Mz', float(x), combo) for x in xx]
    elif kind == 'V':
        yy = [member.shear('Fy', float(x), combo) for x in xx]
    else:
        yy = [member.axial(float(x), combo) for x in xx]
    yy = np.asarray(yy, dtype=float)
    if not np.all(np.isfinite(yy)):
        raise ValueError(f'Esfuerzos no finitos en {member.name}')
    return xx, yy


def pagina_esfuerzos(model, path, kind, page):
    labels = {'M': ('Momentos flectores', 'Mz [kN·m]'),
              'V': ('Esfuerzos cortantes', 'Fy [kN]'),
              'N': ('Esfuerzos axiles', 'N [kN]')}
    title, unit = labels[kind]
    cfg = DIAGRAMAS[kind]
    fig, ax = pagina(model, path, title, unit, page,
                     'Signos locales de PyNite. Escala de esfuerzos gráfica, no geométrica.')
    data = {name: muestras(m, kind, COMBO) for name, m in model.members.items()}
    maximum = max(float(np.max(np.abs(v))) for _, v in data.values())
    lo, hi, span, shortest = marco(model)
    scale = .31 * shortest * cfg['scale'] / maximum if maximum > 1e-10 else 0.
    if cfg['invert']:
        scale = -scale
    bounds = [lo, hi]
    for name, m in model.members.items():
        a, b, L, t, n = geometria(m)
        # Mz usa los ejes locales de PyNite, no la normal i->j arbitraria.
        # En vigas horizontales +y local apunta arriba en ambos sentidos.
        if kind == 'M':
            n = np.asarray(m.T()[1, :2], dtype=float)
        xx, yy = data[name]
        # Interpolar los cruces por cero para cerrar los rellenos exactamente.
        cross = np.flatnonzero(yy[:-1] * yy[1:] < 0)
        zeros = [xx[i] - yy[i]*(xx[i+1]-xx[i])/(yy[i+1]-yy[i]) for i in cross]
        if zeros:
            x2 = np.array(sorted(set(xx.tolist() + zeros)))
            yy = np.interp(x2, xx, yy); xx = x2
        base = a + xx[:,None] * t
        off = base + (yy*scale)[:,None]*n
        bounds.extend([off.min(axis=0), off.max(axis=0)])
        if cfg['fill']:
            if cfg['colors'] == 'gris':
                ax.fill(np.r_[base[:,0],off[::-1,0]], np.r_[base[:,1],off[::-1,1]],
                        color='#555555', alpha=cfg['opacity'], lw=0, zorder=1)
            else:
                for sign, color in [(1,'#198060'),(-1,'#b74343')]:
                    edge = base + (np.maximum(sign*yy,0)*sign*scale)[:,None]*n
                    ax.fill(np.r_[base[:,0],edge[::-1,0]], np.r_[base[:,1],edge[::-1,1]],
                            color=color, alpha=cfg['opacity'], lw=0, zorder=1)
        if cfg['colors'] == 'gris':
            ax.plot(off[:,0],off[:,1],color='#333333',lw=cfg['outline'],zorder=2)
        else:
            for sign,color in [(1,'#198060'),(-1,'#b74343')]:
                edge=np.where((sign*yy>=-1e-10)[:,None],off,np.nan)
                ax.plot(edge[:,0],edge[:,1],color=color,lw=cfg['outline'],zorder=2)
        # Un valor central si el esfuerzo es constante; extremos y extremos interiores si no.
        threshold = .5*10**(-cfg['decimals'])
        constant = np.ptp(yy) < max(1e-10, maximum*1e-9)
        if constant:
            candidates = [int(np.argmin(np.abs(xx-L/2)))] if cfg['ends'] or cfg['extrema'] else []
        else:
            candidates = [0,len(xx)-1] if cfg['ends'] else []
            if cfg['extrema']:
                candidates += [k for k in (int(np.argmax(yy)),int(np.argmin(yy)))
                               if 0 < k < len(xx)-1]
        chosen = []
        for k in candidates:
            if k in chosen or (not cfg['zeros'] and abs(yy[k]) < threshold):
                continue
            chosen.append(k)
        for k in chosen:
            direction = 1 if yy[k]>=0 else -1
            if cfg['invert']:
                direction *= -1
            shift = (t * (cfg['endOffset'] if k==0 else -cfg['endOffset'] if k==len(xx)-1 else 0)
                     + n*direction*cfg['offset'])
            value = 0. if abs(yy[k]) < threshold else yy[k]
            text = f"{value:.{cfg['decimals']}f}".replace('.', ',')
            bbox = dict(fc='white',ec='none',alpha=.93,pad=.45) if cfg['background'] else None
            ax.annotate(text, off[k], xytext=tuple(shift), textcoords='offset points',
                        ha='center', va='center', fontsize=cfg['font'], color='#111111',
                        zorder=7,bbox=bbox)
        if cfg['connector'] > 0:
            for k in [0,-1]:
                ax.plot([base[k,0],off[k,0]],[base[k,1],off[k,1]],
                        color='#555555',lw=cfg['connector'],zorder=2)
    dibujar_ejes(ax, model, cfg)
    # Encuadrar geometría, curvas y símbolos, con margen físico para cifras.
    points = np.asarray(bounds)
    pad = max(shortest*.045, span*.008)
    low = points.min(axis=0)-pad
    high = points.max(axis=0)+pad
    # Los empotramientos pueden sobresalir ligeramente de los ejes.
    for node in model.nodes.values():
        if all(getattr(node, 'support_'+k, False) for k in ('DX','DY','RZ')):
            x, y = xy(node)
            r = shortest*.06
            low = np.minimum(low, [x-r*1.4-pad, y-r*.55-pad])
            high = np.maximum(high, [x+r+pad, y+pad])
    ax.set_xlim(low[0],high[0]);ax.set_ylim(low[1],high[1])
    encuadrar_global(ax)
    if kind == 'M':
        separar_cifras_momentos(ax)
    return fig


def separar_cifras_momentos(ax):
    """Separa etiquetas próximas sin cambiar sus valores ni la geometría.

    Conserva los offsets iniciales cuando caben. Busca el menor desplazamiento
    posible para las demás y mantiene cada cifra dentro de la zona imprimible.
    """
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    unit = fig.dpi / 72
    reserved = ax.get_position(original=True).transformed(fig.transFigure)
    reserved = reserved.padded(-2 * unit)
    placed = []
    # Desplazamientos en puntos, ordenados por distancia al lugar original.
    offsets = sorted(((dx, dy) for dx in range(-24, 25, 2)
                      for dy in range(-24, 25, 2)),
                     key=lambda d: (d[0]**2+d[1]**2, abs(d[1]), abs(d[0])))
    for label in list(ax.texts):
        if not hasattr(label, 'xy') or not label.get_text():
            continue
        start = np.asarray(label.get_position(), dtype=float)
        for dx, dy in offsets:
            label.set_position(tuple(start + [dx, dy]))
            box = label.get_window_extent(renderer).padded(.65 * unit)
            if (reserved.contains(*box.min) and reserved.contains(*box.max)
                    and not any(box.overlaps(other) for other in placed)):
                placed.append(box)
                break
        else:
            label.set_position(tuple(start))
            placed.append(label.get_window_extent(renderer).padded(.65 * unit))


def encuadrar_global(ax):
    """Mantiene las proporciones y reserva espacio para las cifras del diagrama."""
    fig = ax.figure
    for _ in range(20):
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        reserved = ax.get_position(original=True).transformed(fig.transFigure)
        boxes = [text.get_window_extent(renderer) for text in ax.texts
                 if text.get_visible() and text.get_text()]
        if not boxes:
            return
        guard = 3*fig.dpi/72
        left = max(0., reserved.x0+guard-min(b.x0 for b in boxes))
        right = max(0., max(b.x1 for b in boxes)-reserved.x1+guard)
        bottom = max(0., reserved.y0+guard-min(b.y0 for b in boxes))
        top = max(0., max(b.y1 for b in boxes)-reserved.y1+guard)
        if max(left,right,bottom,top) < .3:
            return
        x0,x1 = ax.get_xlim(); y0,y1 = ax.get_ylim()
        actual = ax.get_window_extent(renderer)
        sx = (x1-x0)/actual.width; sy = (y1-y0)/actual.height
        ax.set_xlim(x0-1.3*left*sx,x1+1.3*right*sx)
        ax.set_ylim(y0-1.3*bottom*sy,y1+1.3*top*sy)


def validar_archivo(path):
    """Lee solo literales y las constantes BASE/UNION. Comprueba casos de carga antes de exec."""
    env={}
    class Sustituir(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id in env:
                return ast.copy_location(ast.parse(repr(env[node.id]),mode='eval').body,node)
            return node
    for stmt in ast.parse(path.read_text(encoding='utf-8-sig')).body:
        if not isinstance(stmt,ast.Assign) or len(stmt.targets)!=1 or not isinstance(stmt.targets[0],ast.Name):
            raise ValueError('El TXT debe contener únicamente asignaciones literales del exportador.')
        env[stmt.targets[0].id]=ast.literal_eval(Sustituir().visit(stmt.value))
    data=env['parse']
    # La clase original requiere estas claves; un archivo sin cargas puede declararlas vacías.
    nodal=data['node_loads']; member=data['member_loads']
    cases={row[-1] for group in (nodal,member['point'],member['distributed']) for row in group.values()}
    unknown=cases-FACTORES.keys()
    if unknown:
        raise ValueError('Casos de carga no incluidos en RIGIDEZ: '+', '.join(sorted(unknown)))
    missing=set(data['nodes'])-set(data['supports'])
    if missing:
        raise ValueError('Faltan restricciones 2D (UNION o BASE) para: '+', '.join(sorted(missing)))
    return data


# Maquetación aprobada. Todas las coordenadas están en mm desde arriba a la izquierda.
LAYOUTS = {
    'viga': {'titulo':[12,10,186,12], 'datos':[12,24,186,15],
             'armado':[11.5,43.3,187.2,24.2], 'calculo':[12.1,73.9,52.3,80],
             'cortante':[11.9,159.6,52,24], 'portico':[12.1,188.8,25,40.2],
             'momentos':[76,227,128,62]},
    'pilar': {'titulo':[12,10,186,12], 'datos':[12,24,186,15],
              'armado':[12,45,65,114], 'calculo':[12,162.8,63.6,85.1],
              'cortante':[11.6,252.3,63.6,26.2], 'portico':[80.2,45.3,29,44]}
}
# Tamaño y posición del diagrama de momentos de la ficha de viga, en mm.
# [x desde izquierda, y desde arriba, ancho, alto].
CAJA_MOMENTOS_VIGA = LAYOUTS['viga']['momentos']
FONT_PT = 9
OMITIR = False
GROSOR_MM = {'viga':8, 'pilar':8}
DISTANCIA_MM = 1
S_VIGA = 15.0  # Parámetro de cálculo indicado por el usuario, cm.
INK, RED, GREEN = '#242a31', '#a83c36', '#19735a'
GREY = '#bcc2ca'


def fmt(value):
    if value is None:
        return '—'
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('Resultado no finito')
    return numero(value)


def tipo_barra(member, lib):
    if member.section.name.startswith(lib.PILAR):
        return 'pilar'
    if member.section.name.startswith(lib.BEAM):
        return 'viga'
    raise ValueError(f'{member.name}: sección {member.section.name} no clasificada como VIGA o PILAR')


def datos_longitudinales(member, combo, option, lib):
    """Reproduce las expresiones de calculo.py, sin corregir sus fórmulas.

    Los resultados de áreas se contrastan con get_areas_long().
    CC devuelve [As1, As2] y FC devuelve [As2, As1].
    En la tabla se distingue una variable no calculada (None) de un cero real.
    """
    # Usa el selector original (incluye exactamente su criterio de máximos).
    Med = abs(member._Member2D__get_med(combo, option))
    Ned = abs(member.axial(0, combo))
    h = member.section.h * 100
    b = member.section.b * 100
    c = member.section.c
    d = member.section.d
    d_d2 = member.section.d_d2
    FCD, FYD = lib.FCD, lib.FYD
    result = dict(Ned=Ned, Med=Med, e0=None, e=None, Medp=None, Mlim=None,
                  Us1=None, Us2=None, As1=None, As2=None, y=None,
                  areas=None, error=None, regimen=None)
    try:
        if Ned == 0:
            raise ZeroDivisionError('Ned = 0; calculo.py no define este caso')
        e0 = Med / Ned
        if not math.isfinite(float(e0)):
            raise ValueError('Excentricidad no finita')
        result['e0'] = e0
        if e0 <= d_d2 / 2:
            # __compresion_compuesta: expresiones originales.
            result['regimen'] = 'compresión compuesta'
            e = d_d2 / 2 - e0
            result.update(e=e, Medp=e * Ned)
            y = c + math.sqrt(c**2 + (Ned * e) / (0.5 * b * FCD))
            us2 = Ned - FCD * b * y
            if y > h:
                # Nueva rama de calculo.py: ambas caras a compresión.
                us1 = (Ned - b * h * FCD) / 2 - Med / d_d2
                us2 = (Ned - b * h * FCD) / 2 + Med / d_d2
                area = [us1 / FYD, us2 / FYD]
            else:
                us1 = 0
                # Igual que calculo.py: conservar Us2 con signo y limitar As2 a cero.
                area = [0, max(0, us2 / FYD)]
            result.update(y=y, Us1=us1, Us2=us2, As1=area[0], As2=area[1])
        else:
            # Mantener Med original y calcular M'Ed como variable independiente.
            result['regimen'] = 'flexión compuesta'
            e = e0 + d_d2 / 2
            Medp = e * Ned
            Mlim = 0.375 * b * d**2 * FCD
            result.update(e=e, Medp=Medp, Mlim=Mlim)
            if Medp < Mlim:
                y = d * (1 - math.sqrt(1 - (Ned * e) / (0.5 * b * d**2 * FCD)))
                us1 = FCD * b * y - Ned
                area = [0, us1 / FYD]
                result.update(y=y, Us1=us1, As1=area[1], As2=area[0])
            else:
                us2 = (Ned * e - Mlim) / d_d2
                us1 = 0.5 * b * d * FCD + us2 - Ned
                area = [us2 / FYD, us1 / FYD]
                result.update(Us2=us2, Us1=us1, As2=area[0], As1=area[1])
        original = list(member.get_areas_long(combo, option))
        if len(original) != 2 or not np.allclose(original, area, rtol=1e-10, atol=1e-10):
            raise RuntimeError(f'{member.name}: calculo.py ha cambiado respecto a las fórmulas copiadas; revisar antes de generar el informe.')
        if not all(math.isfinite(float(v)) for v in original):
            raise ValueError('Área no finita')
        result['areas'] = original
        if any(v < 0 for v in original):
            result['error'] = 'Área negativa devuelta por calculo.py; revisar.'
    except (ArithmeticError, ValueError) as exc:
        result['error'] = f'Error de dimensionado: {exc}'
    return result


def calcular_armados(model, lib):
    results = {}
    for name, member in model.members.items():
        tipo = tipo_barra(member, lib)
        # size_all() de calculo.py: pilares 1/2, vigas 1/2/3.
        # En las fichas, orden físico base/cabeza y apoyo 1/vano/apoyo 2.
        if tipo == 'viga':
            spec = [(1, 'support_1', 'Ap. 1'), (3, 'midspan', 'Vano'),
                    (2, 'support_2', 'Ap. 2')]
        else:
            if member.i_node.Y <= member.j_node.Y:
                spec = [(1, 'support_1', 'Base'), (2, 'support_2', 'Cabeza')]
            else:
                spec = [(2, 'support_2', 'Base'), (1, 'support_1', 'Cabeza')]
        zones = []
        for opt, key, label in spec:
            zone = datos_longitudinales(member, COMBO, opt, lib)
            zone.update(option=opt, key=key, label=label)
            zones.append(zone)
        # Se llama al método original, no a una fórmula alternativa.
        if tipo == 'pilar':
            if not hasattr(member, 'get_max_s'):
                raise AttributeError(f'{name}: falta Member2D.get_max_s() en tu calculo.py actualizado.')
            try:
                s = float(member.get_max_s())
            except AttributeError as exc:
                raise AttributeError(f'{name}: get_max_s() no puede acceder a sus atributos; comprueba self.d frente a self.section.d en calculo.py.') from exc
        else:
            s = S_VIGA
        if not math.isfinite(s) or s <= 0:
            raise ValueError(f'{name}: separación de cálculo inválida: {s}')
        Vrd = member._Member2D__get_vrd(COMBO)
        Asw = member.get_rebar_a(COMBO, s)
        if not all(math.isfinite(float(v)) for v in (Vrd, Asw)):
            raise ValueError(f'{name}: armado transversal no finito')
        results[name] = dict(tipo=tipo, zones=zones, s=s, Vrd=Vrd, Asw=Asw)
    # Contraste adicional con size_all() de la biblioteca, no solo con
    # get_areas_long(). Si una zona no se pudo calcular, size_all() podría
    # abortar el modelo entero: se conservan los resultados parciales verificados.
    if all(z['areas'] is not None for r in results.values() for z in r['zones']):
        model.size_all(COMBO)
        for name, result in results.items():
            stored = model.members[name].area_long
            expected = {z['key'] for z in result['zones']}
            if set(stored) != expected:
                raise RuntimeError(f'{name}: claves de size_all() incompatibles: {set(stored)}; esperadas {expected}')
            for zone in result['zones']:
                a = stored[zone['key']]
                actual = [a['compression'], a['tension']]
                if not np.allclose(actual, zone['areas'], rtol=1e-10, atol=1e-10):
                    raise RuntimeError(f'{name}: resultados de size_all() distintos en {zone["key"]}')
                zone['areas'] = actual
    return results


class Hoja:
    """Dibujo en milímetros; tipografía en puntos, independiente del cuadro."""
    def __init__(self):
        self.fig = plt.figure(figsize=(210/25.4,297/25.4), facecolor='white')
        self.ax = self.fig.add_axes([0,0,1,1], xlim=(0,210), ylim=(297,0))
        self.ax.set_aspect('equal')
        self.ax.axis('off')
    def text(self, x, y, s, size=9, align='left', bold=False, color=INK, rotation=0):
        self.ax.text(x,y,str(s),fontsize=size,ha=align,va='baseline',
                     weight='bold' if bold else 'normal',color=color,rotation=rotation,
                     rotation_mode='anchor', clip_on=False, zorder=5)
    def line(self,x1,y1,x2,y2,c=INK,t=.3):
        self.ax.plot([x1,x2],[y1,y2],color=c,lw=t*72/25.4,solid_capstyle='round',zorder=3)
    def rect(self,x,y,w,h,fill='none',stroke='none',t=.3):
        self.ax.add_patch(Rectangle((x,y),w,h,facecolor=fill,edgecolor=stroke,lw=t*72/25.4,zorder=1))


def text_width_mm(value, size=FONT_PT, bold=False):
    if not str(value): return 0
    path = TextPath((0,0),str(value),size=size,
                    prop=FontProperties(weight='bold' if bold else 'normal'))
    return path.get_extents().width * 25.4/72


def tabla_longitudinal(H, box, zones, beam):
    x,y,w,h=box
    rows=[('NEd','kN','Ned'),('MEd','kN·cm','Med'),('e₀','cm','e0'),('e','cm','e'),
          ('y','cm','y'),('M′Ed','kN·cm','Medp'),('Mlim','kN·cm','Mlim'),
          ('Us1','kN','Us1'),('Us2','kN','Us2'),('As1','cm²','As1'),('As2','cm²','As2')]
    if OMITIR:
        rows=[r for r in rows if any(z[r[2]] is not None for z in zones)]
    heads=[z['label'] for z in zones]
    # El régimen procede de la rama efectivamente utilizada en datos_longitudinales.
    # Abreviaturas solo de presentación; no se modifica la clasificación.
    abreviaturas = {'flexión compuesta': 'FC', 'compresión compuesta': 'CC'}
    regimes=[abreviaturas.get(z['regimen'], '—') for z in zones]
    label_w=max([text_width_mm('Régimen')]+[text_width_mm(r[0]) for r in rows])+3
    label_w=max(label_w,max((text_width_mm(r[1],7)+3 for r in rows),default=0),15 if beam else 24)
    widths=[max([text_width_mm(hd,bold=True)]+[text_width_mm(fmt(z[r[2]])) for r in rows]
                +[text_width_mm(rg)])+2.4
            for hd,z,rg in zip(heads,zones,regimes)]
    target=max(w,label_w+sum(widths),text_width_mm('ARMADURA LONGITUDINAL',9.35,True)+1)
    extra=target-label_w-sum(widths)
    widths=[v+extra/len(widths) for v in widths]
    if x+target>207:
        raise ValueError('La tabla no cabe en A4 manteniendo 9 pt; revisar magnitudes.')
    w=target
    # Compacta únicamente los espacios entre filas, no la tipografía.
    # En la viga, 14 + 7.2 + 11*5.5 = 81.7 mm: termina antes de M.
    hh=7; th=7; regime_h=7.2
    rh=max(5.5,(h-th-hh-regime_h)/max(1,len(rows)))
    H.text(x,y+4.3,'ARMADURA LONGITUDINAL',9.35,bold=True)
    H.rect(x,y+th,w,hh,'#edf0f3')
    H.text(x+1,y+th+4.5,'Var.' if beam else 'Variable',FONT_PT,bold=True)
    centers=[]; cursor=x+label_w
    for hd,cw in zip(heads,widths):
        centers.append(cursor+cw/2);cursor+=cw
        H.text(centers[-1],y+th+4.5,hd,FONT_PT,'center',True)
    yy=y+th+hh
    H.line(x,yy,x+w,yy,GREY,.18)
    H.text(x+1,yy+regime_h/2+1,'Régimen',FONT_PT)
    for cx,regime in zip(centers,regimes):
        H.text(cx,yy+regime_h/2+1,regime,FONT_PT,'center',False,
               '#888888' if regime=='—' else INK)
    yy+=regime_h
    for label,unit,key in rows:
        H.line(x,yy,x+w,yy,GREY,.18)
        H.text(x+1,yy+2.7,label,FONT_PT)
        H.text(x+1,yy+4.95,unit,7,color='#65707b')
        for cx,z in zip(centers,zones):
            val=z[key]
            H.text(cx,yy+rh/2+1.0,fmt(val),FONT_PT,'center',False,
                   '#888888' if val is None else RED if key.startswith('As') and val<0 else INK)
        yy+=rh
    H.line(x,yy,x+w,yy,GREY,.3)
    return yy


def tabla_transversal(H, box, result):
    x,y,w,h=box
    title='ARMADURA TRANSVERSAL'
    w=max(w,text_width_mm(title,9.35,True)+1)
    H.text(x,y+4.3,title,9.35,bold=True)
    for i,(label,value) in enumerate([('Vrd',fmt(result['Vrd'])+' kN'),
                                      ('Asw',fmt(result['Asw'])+' cm²'),
                                      ('s' if result['tipo']=='viga' else 's máx.',fmt(result['s'])+' cm')]):
        yy=y+10.5+i*5.5
        H.text(x,yy,label,FONT_PT,bold=True)
        H.text(x+w,yy,value,FONT_PT,'right')
        H.line(x,yy+1,x+w,yy+1,GREY,.18)


def caras_armado_pilar(member, zone, combo=COMBO):
    """Devuelve las variables (izquierda, derecha) de cada sección extrema.

    Mz de PyNite positivo: tracción de flexión en +y local. Se conserva
    el signo del momento solo para dibujar; las áreas y tablas no cambian.
    En CC As2 corresponde al lado más comprimido; As1 al opuesto.
    En Mz = 0 el lado no está determinado: se conserva el orden convencional.
    """
    station = 0.0 if zone['option'] == 1 else float(member.L())
    moment = float(member.moment('Mz', station, combo))
    # La fila 1 de T es el eje +y local expresado en coordenadas globales.
    local_y_x = float(member.T()[1, 0])
    if not math.isfinite(moment) or not math.isfinite(local_y_x):
        raise ValueError(f'{member.name}: momento o eje local no finito')
    return ('As2', 'As1') if moment * local_y_x > 0 else ('As1', 'As2')


def esquema_armado(H, box, member, result):
    x,y,w,h=box; beam=result['tipo']=='viga'; gap=DISTANCIA_MM
    zones=result['zones']
    def atext(z, key):
        return fmt(z[key])
    if beam:
        l=x+1; r=x+w-1; span=r-l
        thick=GROSOR_MM['viga']; top=y+9; bottom=top+thick
        H.text(x+w/2,y+3,'ESQUEMA DE ARMADO · cm²',9,'center',True)
        H.rect(l,top,span,thick,'#f1f3f5','#626e79',.3)
        ins=.55
        H.line(l+.6,top+ins,l+span*.27,top+ins,RED,.65)
        H.line(r-span*.27,top+ins,r-.6,top+ins,RED,.65)
        H.line(l+span*.31,bottom-ins,r-span*.31,bottom-ins,GREEN,.65)
        for j,(cx,label,z) in enumerate(zip([l+span*.135,x+w/2,r-span*.135],['Apoyo 1','Vano','Apoyo 2'],zones)):
            # En CC las posiciones son As1/As2, no tracción/compresión.
            # No se deduce una cara física del signo: esquema orientativo.
            a=z['areas']
            if z['regimen'] == 'compresión compuesta':
                val=f'As1 {atext(z, "As1")} / As2 {atext(z, "As2")}'
            else:
                tension=fmt(a[1]) if a is not None else '—'
                compression=fmt(a[0]) if a is not None else '—'
                val=f'At {tension}'
                if a is None or a[0]!=0: val+=f' / Ac {compression}'
            H.text(cx,top-gap if j!=1 else bottom+gap+2.7,val,9.35,'center',True,RED if j!=1 else GREEN)
            H.text(cx,bottom+gap+5.6,label,8.5,'center')
        H.text(l,bottom+gap+2.7,member.i_node.name,9)
        H.text(r,bottom+gap+2.7,member.j_node.name,9,'right')
    else:
        m=x+w/2; thick=GROSOR_MM['pilar']; l=m-thick/2;r=m+thick/2
        t=y+8; b=y+h-5
        H.text(m,y+3,'ESQUEMA DE ARMADO',9,'center',True)
        H.rect(l,t,thick,b-t,'#f1f3f5','#626e79',.3)
        low,high=sorted([member.i_node,member.j_node],key=lambda n:n.Y)
        H.text(m,t-gap,high.name,9,'center',True)
        H.text(m,b+gap+2.7,low.name,9,'center',True)
        # Caras independientes en cabeza y base según Mz y el eje local Y.
        # El cambio es solo gráfico: las áreas y las tablas no se alteran.
        mid=(t+b)/2
        for z, frac, y1, y2 in [(zones[1], .23, t+.5, mid),
                                (zones[0], .78, mid, b-.5)]:
            yy=t+(b-t)*frac
            H.text(l-gap,yy-9,z['label'],9,'right',True)
            left,right=caras_armado_pilar(member,z)
            for xpos,key,align,sgn in [(l,left,'right',-1),
                                       (r,right,'left',1)]:
                col=GREEN if key=='As1' and z['regimen'] != 'compresión compuesta' else RED
                H.line(xpos-sgn*.55,y1,xpos-sgn*.55,y2,col,.65)
                H.line(xpos,yy,xpos+sgn*(gap+4),yy,col,.23)
                H.text(xpos+sgn*gap,yy-4.1,key,9,align)
                H.text(xpos+sgn*gap,yy-.7,atext(z,key)+' cm²',9.35,align,True,col)


def mini_portico(H, box, model, member):
    x,y,w,h=box
    lo,hi,_,_=marco(model); dx,dy=hi-lo
    scale=min((w-4)/dx if dx>0 else math.inf,(h-5)/dy if dy>0 else math.inf)
    ox=x+(w-dx*scale)/2; oy=y+(h+dy*scale)/2-1.5
    def p(node):
        return ox+(node.X-lo[0])*scale, oy-(node.Y-lo[1])*scale
    for m in model.members.values():
        H.line(*p(m.i_node),*p(m.j_node),'#777',.45)
    H.line(*p(member.i_node),*p(member.j_node),'#111',1.9)
    for node in model.nodes.values():
        if all(getattr(node,'support_'+d,False) for d in ('DX','DY','RZ')):
            a,b=p(node);H.line(a-2,b+.3,a+2,b+.3,INK,.4)
            for k in (-1.4,0,1.4):H.line(a+k,b+.4,a+k-1,b+1.5,'#777',.3)


def extremo_vano(member, xx, yy):
    """Extremo interior de mayor magnitud, con signo local y x desde i.

    Refina los picos del muestreo evaluando el momento real del solver.
    No cambia el selector de momentos usado para dimensionar el armado.
    """
    from scipy.optimize import minimize_scalar
    L = float(member.L())
    tol = max(1e-10, float(np.max(np.abs(yy))) * 1e-10)
    if np.ptp(yy) <= tol:
        return L/2, float(member.moment('Mz', L/2, COMBO)), 'constante'
    candidates = []
    for i in range(1, len(xx)-1):
        left, mid, right = yy[i-1:i+2]
        for sign in (1, -1):
            if sign*(mid-left) < -tol or sign*(mid-right) < -tol:
                continue
            if max(sign*(mid-left), sign*(mid-right)) <= tol:
                continue
            # Incluye el propio punto (p. ej. cambio brusco de pendiente).
            candidates.append((float(xx[i]), float(mid)))
            fit = minimize_scalar(
                lambda x: -sign*float(member.moment('Mz', float(x), COMBO)),
                bounds=(float(xx[i-1]), float(xx[i+1])), method='bounded',
                options={'xatol': max(1e-11, L*1e-10)})
            if fit.success and np.isfinite(fit.fun):
                candidates.append((float(fit.x), -sign*float(fit.fun)))
    candidates = [(x,m) for x,m in candidates if 0 < x < L and np.isfinite(m)]
    if not candidates:
        return None
    x, m = max(candidates, key=lambda a: abs(a[1]))
    return x, m, 'extremo'


def diagrama_individual(H, box, member, kind):
    x,y,w,h=box
    xx,yy=muestras(member,kind,COMBO)
    _,_,L,_,_=geometria(member)
    peak = extremo_vano(member,xx,yy) if kind == 'M' else None
    if peak is not None:
        station, moment, status = peak
        # Incorporar la estación refinada al trazado, no solo a la etiqueta.
        stations = {float(a):float(b) for a,b in zip(xx,yy)}
        stations[station] = moment
        xx = np.array(sorted(stations)); yy = np.array([stations[a] for a in xx])
    maxv=float(np.max(np.abs(yy)))
    # Reserva para título, valores de apoyo y rótulo inferior del vano.
    top=y+13; bottom=y+h-10
    base=(top+bottom)/2
    scale=(bottom-top)*.46/maxv if maxv else 0.
    px=x+1+xx/L*(w-2)
    py=base-yy*scale
    H.text(x,y+3.5,'MOMENTOS FLECTORES · kN·m',9.35,bold=True)
    H.text(x+1,y+10,f'Mi = {fmt(yy[0])}',9)
    H.text(x+w-1,y+10,f'Mj = {fmt(yy[-1])}',9,'right')
    H.ax.fill_between(px,base,py,interpolate=True,color='#d9dde1',linewidth=0,zorder=1)
    H.ax.plot(px,py,color='#42474d',lw=.34*72/25.4,zorder=2)
    for i in (0,-1):H.line(px[i],base,px[i],py[i],'#42474d',.34)
    H.line(x+1,base,x+w-1,base,'#16191d',.6)
    for a in (x+1,x+w-1):H.ax.add_patch(Circle((a,base),.6,fc='#16191d',ec='none',zorder=4))
    if peak is None:
        H.text(x+w/2,y+h-5,'Sin extremo interior de momento',9,'center')
    else:
        station,moment,status=peak
        q=x+1+station/L*(w-2); r=base-moment*scale
        H.ax.plot([q,q],[base,r],color='#42474d',lw=.20*72/25.4,ls='--',zorder=3)
        H.ax.add_patch(Circle((q,r),.85,fc='#16191d',ec='none',zorder=4))
        label=f'M vano = {fmt(moment)} kN·m   ·   x = {fmt(station)} m'
        if status=='constante':label += ' (constante)'
        half=text_width_mm(label,9,True)/2+1
        center=max(x+half,min(q,x+w-half))
        H.text(center,y+h-5,label,9,'center',True)
    H.text(x+w/2,y+h-.5,'x local desde el nodo i (apoyo 1)',8,'center',color='#65707b')


def ficha_barra(model,member,result):
    H=Hoja(); layout=LAYOUTS[result['tipo']]; beam=result['tipo']=='viga'
    x,y,w,h=layout['titulo'];H.text(x,y+8,f'{result["tipo"].upper()} {member.name}',19.84,bold=True)
    H.text(x+w,y+8,COMBO,9,'right');H.line(x,y+h-.3,x+w,y+h-.3,INK,.45)
    x,y,w,h=layout['datos'];sec=member.section
    H.text(x,y+4.5,'Sección: '+sec.name,10.5,bold=True)
    H.text(x,y+10.5,f'b × h = {sec.b*100:g} × {sec.h*100:g} cm',10.5)
    H.text(x+w,y+4.5,f'L = {fmt(member.L())} m',10.5,'right')
    material=getattr(member,'material',None)
    material_name=getattr(material,'name',str(material) if material is not None else '')
    H.text(x+w,y+10.5,f'{material_name} · c = {fmt(sec.c)} cm · d = {fmt(sec.d)} cm',9.6,'right')
    esquema_armado(H,layout['armado'],member,result)
    bottom=tabla_longitudinal(H,layout['calculo'],result['zones'],beam)
    if bottom>layout['cortante'][1]:raise ValueError(f'{member.name}: tabla longitudinal invade la transversal')
    tabla_transversal(H,layout['cortante'],result)
    mini_portico(H,layout['portico'],model,member)
    if beam:
        diagrama_individual(H,CAJA_MOMENTOS_VIGA,member,'M')
    errors=[z['error'] for z in result['zones'] if z['error']]
    if errors:
        # Nota en el espacio libre solo si hay un problema real; nunca se suplanta un resultado.
        H.text(77,213,'REVISAR DIMENSIONADO',8,bold=True,color=RED)
    return H.fig


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('archivo',type=Path)
    p.add_argument('-o','--output',type=Path)
    p.add_argument('--recubrimiento','--c',type=float,default=3.5,help='c en cm, pasado a autocad_import (por defecto 3.5)')
    p.add_argument('--momentos-viga', nargs=4, type=float, metavar=('X','Y','ANCHO','ALTO'),
                   help='Caja del diagrama de momentos de vigas en mm desde arriba a la izquierda')
    args=p.parse_args()
    if args.momentos_viga is not None:
        x,y,w,h=args.momentos_viga
        if (not all(math.isfinite(v) for v in (x,y,w,h)) or x<0 or y<0
                or w<95 or h<42 or x+w>210 or y+h>297):
            p.error('Caja de momentos inválida: ancho >= 95, alto >= 42 y dentro del A4 (mm).')
        CAJA_MOMENTOS_VIGA[:] = args.momentos_viga
    if not args.archivo.is_file():p.error(f'No existe {args.archivo}')
    if not math.isfinite(args.recubrimiento) or args.recubrimiento<0:p.error('Recubrimiento inválido')
    output=(args.output or args.archivo.with_name(args.archivo.stem+'_calculo.pdf')).with_suffix('.pdf')
    if output.resolve()==args.archivo.resolve():p.error('La salida no puede ser el archivo de entrada')
    validar_archivo(args.archivo)
    import calculo as lib
    # El recubrimiento se pasa al constructor de las secciones desde el inicio.
    model=lib.FEModel2D.autocad_import(str(args.archivo), c=args.recubrimiento)
    for section in model.sections.values():
        if section.d_d2<=0:raise ValueError(f'Recubrimiento excesivo en {section.name}')
        # Comprobar la geometría inicializada por calculo.py sin modificarla.
        if not math.isclose(section.c, args.recubrimiento, rel_tol=1e-10, abs_tol=1e-10):
            raise ValueError(f'{section.name}: calculo.py no ha aplicado el recubrimiento solicitado')
        if not (math.isclose(section.d, section.h*100-section.c, rel_tol=1e-10, abs_tol=1e-10)
                and math.isclose(section.d_d2, section.h*100-2*section.c, rel_tol=1e-10, abs_tol=1e-10)):
            raise ValueError(f'{section.name}: canto útil o distancia entre armaduras incoherentes con calculo.py')
    model.add_load_combo(COMBO,FACTORES.copy())
    model.analyze_linear()
    results=calcular_armados(model,lib)
    # No dejar un PDF parcial si falla una ficha.
    import os, tempfile
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(suffix='.pdf',dir=output.parent);os.close(fd)
    try:
        with PdfPages(temp,metadata={'Title':args.archivo.stem+' | Cálculo estructural',
                                     'Subject':'Áreas teóricas de calculo.py, no verificadas normativamente'}) as pdf:
            for page,kind in enumerate(('M','V','N'),1):
                fig=pagina_esfuerzos(model,args.archivo,kind,page);pdf.savefig(fig);plt.close(fig)
            for name,m in model.members.items():
                fig=ficha_barra(model,m,results[name]);pdf.savefig(fig);plt.close(fig)
        os.replace(temp,output)
    finally:
        if os.path.exists(temp):os.unlink(temp)


if __name__=='__main__':
    main()

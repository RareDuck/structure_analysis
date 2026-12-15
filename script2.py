#!/usr/bin/env python3
"""Resumen de cálculo estructural en un A4 vertical: momentos, axiles y armado longitudinal.

Uso: ./script2.py porticos/PORTICO_1.txt --recubrimiento 3.5
     ./script2.py porticos/PORTICO_1.txt -o resumen.pdf
Necesita calculo.py actualizado, PyNite, numpy y matplotlib.
No requiere script.py: conserva sus métodos de cálculo y estilo.
Solo importar TXT de confianza. Áreas teóricas, no plano de ejecución.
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
import numpy as np

COMBO = 'RIGIDEZ'
INK = '#172b40'
MUTED = '#526276'
RED = '#ae413c'
GREEN = '#207b64'
GOLD = '#95651c'
FACTORES = {'concarga': 1.35, 'sobrecarga': 1.5}

# Estilo aprobado de los diagramas GLOBALES (grosores, textos y offsets en pt).
# Los diagramas comparten las líneas de M; las escalas se conservan por separado.
ESTILO_DIAGRAMAS = {
    'structure': 0.30, 'outline': 0.20, 'connector': 0.10,
    'font': 8, 'offset': 7, 'endOffset': 8, 'decimals': 2,
    'opacity': 0.15, 'fill': True, 'ends': True, 'extrema': True,
    'zeros': False, 'dots': 0.5, 'supports': True, 'background': False,
    'invert': False, 'colors': 'gris',
}
DIAGRAMAS = {
    'M': dict(ESTILO_DIAGRAMAS, scale=1.05),
    'N': dict(ESTILO_DIAGRAMAS, scale=1.00),
}

# TAMAÑO DEL DIBUJO EN EL PAPEL (no modifica la escala de esfuerzos).
# 1.00 = caja original; 1.50 = ampliación máxima solicitada, limitada al panel.
# M = momentos, N = axiles, A = armado longitudinal.
TAMANO_DIAGRAMAS = {'M': 1.50, 'N': 1.50, 'A': 1.50}
# Reducir este factor aprovecha mejor el espacio blanco alrededor de la estructura.
# 1.00 = márgenes originales; 0.10 = margen mínimo solicitado (antes de autoencuadrar).
MARGEN_DIAGRAMAS = {'M': 0.10, 'N': 0.10, 'A': 0.10}
# Tipografía independiente por dibujo (pt).
FUENTE_DIAGRAMAS = {'M': 8.0, 'N': 8.0, 'A': 8.0}
for _kind in DIAGRAMAS:
    DIAGRAMAS[_kind]['font'] = FUENTE_DIAGRAMAS[_kind]


def numero(value):
    """Formato de esfuerzos, conservando el signo de PyNite."""
    return f'{0 if abs(value) < .005 else value:.2f}'.replace('.', ',')


def area(value):
    """Redondeo hacia arriba de áreas positivas; no oculta valores negativos."""
    value = float(value)
    if not math.isfinite(value) or value < 0:
        return 'ERROR'
    return f'{math.ceil(value * 100 - 1e-10) / 100:.2f}'.replace('.', ',')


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
    elif kind == 'N':
        yy = [member.axial(float(x), combo) for x in xx]
    else:
        raise ValueError(f'Diagrama no admitido: {kind}')
    yy = np.asarray(yy, dtype=float)
    if not np.all(np.isfinite(yy)):
        raise ValueError(f'Esfuerzos no finitos en {member.name}')
    return xx, yy


def dibujar_esfuerzos(ax, model, kind):
    cfg = DIAGRAMAS[kind]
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
                        ha='center', va='center', fontsize=FUENTE_DIAGRAMAS[kind], color='#111111',
                        zorder=7,bbox=bbox)
        if cfg['connector'] > 0:
            for k in [0,-1]:
                ax.plot([base[k,0],off[k,0]],[base[k,1],off[k,1]],
                        color='#555555',lw=cfg['connector'],zorder=2)
    dibujar_ejes(ax, model, cfg)
    # Mantener encuadre anterior como mínimo, ampliar si una escala lo requiere.
    oldpad=max(span*.06,shortest*.35)*MARGEN_DIAGRAMAS[kind]
    points=np.asarray(bounds)
    pad=max(shortest*.18,span*.035)*MARGEN_DIAGRAMAS[kind]
    low=np.minimum(lo-oldpad,points.min(axis=0)-pad)
    high=np.maximum(hi+oldpad,points.max(axis=0)+pad)
    ax.set_xlim(low[0],high[0]);ax.set_ylim(low[1],high[1])
    return ax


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
    if not cases:
        print('AVISO: el archivo no contiene cargas.')
    missing=set(data['nodes'])-set(data['supports'])
    if missing:
        raise ValueError('Faltan restricciones 2D (UNION o BASE) para: '+', '.join(sorted(missing)))
    return data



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

    Los resultados de áreas se contrastan con get_areas_long(). En compresión
    compuesta el área devuelta en la segunda posición procede de us2, no de us1.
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
            result['e'] = e
            y = c + math.sqrt(c**2 + (Ned * e) / (0.5 * b * FCD))
            us2 = Ned - FCD * b * y
            result.update(y=y, Us2=us2)
            if us2 <= 0:
                area = [0, 0]
            else:
                area = [0, us2 / FYD]
            result['As2'] = area[1]
        else:
            # __flexion_compuesta: Med se sobrescribe en el código original.
            result['regimen'] = 'flexión compuesta'
            # Lo guardamos aparte como M'Ed para el informe.
            e = e0 + d_d2 / 2
            Med = Ned * e
            Mlim = 0.375 * b * h**2 * FCD
            result.update(e=e, Medp=Med, Mlim=Mlim)
            if Med < Mlim:
                y = d * (1 - math.sqrt(1 - (Ned * e) / (0.5 * b * d**2 * FCD)))
                us1 = FCD * b * y - Ned
                area = [0, us1 / FYD]
                result.update(y=y, Us1=us1, As1=area[1], As2=area[0])
            else:
                us2 = (Ned * e - Mlim) / d_d2
                us1 = 0.5 * b * d * FYD + us2 - Ned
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
        # size_all() de calculo(6).py: pilares 1/2, vigas 1/2/3.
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
        # Solo armado longitudinal: no se calcula Asw ni separación de cercos.
        results[name] = dict(tipo=tipo, zones=zones)
        for zone in zones:
            if zone['error']:
                print(f'AVISO {name}, {zone["label"]} (opción {zone["option"]}): {zone["error"]}')
    # Contraste adicional con size_all() de la biblioteca, no solo con
    # get_areas_long(). Si una zona no se pudo calcular, size_all() podría
    # abortar el modelo entero: se mantiene el aviso y no se inventan áreas.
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
    else:
        print('AVISO: size_all() global no ejecutado por zonas con error; se muestran resultados parciales verificados individualmente.')
    return results


def caras_armado_pilar(member, zone, combo=COMBO):
    """Devuelve las variables (izquierda, derecha) de cada sección extrema.

    Mz de PyNite positivo: tracción de flexión en +y local. Se conserva
    el signo del momento solo para dibujar; las áreas y tablas no cambian.
    En CC As2 es la variable del lado comprimido del modelo de cálculo.
    En Mz = 0 el lado no está determinado: se conserva el orden convencional.
    """
    station = 0.0 if zone['option'] == 1 else float(member.L())
    moment = float(member.moment('Mz', station, combo))
    # La fila 1 de T es el eje +y local expresado en coordenadas globales.
    local_y_x = float(member.T()[1, 0])
    if not math.isfinite(moment) or not math.isfinite(local_y_x):
        raise ValueError(f'{member.name}: momento o eje local no finito')
    return ('As2', 'As1') if moment * local_y_x > 0 else ('As1', 'As2')



# A4 vertical: 210 x 297 mm. Tres paneles en una página.
# Los tamaños de letra y grosores están en puntos, como en script.py.
RED, GREEN, GOLD = '#a83c36', '#19735a', '#95651c'


def hoja_resumen(path, page, total, recubrimiento, preview=False):
    """Crea una página A4 vertical con cabecera y pie homogéneos."""
    fig = plt.figure(figsize=(210/25.4, 297/25.4), facecolor='white')
    fig.text(.060, .968, 'CÁLCULO ESTRUCTURAL  /  PÓRTICOS 2D', fontsize=9, weight='bold', color=MUTED)
    fig.text(.060, .940, path.stem + '  ·  Resumen gráfico', fontsize=17, weight='bold', color=INK)
    fig.text(.940, .968, f'c = {numero(recubrimiento)} cm', ha='right', fontsize=9, color=MUTED)
    if preview:
        fig.text(.940, .940, 'PRUEBA DE MAQUETACIÓN', ha='right', fontsize=8, weight='bold', color=GOLD)
    for y in (.920, .060):
        fig.add_artist(Line2D([.060, .940], [y, y], transform=fig.transFigure, color='#b6c4d2', lw=.8))
    fig.text(.060, .030, 'RIGIDEZ · 1,35 concarga + 1,50 sobrecarga · análisis lineal', fontsize=8, color=MUTED)
    fig.text(.940, .030, f'{page:02d} / {total:02d}', ha='right', fontsize=9, weight='bold', color=INK)
    return fig


# Cajas editables [x, y, ancho, alto] en fracciones del folio (origen abajo a la izquierda).
# Momentos y axiles arriba; armado longitudinal a todo el ancho abajo.
PAGE_RECTS = {
    'M': [0.06, 0.565, 0.425, 0.30],
    'N': [0.515, 0.565, 0.425, 0.30],
    'A': [0.06, 0.125, 0.88, 0.375],
}


def panel(fig, rect, title, unit, kind):
    """Crea un panel escalable dentro de la reserva indicada."""
    x, y, w, h = rect
    fig.text(x, y + h + 0.036, title, fontsize=15, weight='bold', color=INK)
    fig.text(x, y + h + 0.016, unit, fontsize=9, color=MUTED)
    factor = TAMANO_DIAGRAMAS[kind]
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError(f'Tamaño de {kind} inválido: {factor}')
    # 1.50 llena prácticamente toda la reserva; valores menores encogen el dibujo.
    ratio = min(max(factor / 1.50, 0.20), 1.00)
    aw = w * ratio
    ah = h * ratio
    ax = fig.add_axes([x + (w - aw) / 2, y + (h - ah) / 2, aw, ah])
    ax.set_aspect('equal', adjustable='box')
    ax.set_axis_off()
    return ax


def ajustar_etiquetas(ax, armado=False):
    """Separación mínima de cifras dentro del panel."""
    fig=ax.figure
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    placed=[]
    for label in ax.texts:
        if not hasattr(label,'xy') or not label.get_text():
            continue
        start=np.asarray(label.get_position(),float)
        candidates=[(0,0)]
        for d in (4,8,12,16,20,24):
            if armado:
                if label.get_va() in ('top', 'bottom'):
                    candidates.extend([(d,0),(-d,0)])
                else:
                    candidates.extend([(0,d),(0,-d)])
            else:
                candidates.extend([(0,d),(0,-d),(d,0),(-d,0),(d,d),(-d,d),(d,-d),(-d,-d)])
        for dx,dy in candidates:
            label.set_position(tuple(start+np.array([dx,dy])))
            box=label.get_window_extent(renderer).expanded(1.05,1.10)
            if not any(box.overlaps(other) for other in placed):
                break
        placed.append(box)


def encuadrar_etiquetas(ax):
    """Amplía límites si las etiquetas no caben en su reserva."""
    fig = ax.figure
    for _ in range(12):
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        reserved = ax.get_position(original=True).transformed(fig.transFigure)
        boxes = [text.get_window_extent(renderer) for text in ax.texts
                 if text.get_visible() and text.get_text()]
        if not boxes:
            return
        guard = 2 * fig.dpi / 72
        left = max(0., reserved.x0 + guard - min(b.x0 for b in boxes))
        right = max(0., max(b.x1 for b in boxes) - reserved.x1 + guard)
        bottom = max(0., reserved.y0 + guard - min(b.y0 for b in boxes))
        top = max(0., max(b.y1 for b in boxes) - reserved.y1 + guard)
        if max(left, right, bottom, top) < .5:
            return
        x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
        actual = ax.get_window_extent(renderer)
        sx = (x1-x0)/actual.width; sy = (y1-y0)/actual.height
        ax.set_xlim(x0-left*sx*1.25, x1+right*sx*1.25)
        ax.set_ylim(y0-bottom*sy*1.25, y1+top*sy*1.25)
    print('AVISO: algunas etiquetas pueden no caber en el panel; revisar el PDF.')


def dibujar_predimensionado(ax, model, results):
    """Áreas teóricas del mismo cálculo que las fichas, sin redimensionar."""
    lo,hi,span,shortest=marco(model)
    cfg=DIAGRAMAS['M']
    pad=max(shortest*.85,span*.13)*MARGEN_DIAGRAMAS['A']
    ax.set_xlim(lo[0]-pad,hi[0]+pad)
    ax.set_ylim(lo[1]-shortest*.48*MARGEN_DIAGRAMAS['A'],
                hi[1]+shortest*.48*MARGEN_DIAGRAMAS['A'])
    dibujar_ejes(ax,model,cfg)
    def val(z,key):
        return fmt(z[key]) if z['areas'] is not None else '—'
    def label(txt,p,offset,color='#242a31',ha='center',va='center'):
        return ax.annotate(txt,p,xytext=tuple(offset),textcoords='offset points',
                           ha=ha,va=va,fontsize=FUENTE_DIAGRAMAS['A'],color=color,zorder=7,
                           bbox=dict(fc='white',ec='none',pad=.12))
    def tick(p,t,side,length,color):
        q=p+side*shortest*.027
        a=q-t*length/2; b=q+t*length/2
        ax.plot([a[0],b[0]],[a[1],b[1]],color=color,lw=.7,zorder=5)
    for name,m in model.members.items():
        a,b,L,t,n=geometria(m)
        result=results[name]; zones=result['zones']
        up=n if n[1]>=0 else -n
        if result['tipo']=='viga':
            for f,z in zip((.15,.5,.85),zones):
                p=a+t*L*f
                side=-up if z['key']=='midspan' else up
                color=GREEN if z['key']=='midspan' else RED
                tick(p,t,side,L*.13,color)
                label(val(z,'As1')+' / '+val(z,'As2'),p,side*6,color,
                      va='bottom' if side[1]>=0 else 'top')
        else:
            low,high=sorted([a,b],key=lambda v:v[1])
            axis=(high-low)/L
            for f,z in zip((.33,.79),zones):
                p=low+axis*L*f
                left,right=caras_armado_pilar(m,z)
                for side,key in ((np.array([-1.,0.]),left),(np.array([1.,0.]),right)):
                    color=GREEN if key=='As1' else RED
                    tick(p,axis,side,L*.13,color)
                    label(val(z,key),p,side*6,color,ha='right' if side[0]<0 else 'left')
    return ax


def paginas_resumen(model, path, results, recubrimiento, preview=False):
    fig=hoja_resumen(path,1,1,recubrimiento,preview)
    labels={'M':('Momentos flectores','Mz [kN·m]'),
            'N':('Esfuerzos axiles','N [kN]')}
    for kind in ('M','N'):
        ax=panel(fig, PAGE_RECTS[kind], *labels[kind], kind)
        dibujar_esfuerzos(ax, model, kind)
        encuadrar_etiquetas(ax)
        ajustar_etiquetas(ax)
        encuadrar_etiquetas(ax)
    # Separadores fuera de los dibujos.
    fig.add_artist(Line2D([.5,.5],[.565,.91],transform=fig.transFigure,color='#d4dce4',lw=.55))
    fig.add_artist(Line2D([.06,.94],[.560,.560],transform=fig.transFigure,color='#b6c4d2',lw=.55))
    ax=panel(fig, PAGE_RECTS['A'], 'Armado longitudinal', 'Áreas teóricas [cm²]', 'A')
    dibujar_predimensionado(ax,model,results)
    encuadrar_etiquetas(ax)
    ajustar_etiquetas(ax, armado=True)
    encuadrar_etiquetas(ax)
    fig.text(.060,.100,'Vigas: As1 / As2 (apoyos y vano). Pilares: caras según Mz.',fontsize=7.5,color=MUTED)
    fig.text(.060,.085,'Verde: As1 en pilares / vano en vigas · rojo: As2 / apoyos.',fontsize=7.5,color=MUTED)
    fig.text(.060,.070,'— : no calculado. Verificar cuantías mínimas. Signos locales del solver.',fontsize=7.5,color=MUTED)
    if any(z['error'] for r in results.values() for z in r['zones']):
        fig.text(.940,.536,'REVISAR',ha='right',fontsize=8,color=RED,weight='bold')
    yield fig


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('archivo',type=Path)
    p.add_argument('-o','--output',type=Path)
    p.add_argument('--recubrimiento',type=float,default=3.5,help='c en cm; valor inicial de mega.py')
    p.add_argument('--tamano', type=float, help='Factor de tamaño común de los dibujos (1.50 llena la reserva vertical)')
    p.add_argument('--margen', type=float, help='Factor de márgenes de los dibujos')
    args=p.parse_args()
    for arg, config, label in ((args.tamano, TAMANO_DIAGRAMAS, 'Tamaño'),
                               (args.margen, MARGEN_DIAGRAMAS, 'Margen'),
                               (None, FUENTE_DIAGRAMAS, 'Tipografía')):
        if arg is not None:
            if not math.isfinite(arg) or arg <= 0:
                p.error(f'{label} debe ser positivo y finito')
            config.update(dict.fromkeys(config, arg))
        if any(not math.isfinite(v) or v <= 0 for v in config.values()):
            p.error(f'{label} inválido en la configuración de los diagramas')
    if not args.archivo.is_file():p.error(f'No existe {args.archivo}')
    if not math.isfinite(args.recubrimiento) or args.recubrimiento<0:p.error('Recubrimiento inválido')
    output=(args.output or args.archivo.with_name(args.archivo.stem+'_resumen.pdf')).with_suffix('.pdf')
    if output.resolve()==args.archivo.resolve():p.error('La salida no puede ser el archivo de entrada')
    validar_archivo(args.archivo)
    import calculo as lib
    model=lib.FEModel2D.autocad_import(str(args.archivo))
    for section in model.sections.values():
        section.c=args.recubrimiento
        section.d=section.h*100-section.c
        section.d_d2=section.h*100-2*section.c
        if section.d_d2<=0:raise ValueError(f'Recubrimiento excesivo en {section.name}')
    model.add_load_combo(COMBO,FACTORES.copy())
    model.analyze_linear()
    results=calcular_armados(model,lib)
    import os, tempfile
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(suffix='.pdf',dir=output.parent);os.close(fd)
    try:
        with PdfPages(temp,metadata={'Title':args.archivo.stem+' | Cálculo estructural',
                                     'Subject':'Momentos, axiles y armado longitudinal en A4 vertical'}) as pdf:
            for fig in paginas_resumen(model, args.archivo, results, args.recubrimiento):
                pdf.savefig(fig); plt.close(fig)
        os.replace(temp,output)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    print(f'PDF generado: {output.resolve()} (1 página A4 vertical)')
    print('Momentos, axiles y armado longitudinal. Sin armado transversal.')


if __name__=='__main__':
    main()

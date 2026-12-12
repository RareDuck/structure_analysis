#!/usr/bin/env python3
"""Importa un pórtico de AutoCAD y genera un PDF vectorial de cuatro páginas.

Uso: python mega_diagrama.py ESTRUCTURA_1.txt
     python mega_diagrama.py PORTICO_1.txt -o informe.pdf --recubrimiento 3.5 --cercos 15
Colocar este archivo junto a calculo.py. Solo importar TXT de confianza:
autocad_import ejecuta el contenido mediante exec().
"""
import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')  # No necesita abrir una ventana gráfica.
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np

COMBO = 'RIGIDEZ'
FACTORES = {'concarga': 1.35, 'sobrecarga': 1.5}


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


def pagina(model, path, title, subtitle, page, footer):
    lo, hi, span, shortest = marco(model)
    width, height = hi - lo
    portrait = height >= width * .85
    fig = plt.figure(figsize=(8.27, 11.69) if portrait else (11.69, 8.27), facecolor='white')
    fig.text(.075, .955, 'CÁLCULO ESTRUCTURAL  /  PÓRTICOS 2D', fontsize=9, weight='bold', color='#526276')
    fig.text(.075, .908, title, fontsize=23, weight='bold', color='#172b40')
    fig.text(.075, .873, f'{path.stem}  ·  {subtitle}', fontsize=10, color='#526276')
    fig.add_artist(Line2D([.075, .925], [.850, .850], transform=fig.transFigure, color='#b6c4d2', lw=.8))
    ax = fig.add_axes([.09, .19, .82, .63])
    ax.set_aspect('equal', adjustable='box')
    pad = max(span * .10, shortest * .42)
    ax.set_xlim(lo[0] - pad, hi[0] + pad)
    ax.set_ylim(lo[1] - pad, hi[1] + pad)
    ax.set_xlabel('X [m]', fontsize=9, color='#526276')
    ax.set_ylabel('Y [m]', fontsize=9, color='#526276')
    ax.xaxis.set_major_locator(MaxNLocator(7))
    ax.yaxis.set_major_locator(MaxNLocator(9))
    ax.tick_params(labelsize=8, colors='#526276', length=0)
    ax.grid(True, color='#e4e9ef', linestyle=':', linewidth=.7, zorder=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(.075, .073, footer, fontsize=8, color='#526276', linespacing=1.45)
    fig.add_artist(Line2D([.075, .925], [.052, .052], transform=fig.transFigure, color='#b6c4d2', lw=.8))
    fig.text(.075, .029, 'RIGIDEZ · 1,35 concarga + 1,50 sobrecarga · análisis lineal', fontsize=8, color='#526276')
    fig.text(.925, .029, f'{page:02d} / 04', ha='right', fontsize=9, weight='bold', color='#172b40')
    return fig, ax


def dibujar_ejes(ax, model, nombres=False):
    _, _, _, shortest = marco(model)
    for name, m in model.members.items():
        a, b, L, t, n = geometria(m)
        ax.plot([a[0], b[0]], [a[1], b[1]], color='#536d87', lw=1.7, zorder=3)
        if nombres:
            p = (a + b) / 2 - n * shortest * .055
            ax.text(*p, name, fontsize=7, color='#536d87', ha='center', va='center',
                    bbox=dict(fc='white', ec='none', pad=.5), zorder=8)
    for name, node in model.nodes.items():
        x, y = xy(node)
        ax.scatter(x, y, s=12, color='#334e68', zorder=9)
        ax.annotate(name, (x, y), xytext=(-5, -6), textcoords='offset points',
                    ha='right', va='top', fontsize=8, weight='bold', color='#172b40', zorder=10,
                    bbox=dict(fc='white', ec='none', pad=.3))
        dx = bool(getattr(node, 'support_DX', False))
        dy = bool(getattr(node, 'support_DY', False))
        rz = bool(getattr(node, 'support_RZ', False))
        r = shortest * .06
        if dx and dy and rz:
            ax.plot([x-r, x+r], [y,y], color='#172b40', lw=1.5, zorder=8)
            for k in np.linspace(-r, r, 7):
                ax.plot([x+k, x+k-r*.4], [y,y-r*.55], color='#172b40', lw=.7)
        elif dx or dy or rz:
            # Las restricciones distintas del empotramiento se identifican explícitamente.
            ax.annotate('Fijo: ' + '/'.join(k for k, v in [('DX',dx),('DY',dy),('RZ',rz)] if v),
                        (x,y), xytext=(5,-15), textcoords='offset points', fontsize=6, color='#526276')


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
              'N': ('Esfuerzos axiles', 'Fx [kN]')}
    title, unit = labels[kind]
    fig, ax = pagina(model, path, title, unit, page,
                     'Signos locales de PyNite. Positivo a la izquierda del eje i→j; negativo al lado contrario.\n'
                     'Valores en extremos y extremos interiores muestreados. Escala de esfuerzos gráfica, no geométrica.')
    data = {name: muestras(m, kind, COMBO) for name, m in model.members.items()}
    maximum = max(float(np.max(np.abs(v))) for _, v in data.values())
    _, _, _, shortest = marco(model)
    scale = .31 * shortest / maximum if maximum > 1e-10 else 0.
    for name, m in model.members.items():
        a, b, L, t, n = geometria(m)
        xx, yy = data[name]
        # Insertar cruces por cero para dividir correctamente el relleno por signo.
        cross = np.flatnonzero(yy[:-1] * yy[1:] < 0)
        zeros = [xx[i] - yy[i]*(xx[i+1]-xx[i])/(yy[i+1]-yy[i]) for i in cross]
        if zeros:
            x2 = np.array(sorted(set(xx.tolist() + zeros)))
            yy = np.interp(x2, xx, yy); xx = x2
        base = a + xx[:,None] * t
        for s, color in [(1,'#23836b'),(-1,'#cc574d')]:
            off = base + (np.maximum(s*yy,0)*s*scale)[:,None]*n
            ax.fill(np.r_[base[:,0],off[::-1,0]], np.r_[base[:,1],off[::-1,1]],
                    color=color, alpha=.19, lw=0, zorder=1)
            ax.plot(off[:,0],off[:,1],color=color,lw=1.05,zorder=2)
        # Mostrar extremos y máximos/mínimos interiores sin duplicar etiquetas constantes.
        candidates = [0,len(xx)-1,int(np.argmax(yy)),int(np.argmin(yy))]
        chosen = []
        if np.ptp(yy) < max(.005, maximum*1e-9):
            candidates = [len(xx)//2]
        for k in candidates:
            if k in chosen or any(abs(xx[k]-xx[j]) < .08*L for j in chosen):
                continue
            chosen.append(k)
        for k in chosen:
            p = base[k]+yy[k]*scale*n
            shift = (t * (8 if k==0 else -8 if k==len(xx)-1 else 0) + n*(9 if yy[k]>=0 else -9))
            ax.annotate(numero(yy[k]), p, xytext=tuple(shift), textcoords='offset points',
                        ha='center', va='center', fontsize=7, color='#172b40', zorder=7,
                        bbox=dict(fc='white', ec='none', alpha=.9, pad=.45))
        for k in [0,-1]:
            p=base[k]+yy[k]*scale*n
            ax.plot([base[k,0],p[0]],[base[k,1],p[1]], color='#526276',lw=.6,zorder=2)
    dibujar_ejes(ax, model)
    fig.legend(handles=[Line2D([0],[0],color='#23836b',lw=2,label='Positivo'),
                        Line2D([0],[0],color='#cc574d',lw=2,label='Negativo'),
                        Line2D([0],[0],color='#536d87',lw=2,label='Eje de barra')],
               loc='lower center',bbox_to_anchor=(.5,.105),ncol=3,frameon=False,fontsize=9)
    return fig


def calcular_armados(model, separacion):
    """Usa size_all() y get_rebar_a(); si una barra falla, no inventa su armado."""
    errors = []
    try:
        model.size_all(COMBO)
    except (ArithmeticError, ValueError) as exc:
        # Un fallo de dimensionado no debe ocultar los esfuerzos del resto del pórtico.
        print(f'AVISO size_all: {exc}. Se revisan las barras individualmente.')
        for m in model.members.values():
            m.area_long = {}
            zones = [('extent',3)] if m.section.name.startswith('PILAR') else (
                [('support_1',1),('support_2',2),('midspan',4)] if m.section.name.startswith('VIGA') else [])
            for zone, opt in zones:
                try:
                    comp, tens = m.get_areas_long(COMBO,opt)
                    m.area_long[zone] = {'compression':comp,'tension':tens}
                except (ArithmeticError,ValueError) as err:
                    errors.append(f'{m.name}/{zone}: {err}')
    result = {}
    for name,m in model.members.items():
        try:
            shear = float(m.get_rebar_a(COMBO,separacion))
        except (ArithmeticError,ValueError) as exc:
            shear = float('nan'); errors.append(f'{name}/cortante: {exc}')
        if not m.area_long:
            errors.append(f'{name}: sin armado longitudinal calculado; revisar sección {m.section.name}')
        result[name] = (m.area_long, shear)
        print(f'\nBARRA {name}')
        for zone, values in m.area_long.items():
            print(f'  {zone}: At={area(values["tension"])} | Ac={area(values["compression"])} cm²')
        print(f'  Cortante: Asw={area(shear)} cm² / {separacion:g} cm')
    for error in errors:
        print('AVISO:',error)
    return result


def pagina_armados(model, path, armados, recubrimiento, separacion):
    fig, ax = pagina(model,path,'Armado longitudinal y transversal',
                     f'Áreas [cm²] · c = {recubrimiento:g} cm · cercos cada {separacion:g} cm',4,
                     'Áreas calculadas por calculo.py, sin aplicar cuantías mínimas ni detalles de anclaje.\n'
                     'Posiciones esquemáticas: At = tracción, Ac = compresión; no definen por sí mismas la cara armada.\n'
                     'ERROR / N.D. indica un resultado inválido o no disponible. No es un plano de ejecución.')
    lo,hi,span,shortest=marco(model)
    sidepad=max(span*.10,shortest*.85)
    ax.set_xlim(lo[0]-sidepad, hi[0]+sidepad)
    centre=(lo+hi)/2
    for name,m in model.members.items():
        a,b,L,t,n=geometria(m)
        zones,shear=armados[name]
        horizontal=abs(t[0])>=abs(t[1])
        # Pilares: situar rótulos al exterior del pórtico cuando sea posible.
        outward=n if np.dot((a+b)/2-centre,n)>=0 else -n
        if horizontal and 'extent' not in zones:
            # Forzar el lado superior en vigas horizontales aunque estén orientadas de derecha a izquierda.
            up=n if n[1]>=0 else -n
            for key, f, side, color in [('support_1',.16,up,'#c7534b'),
                                       ('support_2',.84,up,'#c7534b'),
                                       ('midspan',.50,-up,'#23836b')]:
                z=zones.get(key)
                p=a+t*L*f
                # Línea de zona, no longitud real de la armadura.
                q=p+side*shortest*.035
                p1=q-t*L*.095; p2=q+t*L*.095
                ax.plot([p1[0],p2[0]],[p1[1],p2[1]],color=color,lw=2.3,zorder=5)
                txt='N.D.' if z is None else 'At '+area(z['tension'])+'\nAc '+area(z['compression'])
                ax.annotate(txt,q,xytext=tuple(side*8),textcoords='offset points',
                            ha='center',va='bottom' if side[1]>=0 else 'top', fontsize=7.5,color=color,zorder=7,
                            bbox=dict(fc='white',ec='none',pad=.6))
            ax.annotate(f'{name} · Asw {area(shear)}',(a+b)/2,xytext=tuple(up*25),
                        textcoords='offset points',ha='center',va='bottom',fontsize=8,color='#94621b',zorder=8,
                        bbox=dict(fc='white',ec='none',pad=.4))
        else:
            z=zones.get('extent')
            # Si hay una viga inclinada/vertical por nombre de sección, conservar las tres zonas.
            if z is not None:
                txt=f"{name}\nAt {area(z['tension'])} · Ac {area(z['compression'])}"
            elif zones:
                txt=name+'\n'+'\n'.join(f'{k}: At {area(v["tension"])} / Ac {area(v["compression"])}' for k,v in zones.items())
            else:
                txt=f'{name}\nLong. N.D.'
            p=(a+b)/2
            ax.annotate(txt,p,xytext=tuple(outward*12),textcoords='offset points',
                        ha='left' if outward[0]>.25 else 'right' if outward[0]<-.25 else 'center',
                        va='bottom',fontsize=7.5,color='#23836b',zorder=8,bbox=dict(fc='white',ec='none',pad=.6))
            ax.annotate('Asw '+area(shear),p,xytext=tuple(outward*12),textcoords='offset points',
                        ha='left' if outward[0]>.25 else 'right' if outward[0]<-.25 else 'center',
                        va='top',fontsize=7.5,color='#94621b',zorder=8,bbox=dict(fc='white',ec='none',pad=.6))
    dibujar_ejes(ax,model)
    # Leyenda de zonas, no asignación automática de cara de armadura.
    fig.legend(handles=[Line2D([0],[0],color='#c7534b',lw=2,label='Zonas de apoyo'),
                        Line2D([0],[0],color='#23836b',lw=2,label='Vano / pilares'),
                        Line2D([0],[0],color='#94621b',lw=2,label='Cercos Asw')],
               loc='lower center',bbox_to_anchor=(.5,.114),ncol=3,frameon=False,fontsize=9)
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('archivo',nargs='?',default='PORTICO_1.txt',type=Path)
    p.add_argument('-o','--output',type=Path,help='Ruta del PDF (por defecto junto al TXT).')
    p.add_argument('--recubrimiento',type=float,default=3.5,help='c en cm (por defecto 3,5).')
    p.add_argument('--cercos',type=float,default=15,help='Separación de cercos en cm (por defecto 15).')
    args=p.parse_args()
    if not args.archivo.is_file():
        p.error(f'No existe {args.archivo}')
    if args.recubrimiento<0 or args.cercos<=0 or not math.isfinite(args.recubrimiento+args.cercos):
        p.error('Recubrimiento y separación inválidos.')
    output=(args.output or args.archivo.with_name(args.archivo.stem+'_calculo.pdf')).with_suffix('.pdf')
    from calculo import FEModel2D
    model=FEModel2D.autocad_import(str(args.archivo))
    for section in model.sections.values():
        section.c=args.recubrimiento
        # calculo.py fija estas dos magnitudes en __init__, cuando c aún vale 0.
        # Actualizarlas aquí conserva coherencia con el c introducido en mega.py.
        section.d=section.h*100-section.c
        section.d_d2=section.h*100-2*section.c
        if section.d_d2<=0:
            raise ValueError(f'Recubrimiento excesivo en {section.name}')
    model.add_load_combo(COMBO,FACTORES.copy())
    model.analyze_linear()
    armados=calcular_armados(model,args.cercos)
    with PdfPages(output,metadata={'Title':f'{args.archivo.stem} | Cálculo estructural','Subject':'Momentos, cortantes, axiles y armados'}) as pdf:
        for page,kind in enumerate(('M','V','N'),1):
            fig=pagina_esfuerzos(model,args.archivo,kind,page)
            pdf.savefig(fig); plt.close(fig)
        fig=pagina_armados(model,args.archivo,armados,args.recubrimiento,args.cercos)
        pdf.savefig(fig); plt.close(fig)
    print(f'\nPDF generado: {output.resolve()}')


if __name__=='__main__':
    main()

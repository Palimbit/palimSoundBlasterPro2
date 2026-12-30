#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plot measured RTL state traces; all plotted material is generated locally."""
import csv,json,os,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'work/plot-deps'))
os.environ.setdefault('MPLCONFIGDIR',str(root/'work/plot-cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from dac_switched_model import VOLT_BITS
result=json.loads((root/'build/dac-switched-final/result.json').read_text(encoding='utf-8'))
run=next(r for r in result['runs'] if r['clock_hz']==50000000 and r['sample_hz']==192000);rate=run['sample_hz']
with (root/'build/dac-switched-final'/run['name']/'trace.csv').open(newline='') as stream:rows=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(stream)]
fig,axes=plt.subplots(1,3,figsize=(14,4.3),layout='constrained');fig.patch.set_facecolor('#f5f7fa')
selected=[r for r in rows if r['segment'] in (1,2,3)];start=selected[0]['sample']
for key,label,color in [('filtered','Filtro','#1565c0'),('coupled','Tras acoplamiento, carga 10 kΩ','#d05b24')]:
    axes[0].plot([(r['sample']-start+1)/rate*1000 for r in selected[::16]],[r[key]/(1<<VOLT_BITS) for r in selected[::16]],label=label,color=color)
axes[0].axvspan(50,100,alpha=.13,color='#6e7d90',label='Mute ideal activo');axes[0].set(title='Mute con código DAC constante (255)',xlabel='Tiempo del modelo (ms)',ylabel='Tensión (V)');axes[0].legend(fontsize=8)
before=next(r for r in reversed(rows) if r['segment']==1);selected=[r for r in rows if r['segment']==2 and r['index']<40]
axes[1].plot([0]+[(r['index']+1)/rate*1e6 for r in selected],[before['filtered']/(1<<VOLT_BITS)]+[r['filtered']/(1<<VOLT_BITS) for r in selected],color='#1565c0',marker='.',label='C35: conserva su tensión al conmutar')
axes[1].set(title='Caída del filtro al activar el mute',xlabel='Tiempo desde la conmutación (µs)',ylabel='Tensión del filtro (V)');axes[1].legend(fontsize=8)
selected=[r for r in rows if r['segment']==9 and r['index']>=rate//1000][::128]
axes[2].plot([r['index']/rate for r in selected],[r['coupled']/(1<<VOLT_BITS) for r in selected],color='#d05b24',label='RTL')
anchor=next(r for r in rows if r['segment']==9 and r['index']==rate//10)
times=np.linspace(.1,.5,150);axes[2].plot(times,anchor['coupled']/(1<<VOLT_BITS)*np.exp(-(times-.1)/.2),'--',color='#263649',label='Referencia: τ ≈ 0,2 s')
axes[2].set(title='Descarga del acoplamiento, mute activo',xlabel='Tiempo en la cola (s)',ylabel='Tensión tras acoplamiento (V)');axes[2].legend(fontsize=8)
for ax in axes:ax.grid(alpha=.2);ax.set_facecolor('white')
fig.suptitle('Filtro conmutado y acoplamiento · circuito ideal con carga de prueba de 10 kΩ',fontsize=13,fontweight='bold')
fig.savefig(root/'outputs/DAC-Mute-Respuesta.png',dpi=155);plt.close(fig);print('DAC-Mute-Respuesta.png')

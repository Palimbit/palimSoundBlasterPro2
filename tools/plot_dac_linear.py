#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plot our calculated and simulated responses; no third-party images used."""
import csv,json,os,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
local_dependencies=root/'work/plot-deps'
if local_dependencies.is_dir():sys.path.insert(0,str(local_dependencies))
os.environ.setdefault('MPLCONFIGDIR',str(root/'work/plot-cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from dac_linear_model import analog,discrete,coefficients

result=json.loads((root/'build/dac-linear-qualified/result.json').read_text(encoding='utf-8'))
fig,axes=plt.subplots(1,2,figsize=(12,4.5),layout='constrained');fig.patch.set_facecolor('#f5f7fa')
freq=np.geomspace(50,22000,600)
continuous=[abs(analog(float(f))[0]*analog(float(f))[1]) for f in freq]
axes[0].semilogx(freq,20*np.log10(continuous),color='#202b3c',label='Circuito ideal continuo',linewidth=2)
colors={192000:'#1565c0',384000:'#d05b24'}
for rate in (192000,384000):
    lp,mix=coefficients(rate);response=[abs(discrete(lp,float(f),rate)*discrete(mix,float(f),rate)) for f in freq]
    axes[0].semilogx(freq,20*np.log10(response),color=colors[rate],label=f'Discreto {rate//1000} kHz',linestyle='--')
    run=next(r for r in result['runs'] if r['sample_hz']==rate and r['clock_hz']==50000000)
    axes[0].scatter([p['frequency_hz'] for p in run['analysis']['tones']],20*np.log10([p['observed'][1] for p in run['analysis']['tones']]),color=colors[rate],s=20,zorder=5)
    times=[];volts=[]
    with (root/'build/dac-linear-qualified'/run['name']/'trace.csv').open(newline='') as stream:
        for row in csv.DictReader(stream):
            if row['segment']=='2' and int(row['index'])/rate<.0006:
                times.append(int(row['index'])/rate*1000);volts.append(int(row['mixed'])/(1<<20))
    axes[1].plot(times,volts,color=colors[rate],label=f'RTL {rate//1000} kHz')
axes[0].set(xlabel='Frecuencia (Hz)',ylabel='Ganancia de la ruta DSP (dB)',title='Respuesta antes del acoplamiento de salida')
axes[0].legend(fontsize=8);axes[0].set_ylim(-48,-7)
axes[1].set(xlabel='Tiempo desde el escalón (ms)',ylabel='Tensión del mezclador (V)',title='Cambio de código 0 → 255; referencia ideal +5 V')
axes[1].axhline(0,color='#778899',linewidth=.6);axes[1].legend(fontsize=8)
for ax in axes:ax.grid(alpha=.22);ax.set_facecolor('white')
fig.suptitle('DAC, filtro y rama DSP del mezclador · simulación aislada',fontsize=13,fontweight='bold')
fig.savefig(root/'outputs/DAC-Respuesta.png',dpi=160);plt.close(fig)
print('DAC-Respuesta.png')

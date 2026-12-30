#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plot authored nominal equations and a qualified loaded-volume RTL trace."""
import csv,json,math,os,sys
from qualify_card import ROOT,sha,require
cache=ROOT/'work/volume-matplotlib';cache.mkdir(exist_ok=True)
os.environ['MPLCONFIGDIR']=str(cache)
sys.path.insert(0,str(ROOT/'work/plot-deps'))
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from dac_volume_model import passive,FRACTIONS,VOLT_BITS
from dac_switched_model import coupling
from dac_linear_model import analog

result=json.loads((ROOT/'build/dac-volume-final/result.json').read_text(encoding='utf-8'))
run=next(r for r in result['runs'] if r['clock_hz']==50000000 and r['sample_hz']==192000)
trace=ROOT/'build/dac-volume-final'/run['name']/'trace.csv';require(sha(trace)==run['trace_sha256'],'trace identity')
f=np.geomspace(.1,20000,900)
fig,(ax,bx)=plt.subplots(2,1,figsize=(10,8),layout='constrained')
colors=['#657589','#1c997f','#237ac7','#a34db5']
for setting in (1,2,3):
    response=[abs(analog(hz)[0]*analog(hz)[1]*passive(hz,setting)) for hz in f]
    ax.semilogx(f,20*np.log10(response),color=colors[setting],label=f'Fracción resistiva {FRACTIONS[setting]:g}')
ax.semilogx(f,[20*math.log10(abs(analog(hz)[0]*analog(hz)[1]*coupling(hz))) for hz in f],color='#657589',ls='--',label='Etapa anterior: carga de prueba 10 kΩ')
ax.set(xlabel='Frecuencia (Hz)',ylabel='Ganancia desde DAC ideal (dB)',ylim=(-100,0),title='Respuesta nominal hasta la entrada del TEA2025B')
ax.grid(True,which='both',alpha=.2);ax.legend(fontsize=9,loc='lower left')
t=[];cap=[];signal=[]
with trace.open(newline='') as stream:
    for row in csv.DictReader(stream):
        if int(row['segment'])==7 and int(row['index'])%32==0:
            t.append(1000*int(row['index'])/192000)
            cap.append(1000*int(row['input_cap'])/(1<<VOLT_BITS));signal.append(1000*int(row['input'])/(1<<VOLT_BITS))
bx.plot(t,cap,color='#237ac7',label='Tensión incremental de C1')
bx.plot(t,signal,color='#c86b22',label='Señal incremental en la entrada')
bx.set(xlabel='Tiempo desde pasar al mínimo (ms)',ylabel='Tensión (mV)',title='Cursor a masa: C1 conserva carga y se descarga (τ nominal = 0,3 s)')
bx.grid(alpha=.2);bx.legend(fontsize=9)
fig.suptitle('Modelo aislado: potenciómetro 10 kΩ, entrada típica 30 kΩ y C1 = 10 µF',fontsize=12)
fig.savefig(ROOT/'outputs/DAC-Volumen-Respuesta.png',dpi=150)
print('PASS nominal response plot, trace',run['trace_sha256'])

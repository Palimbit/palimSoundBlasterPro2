#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Select the local corrected CMS in copies of our historical build recipes."""
import argparse,json,os,subprocess,sys
from pathlib import Path
from qualify_card import ROOT,sha,require

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('suite',choices=['cms','opl','area'])
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--source',type=Path,required=True)
    a,extra=p.parse_known_args()
    out=a.output.resolve();source=a.source.resolve()
    require(out.is_relative_to(ROOT/'build') and source.is_relative_to(ROOT/'build'),'local build only')
    correction=json.loads((source.parent/'correction.json').read_text(encoding='utf-8'))
    require(sha(source)==correction['corrected_source_sha256'],'corrected source identity')
    require(sha(ROOT/'tools/prepare_cms_corrected.py')==correction['recipe_sha256'],'correction recipe identity')
    template=ROOT/'tools'/dict(cms='qualify_cms.py',opl='qualify_opl.py',area='synthesize_opl.py')[a.suite]
    historical=json.loads((ROOT/('docs/cms-validation.json' if a.suite=='cms' else 'docs/opl-validation.json')).read_text(encoding='utf-8'))
    hashes=historical['source_hashes'] if a.suite!='area' else historical['area']['cv']['manifest']['sources']
    require(sha(template)==hashes[template.relative_to(ROOT).as_posix()],'historical recipe unchanged')
    out.mkdir(parents=True,exist_ok=False)
    text=template.read_text(encoding='utf-8');old="ROOT/'reference/saa1099/saa1099.sv'"
    require(text.count(old)==1,'one CMS source selection')
    text=text.replace(old,'Path('+repr(source.as_posix())+')')
    provenance=dict(suite=a.suite,correction=correction,source=str(source),
        template_sha256=sha(template),recipe_sha256=sha(Path(__file__)))
    if a.suite=='area':
        tcl=ROOT/'synth/opl_area.tcl';require(sha(tcl)==hashes['synth/opl_area.tcl'],'historical Tcl unchanged')
        config=tcl.read_text(encoding='utf-8')
        oldroot='set root [file normalize [file join [file dirname [info script]] ..]]'
        oldcms='[file join $root reference saa1099 saa1099.sv]'
        require(config.count(oldroot)==1 and config.count(oldcms)==1,'Tcl patch sites')
        config=config.replace(oldroot,'set root [file normalize {'+ROOT.as_posix()+'}]')
        config=config.replace(oldcms,'[file normalize {'+source.as_posix()+'}]')
        target=out/'corrected_area.tcl';target.write_text(config,encoding='utf-8')
        require(text.count("ROOT/'synth/opl_area.tcl'")==2,'two Tcl references')
        text=text.replace("ROOT/'synth/opl_area.tcl'",'Path('+repr(target.as_posix())+')')
        provenance.update(tcl_template_sha256=sha(tcl),generated_tcl_sha256=sha(target))
    generated=out/'selected_recipe.py';generated.write_text(text,encoding='utf-8')
    provenance['generated_recipe_sha256']=sha(generated)
    env=os.environ.copy();env['PYTHONPATH']=str(ROOT/'tools')+os.pathsep+env.get('PYTHONPATH','')
    command=[sys.executable,'-X','utf8',str(generated),'--output',str(out/'results')]+extra
    code=subprocess.run(command,cwd=ROOT,env=env).returncode
    require(code==0,'selected suite failed')
    require(sha(source)==correction['corrected_source_sha256'],'source stable')
    require(sha(template)==provenance['template_sha256'] and sha(Path(__file__))==provenance['recipe_sha256'],'recipes stable')
    provenance.update(result='pass',results='results',external_sources_copied=False)
    (out/'selection.json').write_text(json.dumps(provenance,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()

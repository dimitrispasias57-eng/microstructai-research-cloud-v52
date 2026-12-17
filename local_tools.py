"""Local-only utilities. Do not mount path inputs on the public server."""
import json, io, zipfile
from pathlib import Path
import local_batch as batch
from local_batch import b, np, rpt, sha
import camera_workspace as camera
from studies import local_summary

def collect(folder):
    # Repeated exports of the same acquisition across builds count only once.
    seen={}
    for path in sorted(folder.glob('*.zip'),key=lambda f:f.stat().st_mtime):
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:raise ValueError('Unreadable ZIP.')
            meta=json.loads(z.read('record.json'))
            spec=meta['spec']
            if meta['key']!=sha(json.dumps(spec,sort_keys=True).encode()):raise ValueError('Invalid input digest.')
            if not all(sha(z.read(k))==v for k,v in meta['files'].items()):raise ValueError('Damaged results.')
            row=dict(meta['summary'])
            name=row.pop('bundle')
            if name!=path.name or len(spec['frames'])!=row['frames'] or len(meta['masks'])!=row['frames']:
                raise ValueError('Inconsistent coverage or bundle name.')
            code=row['code']
            if code in seen:
                old=seen[code]
                if old[0]!=row or old[1]!=meta['files']['results.csv'] or old[2]!=spec['frames'] or old[3]!=spec['preset']:
                    raise ValueError('Code reused for different inputs or outputs. Use a distinct run code.')
            seen[code]=(row,meta['files']['results.csv'],spec['frames'],spec['preset'],path)
    data=json.dumps([v[0] for _,v in sorted(seen.items())],indent=2,allow_nan=False).encode()
    local_summary(data)
    return data,{k:v[-1] for k,v in seen.items()}

def controls(positive,negative):
    all_frames=positive+negative
    if min(len(positive),len(negative))<3:raise ValueError('Use complete positive and negative sequences.')
    if len({(f['image'].shape,f['image'].dtype.str) for f in all_frames})!=1:raise ValueError('Control formats differ.')
    unique=set()
    for f in all_frames:
        h=sha(f['image'].tobytes())
        if h in unique:raise ValueError('Repeated pixels in control recordings. Check independence.')
        unique.add(h)
        f['sha256']=sha(f['payload'])
    return [positive,negative]

def paired(positive,negative,rate,n,kind,start=None):
    if not (2<=n<=12 and 0.001<=rate<=10000 and kind in ('No aggregation control','Other matched control','Blank field')):
        raise ValueError('Invalid search setup.')
    if start is not None and not 1<=start<=len(positive):raise ValueError('Review the onset position.')
    cfg=dict(base='USB camera RBC default',fps=rate,trials=n,mode=camera.CONTROL,control=kind,
             name='Local matched camera study',start=start)
    groups=controls(positive,negative)
    df,meta,figs,extras=camera.build_export(groups,cfg)
    if meta['negative_false_positive'] and 'camera_preset.json' in extras:raise RuntimeError('Preset gate failed.')
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('ranking.csv',rpt.csv_bytes(df))
        z.writestr('study.json',json.dumps(b.json_safe(meta),allow_nan=False))
        for k,v in {**figs,**extras}.items():z.writestr(k,v)
    return data.getvalue(),meta,df

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Export anonymous run summaries. Review codes before sharing.')
    parser.add_argument('folder',type=Path)
    p=parser.parse_args().folder
    raw,_=collect(p)
    (p/'summary.json').write_bytes(raw)
    print('Verified',len(json.loads(raw)),'runs.')

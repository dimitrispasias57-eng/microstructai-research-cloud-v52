"""Offline, whole-recording jobs. Never import into a public upload handler."""
from pathlib import Path
import argparse, csv, hashlib, io, json, os, re, tempfile, zipfile, html
import backend as b
import numpy as np
from PIL import Image

import extensions as ext
import reporting as rpt

def sha(buf):
    return hashlib.sha256(buf).hexdigest()

def packet(source, prefix, fps, budget):
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError('Enter the acquisition rate.')
    used=0
    frames=[]
    ids=[]
    def add(name, raw, index):
        nonlocal used
        with Image.open(io.BytesIO(raw)) as im:
            if im.mode not in ('RGB','L') or getattr(im,'n_frames',1)!=1:
                raise ValueError('Single-plane RGB or grayscale 8-bit images required.')
            used+=im.width*im.height
            if used>budget:
                raise ValueError('Complete recording exceeds this local memory budget. No partial output.')
            arr=np.asarray(im)
        if frames and frames[0]['image'].shape!=arr.shape:
            raise ValueError('Changing geometry or channels.')
        if name[0] in '=+-@' or any(ord(x)<32 for x in name):
            raise ValueError('Use neutral filenames.')
        frames.append(dict(name=name,payload=raw,image=arr))
        ids.append(dict(number=index,sha256=sha(raw)))
    if source.is_dir():
        matches=[]
        for f in source.iterdir():
            if f.suffix.lower() not in ('.png','.tif','.tiff','.bmp','.jpg','.jpeg'):continue
            if prefix and not f.stem.startswith(prefix):continue
            m=re.fullmatch(re.escape(prefix)+r'(\d+)',f.stem) if prefix else re.fullmatch(r'(.*?)(\d+)',f.stem)
            if not m:raise ValueError('Specify the exact common prefix before the frame digits.')
            matches.append((int(m.groups()[-1]),f,m.groups()[0] if not prefix else prefix))
        if not matches or len({p for _,_,p in matches})!=1:raise ValueError('Select one numbered sequence.')
        matches.sort()
        for i,(idx,f,_) in enumerate(matches):
            if idx!=matches[0][0]+i:raise ValueError('Duplicate or missing frame number.')
            add(f.name,f.read_bytes(),idx)
    elif source.suffix.lower() in ('.avi','.mov','.mp4') and source.is_file():
        import av
        with source.open('rb') as stream, av.open(stream,format='avi' if source.suffix.lower()=='.avi' else 'mov',options={'protocol_whitelist':'file,pipe'}) as video:
            if len(video.streams.video)!=1:raise ValueError('Supply one video stream.')
            st=video.streams.video[0]
            if not st.frames:raise ValueError('No declared frame count. Use a verified image sequence.')
            times=[]
            for j,frame in enumerate(video.decode(st),1):
                if frame.is_corrupt or frame.time is None:raise ValueError('Missing timing or broken frame.')
                times.append(frame.time)
                raw=io.BytesIO()
                frame.to_image().save(raw,format='PNG')
                add(f'frame_{j:08}.png',raw.getvalue(),j)
            if len(times)!=st.frames or not np.allclose(np.diff(times),1/fps,rtol=.002,atol=.00001):
                raise ValueError('Video incomplete or timing differs from stated frame rate. Use original numbered images.')
    else:raise ValueError('Select a local folder, AVI, MOV or MP4.')
    if len(frames)<3:raise ValueError('Recording too short.')
    return frames,ids

def run(job):
    source=Path(job['source'])
    dest=Path(job['out'])
    dest.mkdir(parents=True,exist_ok=True)
    tag=job['id']
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,62}',tag):raise ValueError('Use an anonymous code.')
    fps=float(job['fps'])
    frames,ids=packet(source,job.get('prefix',''),fps,int(job.get('pixels',60_000_000)))
    b.rbc_engine()
    from modules.calibration import load_camera_preset_json
    p=b.rbc_defaults()
    preset=Path(job['preset']).read_bytes() if job.get('preset') else None
    if preset:
        settings=load_camera_preset_json(preset)['settings']
        if settings.keys()-p.keys() or settings['matlab_fps']!=fps:
            raise ValueError('Incompatible settings or acquisition rate.')
        p.update(settings)
    p['matlab_fps']=fps
    if p['rbcAnalysisMethod']!='Standard RBC Gap Mode':raise ValueError('Requires Standard RBC Gap Mode.')
    spec=dict(id=tag,frames=ids,shape=frames[0]['image'].shape,fps=fps,preset=sha(preset) if preset else 'USB default',
              build=sha(Path(__file__).read_bytes()+Path(b.__file__).read_bytes()+(Path(__file__).parent/'VENDOR_MANIFEST.json').read_bytes()),
              source_names_sha256=sha(json.dumps([f['name'] for f in frames]).encode()))
    key=sha(json.dumps(spec,sort_keys=True).encode())
    target=dest/(tag+'-'+key+'.zip')
    if target.exists():
        with zipfile.ZipFile(target) as z:
            prev=json.loads(z.read('record.json'))
            if z.testzip() is None and prev['key']==key and all(sha(z.read(k))==v for k,v in prev['files'].items()):
                return dict(prev['summary'],resumed=True)
        raise ValueError('Corrupt checkpoint. Move aside and retry.')
    result=b.analyze_rbc(frames,p)
    df=result['metrics']
    if list(df.filename)!=[f['name'] for f in frames]:raise ValueError('Engine order mismatch.')
    qc=b.json_safe(result['params']['rbc_qc_summary'])
    masks=[sha(np.ascontiguousarray(v['mask'],dtype=np.uint8).tobytes()) for v in result['previews']]
    summary=dict(code=tag,frames=len(ids),first=ids[0]['number'],last=ids[-1]['number'],fps=fps,
                 start=qc.get('suggestedAnalysisStartFrame'),warnings=qc.get('badMaskFrameCount'),
                 implausible=qc.get('framesFailedImplausibleMask'),reliable=qc.get('reliableFrameCount'),bundle=target.name)
    parts={'results.csv':rpt.csv_bytes(df),'quality.json':json.dumps(qc,allow_nan=False).encode()}
    for j in sorted({0,len(ids)//2,len(ids)-1}):
        v=result['previews'][j]
        parts[f'panel_{j+1}.png']=b.native.png_bytes(rpt.panel(v.get('camera_crop_gray',v['image']),np.asarray(v['mask'],dtype=bool)))
    view=''.join(f'<tr><th>{k}</th><td>{html.escape(str(v))}</td></tr>' for k,v in summary.items() if k!='bundle')
    figs=''.join(f'<figure><img width="100%" src="{k}"><figcaption>Recording position {k[6:-4]}</figcaption></figure>' for k in parts if k.endswith('.png'))
    parts['report.html']=f"""<!doctype html><meta charset="utf-8"><title>{tag} | Local recording</title>
<style>body{{font:17px system-ui;color:#183748;max-width:980px;margin:4% auto;padding:12px}}th,td{{text-align:left;padding:5px 16px;border-bottom:1px solid #ccc}}figure{{margin:24px 0}}</style>
<h1>{tag} · RBC recording</h1><p>MicroStructAI 5.2 · Local research only. Positions refer to the available sequence. The first file may be later than acquisition onset. QC flags do not establish accuracy.</p><table>{view}</table>
<p>Inspect the complete results.csv and quality.json alongside these three review panels.</p>{figs}""".encode()
    record=dict(key=key,spec=spec,summary=summary,masks=masks,files={k:sha(v) for k,v in parts.items()})
    parts['record.json']=json.dumps(record,allow_nan=False).encode()
    with tempfile.NamedTemporaryFile(dir=dest,delete=False,suffix='.partial') as tmp:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in parts.items():z.writestr(k,v)
    with zipfile.ZipFile(tmp.name) as z:
        if z.testzip() is not None:raise ValueError('Archive verification failed.')
    os.replace(tmp.name,target)
    return dict(summary,resumed=False)

def worker(j):
    try:return run(j)
    except Exception as ex:return dict(code=j.get('id'),error=str(ex))

if __name__=='__main__':
    import multiprocessing as mp
    parser=argparse.ArgumentParser()
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--workers',type=int,choices=range(1,5),default=1)
    args=parser.parse_args()
    jobs=json.loads(args.manifest.read_text())
    b.verify_vendors();ext.verify_helpers()
    if not jobs or len({j['id'] for j in jobs})!=len(jobs):raise ValueError('Supply distinct job IDs.')
    with mp.get_context('fork' if os.name=='posix' else 'spawn').Pool(args.workers,maxtasksperchild=1) as pool:
        results=[]
        for row in pool.imap_unordered(worker,jobs):
            print(json.dumps(row),flush=True);results.append(row)
    raise SystemExit(int(any('error' in r for r in results)))

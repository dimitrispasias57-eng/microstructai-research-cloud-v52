"""Small, bounded research evaluations. All transformations fit inside each training fold."""
import csv, io, json, re, hashlib, math
import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import balanced_accuracy_score, cohen_kappa_score, confusion_matrix

def require(test, message):
    if not test:raise ValueError(message)

def token(s):
    return isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,47}',s)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def number(s):
    v=float(s)
    require(math.isfinite(v) and abs(v)<=1e10,'Use finite, bounded numeric values.')
    return v

def read(raw):
    require(0<len(raw)<=1024**2,'Upload up to 1 MiB.')
    lines=csv.reader(io.StringIO(raw.decode('utf-8-sig')),strict=True)
    names=next(lines,[])
    require(len(names)==len(set(names)) and 2<=len(names)<=18 and all(token(n) for n in names),'Check the header and duplicate columns.')
    rows=[]
    for line in lines:
        require(len(line)==len(names) and len(rows)<1000,'Use 1–1,000 complete rows.')
        rows.append(dict(zip(names,line)))
    require(rows and all(token(v.get('case_id')) for v in rows) and len({v['case_id'].casefold() for v in rows})==len(rows),'Use unique, short, anonymous case codes.')
    return rows

def agreement(raw):
    rows=read(raw)
    require(set(rows[0])=={'case_id','result','review_1','review_2'},'Use the external review template.')
    grades=['GOOD','MINOR_ERROR','MAJOR_ERROR','UNCERTAIN']
    masks=0; a=[];b=[];one=0
    for r in rows:
        x,y=r['review_1'],r['review_2']
        if r['result']=='ABSTAIN':
            require(not (x or y),'An abstention cannot have a mask grade.')
            continue
        require(r['result']=='MASK' and x in grades+[''] and y in grades+[''],'Check result and grade codes.')
        masks+=1
        if x and y:a.append(x);b.append(y)
        elif x or y:one+=1
    return dict(cases=len(rows),masks=masks,abstentions=len(rows)-masks,coverage=masks/len(rows),
                single_grade=one,ungraded=masks-one-len(a),paired=len(a),
                exact=sum(x==y for x,y in zip(a,b))/len(a) if a else None,
                kappa=float(cohen_kappa_score(a,b)) if len(set(a+b))>=2 else None,
                grade_order=grades,counts=confusion_matrix(a,b,labels=grades).tolist() if a else None,
                disagreements=[r['case_id'] for r in rows if r['review_1'] and r['review_2'] and r['review_1']!=r['review_2']],
                scope='One paired grade per available mask. No automatic acceptance or inference.',source_sha256=digest(raw))

def evaluate(raw,kind):
    rows=read(raw)
    classify=kind in ('mechanism','outlet')
    require(classify or kind=='mechanics','Unknown analysis.')
    core={'case_id','group','target','unit','source_id'}
    features=sorted(set(rows[0])-core)
    require(core<=rows[0].keys() and 1<=len(features)<=10 and all(re.fullmatch('x[0-9]{1,2}',k) for k in features),'Use the template with one to ten image descriptors x1, x2 and so on.')
    for field in ('source_id','group','unit'):
        require(all(token(r[field]) for r in rows),'Use short alphanumeric group, unit and source codes.')
    require(len(set(r['unit'] for r in rows))==1,'Use the same reference unit throughout.')
    require(len({r['source_id'].casefold() for r in rows})==len(rows),'Duplicate source. Aggregate repeated frames before fitting.')
    if classify:require(all(token(r['target']) for r in rows),'Use independent short class labels.')
    X=np.array([[number(r[f]) for f in features] for r in rows])
    y=np.array([r['target'] if classify else number(r['target']) for r in rows])
    g=np.array([r['group'].casefold() for r in rows])
    groups=sorted(set(g))
    require(3<=len(groups)<=50,'Provide 3–50 independent groups. Keep each donor in a single group.')
    require(2<=len(set(y)) and (not classify or len(set(y))<=8),'Use varying references or 2–8 classes.')
    seen={}
    for v,group in zip(X,g):
        require(seen.setdefault(tuple(v),group)==group,'Identical descriptor rows across groups. Check for leakage.')
    out=[];pred=[];truth=[];baseline=[]
    for group in groups:
        test=g==group;train=~test
        require(len(set(y[train]))>=2 and (not classify or set(y[train])==set(y)),'Every training fold must cover each class or have varying measurements.')
        require(np.any(np.ptp(X[train],axis=0)>0),'Training fold has no descriptor variation.')
        m=make_pipeline(StandardScaler(),LogisticRegression(C=1,class_weight='balanced',max_iter=1000) if classify else Ridge(alpha=1.0))
        m.fit(X[train],y[train])
        yh=m.predict(X[test])
        if classify:
            require(max(m[-1].n_iter_)<1000,'Fit failed to converge.')
            default=max(sorted(set(y[train])),key=lambda t:sum(y[train]==t))
        else:default=float(y[train].mean())
        for i,p in zip(np.flatnonzero(test),yh):
            truth.append(y[i].item());pred.append(p.item());baseline.append(default)
            out.append(dict(case_id=rows[i]['case_id'],held_out=group,reference=y[i].item(),estimate=p.item(),baseline=default))
    result=dict(kind=kind,groups=len(groups),observations=len(rows),unit=rows[0]['unit'],features=features,source_sha256=digest(raw),
                method='Leave one group out. Training-fold standardization and '+('balanced logistic regression, C=1' if classify else 'ridge regression, alpha=1'),
                scope='Exploratory cross-validation only. Labels, pair identity and group independence require external verification. No deployable model or clinical prediction.',
                held_out_rows=out)
    if classify:
        labels=sorted(set(truth))
        result.update(labels=labels,confusion=confusion_matrix(truth,pred,labels=labels).tolist(),balanced_accuracy=float(balanced_accuracy_score(truth,pred)),
                      baseline_balanced_accuracy=float(balanced_accuracy_score(truth,baseline)))
    else:
        errors=np.subtract(pred,truth)
        result.update(mae=float(np.abs(errors).mean()),baseline_mae=float(np.abs(np.subtract(baseline,truth)).mean()),bias=float(errors.mean()),rmse=float(np.sqrt((errors**2).mean())))
    return result

def scale(raw):
    rows=read(raw)
    require(set(rows[0])=={'case_id','axis','distance_um','pixels','setup'},'Use the scale template.')
    require(len(set(r['setup'] for r in rows))==1 and token(rows[0]['setup']),'Use one setup at a time.')
    values={'X':[],'Y':[]}
    for r in rows:
        um,px=number(r['distance_um']),number(r['pixels'])
        require(r['axis'] in values and um>0 and px>=1,'Use positive measurements and X or Y.')
        values[r['axis']].append(um/px)
    require(min(map(len,values.values()))>=2,'Supply two or more independent readings on each axis.')
    return dict(setup=rows[0]['setup'],source_sha256=digest(raw),axes={k:dict(n=len(v),um_per_pixel=float(np.mean(v)),sample_sd=float(np.std(v,ddof=1))) for k,v in values.items()},
                scope='Entered stage measurements only. No lens correction or automatic preset changes.')

def local_summary(raw):
    require(len(raw)<=32768,'Use a small anonymous summary JSON.')
    data=json.loads(raw)
    fields={'code','frames','first','last','fps','start','warnings','implausible','reliable'}
    require(isinstance(data,list) and 1<=len(data)<=100,'Provide 1–100 summaries.')
    for r in data:
        require(isinstance(r,dict) and set(r)==fields and token(r['code']),'Use the anonymous local summary file.')
        for k in fields-{'code','fps','start'}:
            require(type(r[k]) is int and 0<=r[k]<=10**8,'Invalid counts.')
        require(type(r['fps']) in (int,float) and number(r['fps'])>0 and r['frames']>=3 and r['last']-r['first']+1==r['frames'],'Check sequence length and fps.')
        require(all(r[k]<=r['frames'] for k in ('warnings','implausible','reliable')),'Frame counts cannot exceed length.')
        require(r['start'] is None or (type(r['start']) in (int,float) and 1<=r['start']<=r['frames'] and int(r['start'])==r['start']),'Invalid start.')
    require(len({r['code'] for r in data})==len(data),'Duplicate run code.')
    return dict(runs=len(data),frame_evaluations=sum(r['frames'] for r in data),rows=data,scope='Imported QC summaries only. Repeated settings can use the same frames.',source_sha256=digest(raw))

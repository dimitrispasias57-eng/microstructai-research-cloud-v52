"""Session-only research pages. No filesystem paths or model downloads from users."""
import csv, io, json
import streamlit as st
import pandas as pd
import studies as lab

NAME='Research workbench'
PATHS={'External mask review':'review','Whole recordings':'runs','Mechanism study':'mechanism','Mechanical references':'mechanics','Microscope scale':'scale'}
GUIDE={
'review':'Import a complete case list including each ABSTAIN. Leave missing grades empty. Enter one grade per reviewer for each mask. Keep reviewer identity and correspondence in your private study records. Live Astra-M2 is disabled.',
'runs':'Run complete sequences on your computer with the local companion. Import only its anonymous summary JSON. Counts refer to processing runs, including repeated settings. No images or filenames are required.',
'mechanism':'Test independently labelled classes with balanced logistic regression. Use image-derived descriptors only. Experimental group, treatment and filenames must never serve as ground truth for a mechanism.',
'mechanics':'Compare image descriptors to one independently measured reference endpoint per sample using ridge regression. Pair the correct samples at the same measurement level. A bulk reference cannot establish single-cell stiffness.',
'scale':'Enter at least two measurements per axis from a stage micrometer at the exact same setup and acquisition resolution. To calibrate segmentation, open Camera calibration separately.'}

def example(kind):
    if kind=='runs':
        return json.dumps([dict(code='Demo01',frames=119,first=1,last=119,fps=1.0,start=20,warnings=6,implausible=1,reliable=96),
                           dict(code='Demo02',frames=112,first=8,last=119,fps=1.0,start=16,warnings=12,implausible=0,reliable=84)]).encode()
    if kind=='scale':
        return b'case_id,setup,axis,distance_um,pixels\nA,Cam1,X,100,200\nB,Cam1,X,100,201\nC,Cam1,Y,100,199\nD,Cam1,Y,100,200\n'
    if kind=='review':
        return b'case_id,result,review_1,review_2\nC01,MASK,GOOD,GOOD\nC02,ABSTAIN,,\nC03,MASK,MINOR_ERROR,GOOD\nC04,MASK,MAJOR_ERROR,MAJOR_ERROR\nC05,MASK,UNCERTAIN,\n'
    rows=[['case_id','group','target','unit','source_id','x1','x2']]
    for i in range(12):
        signal=i%3
        target=['TypeA','TypeB','TypeC'][signal] if kind=='mechanism' else 2*signal+.1*(i%4)
        rows.append([f'S{i}',f'G{i//3}',target,'class' if kind=='mechanism' else 'arb',f'ID{i}',signal+.15*(i%4),i%5])
    buf=io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode()

def page(epoch):
    st.header(NAME)
    label=st.selectbox('Study',list(PATHS),key=f'study{epoch}')
    kind=PATHS[label]
    key=f'{epoch}_{kind}'
    st.write(GUIDE[kind])
    if kind in ('mechanism','mechanics'):
        st.info('Each row represents one independent source. Group by donor or experiment. The model holds one group out at a time and compares with a training-only baseline. Use x1 through x10 for measured inputs. No fitted model is saved.')
    if kind=='review':
        st.caption('Grades · GOOD, MINOR_ERROR, MAJOR_ERROR, UNCERTAIN. Agreement excludes abstentions and unpaired grades. Neither reviewer is assumed correct.')
    ext='json' if kind=='runs' else 'csv'
    sample=example(kind)
    st.download_button('Download synthetic template',sample,kind+'_example.'+ext,key='example_'+key)
    demo=st.toggle('Explore synthetic example',key='demo52_'+key)
    if demo:
        raw=sample
        st.warning('Synthetic example · software demonstration only')
    else:
        f=st.file_uploader('Anonymous study file',type=[ext],key='file52_'+key)
        if not f:return
        raw=f.getvalue()
        if raw==sample:
            st.warning('This file matches the synthetic template. Use the example switch to inspect it.')
            return
        if kind in ('mechanism','mechanics') and not st.checkbox('I verified source pairing, independent reference labels, feature selection and group assignments.',key='attest_'+key+lab.digest(raw)):
            return
    try:
        if kind=='review':result=lab.agreement(raw)
        elif kind=='scale':result=lab.scale(raw)
        elif kind=='runs':result=lab.local_summary(raw)
        else:result=lab.evaluate(raw,kind)
    except (ValueError,TypeError,KeyError,OverflowError,csv.Error) as err:
        st.error('Check the input format. '+str(err)[:160])
        return
    result.update(example=demo,version='5.2-research',research_use_only=True)
    st.divider()
    if kind=='review':
        m=st.columns(4)
        for col,n,v in zip(m,['Coverage','Abstentions','Paired grades','Exact agreement'],[f"{result['coverage']:.1%}",result['abstentions'],result['paired'],f"{result['exact']:.1%}" if result['paired'] else 'N/A']):
            col.metric(n,v)
        if result['counts']:
            st.caption('Rows show reviewer 1. Columns show reviewer 2.')
            st.dataframe(pd.DataFrame(result['counts'],index=result['grade_order'],columns=result['grade_order']))
        k=result['kappa']
        st.write('Cohen’s kappa · '+('undefined' if k is None else f'{k:.3f}'))
        st.write('Disagreements · '+(', '.join(result['disagreements']) or 'none among paired grades'))
    elif kind=='scale':
        for col,(axis,d) in zip(st.columns(2),result['axes'].items()):
            col.metric(axis+' · μm per pixel',f"{d['um_per_pixel']:.5f}")
            col.caption(f"SD {d['sample_sd']:.5f} · {d['n']} readings")
    elif kind=='runs':
        a,b=st.columns(2)
        a.metric('Complete runs',result['runs']);b.metric('Frame evaluations',result['frame_evaluations'])
        st.dataframe(result['rows'],hide_index=True)
    else:
        key_metric='mae' if kind=='mechanics' else 'balanced_accuracy'
        a,b,c=st.columns(3)
        a.metric('Held-out groups',result['groups'])
        b.metric('Mean absolute error' if kind=='mechanics' else 'Balanced accuracy',f'{result[key_metric]:.4f}')
        c.metric('Baseline',f"{result['baseline_'+key_metric]:.4f}")
        st.caption(result['method'])
        st.dataframe(result['held_out_rows'],hide_index=True)
    st.caption(result['scope'])
    st.download_button('Download study results',json.dumps(result,indent=2,allow_nan=False).encode(),('synthetic_' if demo else 'study_')+kind+'.json','application/json',key='download52_'+key)

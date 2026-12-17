"""Public benchmark UI. Shared caches contain only the published model and a lock."""
import csv
import datetime
import io
import json
import re
import threading
import uuid

import streamlit as st
from PIL import Image

import public_bench as b

NAME = 'Public data checks'
SECTIONS = ['DPC archive', 'New DPC crop', 'Motion study', 'RT-DC geometry', 'Camera & scale', 'Wider-field review']
POOLS = ['49 AI reviews', 'Major errors', 'Uncertain', 'Minor errors', 'Good', 'All proposals', 'Withheld', 'All 200 cases']


def jump(mode, section=None):
    epoch = st.session_state.epoch
    st.session_state['navigation' if not epoch else f'navigation_{epoch}'] = mode
    if mode == NAME:
        st.session_state[f'bench_section_{epoch}'] = section
    elif section:
        st.session_state[f'study{epoch}'] = section


def introduction():
    with st.container(border=True):
        st.subheader('Public data checks')
        st.write('Explore 49 AI reviews, run a new DPC crop on the host CPU, or repeat the motion and geometry studies.')
        for col, label in zip(st.columns(4), SECTIONS[:4]):
            col.button(label, on_click=jump, args=(NAME, label), use_container_width=True)
        st.caption('First Cellpose run · 125 proposals from 200 crops · 75 withheld. AI review never supplies human approval.')
        st.button('Wider-field review', on_click=jump, args=(NAME, SECTIONS[5]))
        st.write('9 improved proposals and 22 recovered cases · 43 unresolved. Compare all 74 outcomes and download the selected masks.')


@st.cache_resource(show_spinner=False)
def worker():
    return b.load_net(), threading.Lock()


def display(pic, caption):
    factor = max(1, min(10, 850 // pic.shape[1]))
    image = Image.fromarray(pic)
    st.image(image.resize((image.width * factor, image.height * factor), Image.Resampling.NEAREST), caption=caption)


def run_crop(x):
    if x.min() == x.max():
        return None, 'constant image'
    with st.spinner('Checking weights and running Cellpose on CPU…'):
        net, lock = worker()
        with lock:
            return b.propose(net, x)


def grade_form(code, raw, out, pic, ai, origin):
    sig = b.sha(raw) + b.sha(out)
    ledger = st.session_state.setdefault('bench_ledger', {})
    history = ledger.get(sig, [])
    with st.expander('Record a separate human review'):
        st.caption('Use a pseudonymous code. Save the ZIP before clearing this session.')
        with st.form('bench_grade_' + sig, clear_on_submit=True):
            reviewer = st.text_input('Reviewer code', max_chars=20)
            grade = st.radio('Boundary assessment', b.GRADES, horizontal=True, index=None)
            checked = st.checkbox('I personally inspected the original image, mask and boundary.')
            if st.form_submit_button('Save assessment'):
                if not (checked and grade and re.fullmatch('[A-Za-z0-9_-]+', reviewer)):
                    st.warning('Choose a grade, enter a reviewer code and confirm inspection.')
                elif len(history) >= 50 or sum(map(len, ledger.values())) >= 1000:
                    st.warning('Review limit reached. Download the record before clearing this session.')
                else:
                    history.append(dict(reviewer=reviewer, grade=grade, inspected=True, revision=uuid.uuid4().hex,
                                        utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
                    ledger[sig] = history
        if history:
            st.dataframe(history, hide_index=True)
    st.caption(f'Human reviews in this session · {len(history)}. No automatic acceptance or measurements.')
    st.download_button('Download mask and review history', b.bundle(code, raw, out, pic, ai, history, origin),
                       code + '_DPC.zip', 'application/zip', key='zip_' + sig, on_click='ignore')


def review_table(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['case_id','reviewer_type','grade','rationale','source_sha256','mask_sha256','human_approval'])
    for r in rows:
        if 'ai_review' in r:
            a = r['ai_review']
            w.writerow([r['code'], 'AI', a['grade'], a['rationale'], r['source'], r['mask'], 'no'])
    return buf.getvalue().encode()


def archive_page():
    data = b.archive()
    rows = data['rows']
    st.subheader('49 additional proposals')
    st.write('Cellpose returned a mask on 49 of 94 crops where the archived Astra-M2 run withheld one. '
             '76 had both proposals, 30 had only Astra-M2 and 45 had neither. Live Astra-M2 remains disabled.')
    for col, label in zip(st.columns(4), b.GRADES):
        col.metric(label.replace('_', ' ').title(), sum(r.get('ai_review', {}).get('grade') == label for r in rows))
    st.caption('AI visual inspection by Codex · 17 Dec 2026 · no human approval. Uncertain means the visible boundary could not be judged confidently.')
    with st.expander('Review criteria, coverage and download'):
        st.write('Good indicates a plausible outline. Minor errors affect a local edge. Major errors suggest a missing region or a crossing into another structure. This visual screen was exploratory and unblinded.')
        st.write('Across 200 crops, 125 had a proposal, 71 had no instance and four lacked a central instance. Mean Dice 0.934 and IoU 0.880 apply only to the 125. Published masks from the same model family guided crop selection. Independent accuracy remains unknown.')
        st.download_button('Download 49 AI reviews', review_table(rows), 'AI_reviews_49.csv', 'text/csv', on_click='ignore')
        st.download_button('Download all 200 case records', b.asset('archive.json'), 'DPC_archive.json', 'application/json', on_click='ignore')
    a, c = st.columns(2)
    pool = a.selectbox('Case list', POOLS)
    grade = dict(zip(POOLS[1:5], ['MAJOR_ERROR','UNCERTAIN','MINOR_ERROR','GOOD'])).get(pool)
    def show(r):
        if grade:
            return r.get('ai_review', {}).get('grade') == grade
        if pool == POOLS[0]:
            return 'ai_review' in r
        if pool == 'All proposals':
            return 'mask' in r
        if pool == 'Withheld':
            return 'mask' not in r
        return True
    subset = {r['code']: r for r in rows if show(r)}
    code = c.selectbox('Archive code', list(subset), key='bench_code_' + pool)
    row = subset[code]
    raw, out = b.fetch(row)
    x = b.decode(raw)
    if out is None:
        display(x, code + ' · original crop')
        st.warning('Proposal withheld · ' + row['status'])
    else:
        pic = b.panel(x, out)
        display(pic, code + ' · source / mask / orange outline · magnified native pixels')
        ai = row.get('ai_review')
        if ai:
            call = st.error if ai['grade'] == 'MAJOR_ERROR' else st.info if ai['grade'] == 'GOOD' else st.warning
            call('AI review · **' + ai['grade'] + '** · ' + ai['rationale'])
        else:
            st.caption('Outside the 49-case AI review.')
        grade_form(code, raw, out, pic, ai, 'erythroSight archive')
    if st.button('Recompute selected crop on CPU'):
        updated, reason = run_crop(x)
        if updated == out and reason == row['status']:
            st.success(code + ' · CPU result matches the archive exactly.')
        else:
            st.warning('Recomputed outcome differs. The archive and reviews are unchanged.')
    st.download_button('Download source crop', raw, code+'.png', 'image/png', on_click='ignore')


def upload_page(epoch):
    st.subheader('Single-cell proposal')
    st.write('Use a centred grayscale DPC crop, 20–256 pixels per side. The host processes one 8-bit PNG up to 1 MiB. Use only authorised, non-identifiable data.')
    upload = st.file_uploader('DPC crop', type=['png'], key=f'bench_crop_{epoch}')
    state = st.session_state
    if not upload or upload.size > 1024**2:
        state.pop('bench_result', None)
        if upload:
            st.warning('Maximum size is 1 MiB.')
        return
    raw = upload.getvalue()
    sig = b.sha(raw)
    if state.get('bench_result', (None,))[0] != sig:
        state.pop('bench_result', None)
    x = b.decode(raw)
    if st.button('Generate proposal on CPU'):
        state.pop('bench_result', None)
        state.bench_result = (sig, *run_crop(x))
    if 'bench_result' not in state:
        return
    _, out, reason = state.bench_result
    if out is None:
        st.warning('Proposal withheld · ' + reason)
        return
    pic = b.panel(x, out)
    display(pic, 'Source / mask / orange outline · display magnification only')
    st.caption('No AI grade is generated for uploaded images.')
    grade_form('Crop-'+sig[:10], raw, out, pic, None, 'session upload')


def motion_page():
    st.subheader('Flipping or tank-treading?')
    st.write('Compare 20 tiles with a single tile on 284 published example strips, 142 per class. '
             'Each fit holds out one of three filename groups. The groups have no verified donor mapping.')
    st.caption('[Darrin et al. · Stage 2 demo](https://github.com/icannos/redbloodcells_disease_classification/tree/master/Stage_2/data) · derived features only. No raw tracks or physical timing.')
    if st.button('Run both motion studies'):
        st.session_state.pop('bench_motion', None)
        st.session_state.bench_motion = b.motion()
    if 'bench_motion' not in st.session_state:
        return
    scores = st.session_state.bench_motion
    for col, (k, result) in zip(st.columns(2), scores.items()):
        col.metric('Full strip' if k == 'sequence' else 'First tile', f"{result['balanced_accuracy']:.1%}")
        col.caption(f"Balanced accuracy · training majority {result['baseline_balanced_accuracy']:.1%}")
        col.table([dict(Reference=label, **dict(zip(result['labels'], counts))) for label, counts in zip(result['labels'], result['confusion'])])
        col.download_button('Download ' + k.replace('_',' ') + ' features', b.asset(k+'.csv'), k+'.csv', 'text/csv', on_click='ignore')
    st.caption('Columns show predicted motion. Descriptors summarize contrast spread, orientation and variation. Standardization uses training rows only.')
    st.warning(scores['sequence']['scope'])
    st.download_button('Download motion results', json.dumps(scores, indent=2).encode(), 'motion_checks.json', 'application/json', on_click='ignore')


def geometry_page():
    st.subheader('Reconstruct 22,000 outlines')
    st.write('Rebuild each filled mask from its published contour and compare its SHA-256 with the reference. Check both areas in squared pixels and convex hull circularity within 0.000001.')
    st.caption('[Rosendahl et al. · RT-DC](https://doi.org/10.6084/m9.figshare.7771184.v2) · CC0 · reticulocytes.rtdc. One constant source image was retained for this contour-only test.')
    if st.button('Check all 22,000 events'):
        st.session_state.pop('bench_geometry', None)
        with st.spinner('Filling contours and comparing hashes…'):
            st.session_state.bench_geometry = b.geometry()
    result = st.session_state.get('bench_geometry')
    if result:
        (st.success if result['passed'] else st.error)(f"{result['mask_matches']:,} / 22,000 masks match · " + ('geometry checks passed' if result['passed'] else 'check discrepancies'))
        st.table([{'Quantity': k, 'Maximum absolute error':f'{v:.6g}'} for k, v in result['maximum_errors'].items()])
        st.warning(result['scope'])
        st.download_button('Download geometry results', json.dumps(result, indent=2).encode(), 'geometry_checks.json', 'application/json', on_click='ignore')
    st.button('Open mechanical reference study', on_click=jump, args=('Research workbench','Mechanical references'))


def context_page():
    import zipfile
    data = json.loads(b.asset('context.json'))
    rows = data['rows']
    archive = {r['code']: r for r in b.archive()['rows']}
    picks = {'Improved', 'Recovered'}
    improved = sum(r['decision'] == 'Improved' for r in rows)
    recovered = sum(r['decision'] == 'Recovered' for r in rows)
    st.subheader('One wider-field pass')
    st.write('Using the original public microscope fields, we tried four fixed views per case. The results below are precomputed for these 74 crops. The first run and its grades stay in DPC archive.')
    for col, label, value in zip(st.columns(3), ['Improved', 'Recovered', 'Unresolved'], [f'{improved} of 29', f'{recovered} of 45', 74-improved-recovered]):
        col.metric(label, value)
    st.caption('AI visual screening only. No human approval. The published outlines came from the same model family. This comparison cannot establish independent accuracy.')
    with st.expander('How cases were selected'):
        st.write(data['criteria'])
        st.write('The model ran on 112, 192, 160 and 208 pixel windows. Each vote used a connected central candidate inside the original crop. Candidates with at least 0.70 intersection over union with the most representative mask voted on each pixel. Ties used that representative mask.')
        st.write('Withheld means fewer than two agreeing views. Needs review means the visual grade or overlap fell short. Keep original means a visually plausible revision failed to improve overlap. These decisions never replace any earlier file.')
    st.caption('[Shrestha et al., erythroSight (2024)](https://doi.org/10.20383/103.0916) · CC BY 4.0 · derived masks and AI review.')
    options = ['Selected proposals','Improved','Recovered','Unresolved','All 74 cases']
    def match(r, group):
        if group == options[0]:
            return r['decision'] in picks
        if group == 'Unresolved':
            return r['decision'] not in picks
        return group == options[-1] or r['decision'] == group
    left, right = st.columns(2)
    group = left.selectbox('Outcome', [g for g in options if any(match(r, g) for r in rows)])
    cases = {r['code']:r for r in rows if match(r, group)}
    code = right.selectbox('Comparison case', list(cases), key='context_code_' + group)
    record = cases[code]
    source, old = b.fetch(archive[code])
    if b.sha(source) != record['source']:
        raise ValueError('Original crop mismatch.')
    x = b.decode(source)
    st.write(f"**{code} · {record['decision']}** · {record['support']} of 4 views agree")
    if old is not None:
        display(b.panel(x, old), 'Earlier proposal · ' + record['previous'] + f" · Dice {record['previous_dice']:.3f}")
    else:
        st.caption('Earlier outcome · neither workflow returned a mask.')
    with zipfile.ZipFile(io.BytesIO(b.asset('context.zip'))) as z:
        def load_mask(r):
            raw = z.read(r['code'] + '.png')
            if b.sha(raw) != r['sha256']:
                raise ValueError('Wider-field mask mismatch.')
            return raw
        if 'sha256' in record:
            out = load_mask(record)
            pic = b.panel(x, out)
            display(pic, f"Wider field · source / mask / outline · Dice {record['dice']:.3f}")
        else:
            display(x, 'Original source · no qualifying central instance')
        st.info('AI review · **' + record['grade'] + '** · ' + record['note'])
        if record['decision'] in picks:
            grade_form(code, source, out, pic, record, 'Wider-field proposal · AI screened')
        else:
            st.warning('No replacement selected. This case is excluded from the proposal download.')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as package:
            package.writestr('all_74_decisions.json', json.dumps(data, indent=2))
            for r in rows:
                if r['decision'] in picks:
                    package.writestr('proposals/' + r['code'] + '.png', load_mask(r))
    st.download_button('Download selected proposals and 74 decisions', buf.getvalue(), 'wider_field.zip', 'application/zip', on_click='ignore')
    st.caption('This batch contains AI-screened proposals and the complete decision log. Download any separate human review using the individual case button.')


def page(epoch):
    st.header(NAME)
    label = st.radio('Public workflow', SECTIONS, horizontal=True, key=f'bench_section_{epoch}')
    if label in SECTIONS[:2]:
        st.caption('[Shrestha et al. · erythroSight (2024)](https://doi.org/10.20383/103.0916) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · sickle20230404 · Cellpose 2.3.2 · derived masks and assessments. Research only.')
        if label == SECTIONS[0]:
            archive_page()
        else:
            upload_page(epoch)
    elif label == SECTIONS[2]:
        motion_page()
    elif label == SECTIONS[3]:
        geometry_page()
    elif label == SECTIONS[5]:
        context_page()
    else:
        st.subheader('Camera controls and physical scale')
        st.write('Use independently confirmed positive and negative sequences from the same setup. Preserve resolution, optics and frame rate. Record onset independently. Keep long or private recordings on the desktop.')
        st.button('Compare camera controls', on_click=jump, args=('Camera calibration',))
        st.write('Measure a stage micrometer at the acquisition settings. Enter at least two known intervals per axis. The public RT-DC scale applies only to its source instrument.')
        st.button('Open microscope scale', on_click=jump, args=('Research workbench','Microscope scale'))

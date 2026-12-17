# MicroStructAI Research Cloud v5.2 · Research candidate

This independent research candidate builds on v5.1. The earlier 26 hosted
workflow passes apply to v5.1. This candidate has its own acceptance record.

## Research workbench

The workbench provides paired review agreement, complete recording summaries,
grouped classification and regression studies, and stage micrometer scale
estimates. Each page has a synthetic file template and a downloadable JSON
result. A group represents a donor or experiment. Keep related observations
together. Use independent labels and measured descriptors. Never use targets,
donor identity, outcome proxies or post-outcome values as predictors.

The models are fitted only for a supplied evaluation. Every group is left out
once. These pages do not assign mechanisms or infer mechanical properties from
new images. All results are exploratory. No external API or paid inference
is used. The existing Native model has a different scope from Astra-M2.

## Local whole-recording companion

Use the pinned environment locally. Run `python local_batch.py jobs.json` in
this directory. A manifest is a JSON array, for example

```json
[{"id":"R01","source":"/data/run01","prefix":"frame_","fps":1,"out":"/data/results"}]
```

Use a neutral run code. An optional preset path selects a camera JSON.
Use the exact prefix preceding the frame numbers. Preserve the full source.
Only one numbered sequence per job is accepted. For local AVI, MOV or MP4
supply the path and documented rate. Verify video decoding against the source
before research use. For lossless native acquisition prefer original frames.
The default budget is 60 million pixels per complete run. Memory use depends
on image content. Use one worker unless sufficient RAM is available. The tool
reuses verified completed runs and restarts an interrupted recording from its
beginning. A gap, timing mismatch or resource limit blocks a partial result.
Each ZIP includes private filenames, panels, hashes and measurements.
Extract the ZIP before opening the HTML report.

Run `python local_tools.py /data/results` to create summary.json. Verify codes
and content before importing the summary into the workbench. Keep credentials,
private images and full research archives off the public server.

## Dynamic reports from Native observations

Review each frame in **RBC Morphology**. In **Deformation / Dynamic Morphology**,
choose **Approved native observations**, confirm same-cell identity and enter
the acquisition times in seconds. Every frame needs a usable review.
The HTML report shows the review history for each frame and marks the decision
used. The ZIP includes the same history in provenance.json and a separate
native_review_history.csv. The measurement table in results.csv is unchanged.
Use non-identifying reviewer labels and notes. Revising a Native decision
requires a new linked analysis. Earlier downloads remain snapshots.

## Camera calibration

Choose **Camera calibration**. Upload one complete positive sequence and, when
available, an independent negative sequence from the same setup. Confirm order,
frame rate and matching acquisition. Select a base and 2–12 candidates. The
original grid, scoring and confidence rules are used. Searches are bounded to
40 combined images, 120 frame evaluations and 12 million channel-pixels across
trials. Inspect all overlays and warnings, including maximum-gap filtering.
A flagged false positive prevents preset download. For a real setup, import the
JSON explicitly in **RBC Aggregation / Spatial Structure**. The built-in synthetic
example only tests the workflow. It cannot establish a camera's performance.

## Modules

- Native RBC morphology: unchanged v1.1 U-Net/refinement/QC; centred native
  96×96 grayscale DPC crops only; every mask requires human approval.
- RBC aggregation/spatial structure: preserved classical RC2 gap engine,
  QC, SASI, GapScore, PTI and AggIndex. Exploratory, not rheologically validated.
- Temporal analysis: image-sequence metric handoff and strict timestamp/CSV
  analysis. Event/baseline/timing qualifications remain explicit.
- Dynamic morphology: supplied reviewed same-cell masks or approved native
  observations. Identity must be documented. Not membrane stiffness.
- General structure: original grayscale/RGB images, explicit channel/target,
  optional ROI/illumination correction, experimental proposals and review;
  connected-region, topology, network, thickness, spectral descriptors and PCA.
- Reference comparison: supplied binary masks at identical pixel geometry.
- Session-local CSV, figures, HTML reports and ZIP provenance exports.
- Supplied-instance morphology, explicit separate-cell stacks and nonoverlapping
  field summaries; legacy perimeter conventions remain separately labelled.
- Clot phase proposals with context/review gates; no validated fibrin recognition.
- Structural detail, perturbation checks, supplied XML tracks, device-distance
  analysis and descriptive/reference-table comparison.
- Sealed historical classical proposals with explicit accept/reject/replacement.
- Standalone PCA, stored multi-sample comparisons and bounded upload-only batches.
- Historical Object Recording: four unchanged historical methods and their
  original controls, optical/POD results, review and exports; a separate
  measurement contract from the main General Structural Analysis route.
- Restored RBC mask/POD, optical/mask and automatic-start diagnostics, paired
  reference plots and independent-recording summary figures.
- A visible Advanced M2 evidence page; no live external-model calls.

Scientific source copies and weights are checked against VENDOR_MANIFEST.json.
Additional exact historical helpers are checked against HELPER_MANIFEST.json.
No training, model substitution or external inference is performed.

## Run

Python 3.13, `pip install -r requirements.txt`, `streamlit run app.py`.
Linux installs CPU-only PyTorch. No API credentials or paid services are needed.
This release uses its own Streamlit deployment. Acceptance records stay outside the public app package.

## Limits and privacy

Uploaded images and generated results stay in session memory, not a shared
application output directory. Only the read-only model is cached. Hosted upload
necessarily sends files to Streamlit. This is not a confidential clinical-data
platform. Use only authorised, non-identifiable research data. Export before
refresh, sleep, disconnect or clearing a session.
Do not upload protected health information (PHI), patient identifiers or
confidential datasets. This free research app is not a clinical-data service.

Classical uploads: maximum 200 files, 8 MiB each, 32 MiB total, 1 million spatial
pixels per image and 16 million channel-pixels per run. Native: maximum 50 crops,
1 MiB each and 16 MiB total. No silent resizing/thinning. Larger complete
recordings remain LOCAL/ADVANCED ONLY. General and RBC accept flat folders and bounded MP4, MOV
and AVI recordings with supported 8-bit streams and 2–200 timestamped frames.
Variable timing requires General. Confirm the presentation clock matches acquisition.
External evidence tools audit supplied records and reference pairs. They perform
no external model calls, mechanical prediction or mechanism classification.
Do not split one temporal recording merely to evade limits.

All numerical results are research descriptors. Connected components do not
establish cell identity; repeated observations are not independent cells.
No diagnosis, clinical accuracy, aggregation diagnosis, RheoScan equivalence,
yield stress, membrane stiffness or mechanical deformability is claimed.

## Attribution and licensing

Native training source: erythroSight, Shrestha et al. (2024), FRDR DOI
[10.20383/103.0916](https://doi.org/10.20383/103.0916), CC BY 4.0.
Reference-outline rasterisation, centred cropping, train-only augmentation and
from-scratch model training were performed. References were published Cellpose
outlines, not manual ground truth. No Cellpose weights or Astra outputs were used
for training. Dataset authors do not endorse the app. No raw biological images,
participant mappings, reviewer identities or credentials are distributed.

MicroStructAI code is the project owner's existing research software. This release grants no additional licence for historical code.
Dependencies retain their own licences. PyTorch, NumPy, SciPy, scikit-image,
pandas, scikit-learn, matplotlib, Pillow, Streamlit, PyAV and tifffile are installed
from their normal distributions, with upstream notices intact.

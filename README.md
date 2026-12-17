# Tux3 — TuxFlow BCI Experiment

This branch migrates the original TuxFlow experimental
pipeline to OpenViBE 3.6 and a modern version of
Extreme Tux Racer, while retaining the original
experimental principles and feedback bias mechanism.

## Modern environment

- Ubuntu 24.04 LTS
- OpenViBE 3.6.0
- Python 3.12
- NumPy, SciPy and pylsl
- Extreme Tux Racer 0.8.4 with BCI modifications
- Direct LSL communication between OpenViBE and Tux Racer
- LSL2Joy is no longer required

Tux Racer repository:
https://github.com/jelenaLis/tux-bci-modern

Tux Racer branch: bci-calibration
Validated Tux Racer version: v0.4-calibration-experiment

## Experimental conditions

Two dedicated characters and courses are available:

- Calibration Tux: translucent light-blue character,
  associated with the BCI Calibration course.
- Experimental Tux: opaque blue character,
  associated with the BCI Original course.

Both courses use the historical BCI task structure.
Calibration uses sham feedback, whereas experimental
runs use classifier-driven feedback.

## Main OpenViBE scenarios

| Step | Scenario | Purpose |
|---|---|---|
| 0 | mi-csp-0-signal-monitoring.xml | EEG monitoring |
| 1 | mi-csp-1-acquisition.xml | Real EEG calibration |
| 1bis | mi-csp-1bis-frequencyBandSelection.xml | Frequency selection |
| 2 | mi-csp-2-train-CSP.xml | CSP training |
| 3 | mi-csp-3-classifier-trainer.xml | SVM training |
| 4 | mi-csp-4-online_noadapt_fix.xml | Unbiased feedback |
| 4 | mi-csp-4-online_adapt_positif_fix.xml | Positive feedback bias |
| 4 | mi-csp-4-online_adapt_negatif_fix.xml | Negative feedback bias |

The real EEG scenarios require further hardware validation.
Differences between historical and _fix variants remain
to be reviewed before finalizing the experimental pipeline.

## Synthetic EEG validation pipeline

Synthetic EEG allows testing the complete BCI pipeline
without an EEG amplifier or human participant.

Run the scenarios in the following order:

1. mi-csp-1-acquisition-synthetic.xml
2. mi-csp-1bis-frequencyBandSelection.xml
3. mi-csp-2-train-CSP.xml
4. mi-csp-3-classifier-trainer.xml
5. cross_mi-csp-5-replay-synthetic.xml
6. mi-csp-4-online-synthetic.xml

The replay scenario is used for offline technical
verification and is not required for every experimental run.

Frequency selection, CSP and classifier training scenarios
are shared with the real EEG pipeline. Input recordings,
channel selection and configuration paths must be set
appropriately.

### Synthetic EEG characteristics

- Sampling frequency: 500 Hz
- Ten EEG channels
- Simulated mu activity between 10 and 14 Hz
- Contralateral ERD at C3 and C4
- Motor imagery state controlled by Tux Racer markers
- Implemented in scripts/python/synthetic_mi_tux.py

Synthetic recordings are intended for technical validation,
not for evaluating human BCI performance.

### Synthetic configuration files

The validated synthetic pipeline uses:

- signals/synthetic_frequencyBandSelected.cfg
- signals/csp-spatial-filter.cfg
- signals/synthetic_classifier.cfg

The CSP configuration is currently shared by name with
the real EEG pipeline. Avoid overwriting configurations
belonging to another participant or experiment.

## Starting an online run

1. Launch Tux Racer using `./launch_bci.sh` from the Tux Racer source repository, or `tux-bci` if the optional Bash alias is configured.
2. Leave Tux Racer in the menu.
3. Open and start the appropriate OpenViBE scenario.
4. Wait for "Connected to: Tuxracer channels: 1".
5. Select the appropriate character and BCI course.
6. Start the run.

IMPORTANT: Tux Racer must be running before the
OpenViBE scenario is started. Otherwise, the LSL
stimulation reader may fail during initialization.
OpenViBE may continue running without receiving trial
markers, leaving Tux unable to respond to classifier
commands.

If this happens, stop and restart the OpenViBE
scenario after launching Tux Racer.

The BCI launcher must enable the hyperplane LSL
input stream and Tux Racer stimulation markers.

## Feedback bias configuration

Feedback manipulation is implemented in
ov_bias_adapt_classifier_vidaurre.py.

The following settings isolate the feedback bias mechanism:

| Setting | Unbiased | Positive | Negative |
|---|---|---|---|
| Center | false | false | false |
| Adapt | false | true | true |
| Bias negative | false | false | true |
| Fake output | false | false | false |
| Performance computations | false | false | false |

These settings are intended for technical validation.
They do not yet constitute the final participant protocol.

For sham calibration, Fake output is enabled.

The original beta CDF feedback transformation is retained,
with fixed shift parameters of 0.33.

The Python box produces four channels:

1. orig_classifier
2. centered_classifier
3. biaised_classifier
4. enabled_classifier

Only the fourth channel is used for steering Tux Racer.
The original classifier output is retained independently
of feedback manipulation.

## Validation status

- [x] OpenViBE 3.6 Python runtime
- [x] Direct LSL communication with Tux Racer
- [x] Synthetic EEG acquisition
- [x] Sham calibration feedback
- [x] Frequency band selection
- [x] CSP training
- [x] SVM training
- [x] Offline synthetic classifier replay
- [x] Real-time synthetic unbiased feedback
- [x] Separate calibration and experimental characters
- [x] Stable terrain rendering
- [x] Improved inter-trial physical centring
- [x] Online steering with feedback adaptation enabled
- [ ] Quantitative positive feedback bias validation
- [ ] Quantitative negative feedback bias validation
- [ ] Run-level performance computation validation
- [ ] Leakage-free trial-level cross-validation
- [ ] Real EEG acquisition and online validation
- [ ] SOFA integration
- [ ] Participant pilot study

## Historical documentation

The following section preserves the original TuxFlow
experimental documentation for reproducibility.

---

Running the tuxflow experiment, (sometimes) biasing the classifier output to boost flow with a Tux racer game.

# How-to Tux2

Using Brain Products Liveamp, 32 electrodes.

Tested with OpenViBE 2.2.0 with Python 2.7 (windows & linux), R 3.4.4 through RKward (windows & linux).

Launch OpenViBE server, select liveamp driver, 32 electrodes, 500 Hz, with accelerometer. Set drift to 10ms. Use chunk size 4.

## Setup

Run`mi-csp-0-signal-monitoring.xml` -- also possible check impedance through OpenViBE server.

## Get Calibration data

Acquisition: launch tux, launch scenario `mi-csp-1-acquisition.xml` until end circuit. Two times.

Concatenation: run `scripts/R/concatenate.R` (cd to script directory first)

Select frequency: scenario `mi-csp-1bis-frequencyBandSelection.xml`

## Cross-validation

NB: most of the code is takef from http://openvibe.inria.fr/tutorial-how-to-cross-validate-better/ ; see original scripts for more info. CSV Writer/Reader still use deprecated box because the new one at the moment necessitate a (useless here) signal stream, and do not let customize separators. Beware: match "cross_*" OpenViBE scenarios with their "regular" counterparts (e.g. filtering, epoching, etc.).

Requires "XML" library installed on R.

Run `scripts/R/extract-labels.R`, `scripts/R/generate-folding.R`, `scripts/R/crossvalidate.R`, `scripts/R/aggregate.R`.

## Machine learning

Train spatial filter: `mi-csp-2-train-CSP.xml`

Train classifier: `mi-csp-3-classifier-trainer.xml`

## Experiment

During XP: launch LSL2Joy

Between each run: generate new circuit.

For each run, launch Tux, launch `mi-csp-4-online_noadapt.xml`, start track special BCI.

## Bonus

Participant can try regular track through scenario `mi-csp-4bis-online_noadapt_truetrue.xml`.

# Files description

## OpenViBE files

Taken from classical motor imagery scenarios, also contribution from Jussi Lindgren and Fabien Lotte.

* mi-csp-0-signal-monitoring: look at signals
* mi-csp-1-acquisition: record graz session
* mi-csp-1bis-frequencyBandSelection.xml: select band frequency
* mi-csp-2-train-CSP: train spatial filter
* mi-csp-3-classifier-trainer: train the (SVM) classifier

* mi-csp-4-online_noadapt: control tux / record data
* mi-csp-4-online_adapt: control tux / record data, this version bias the classifier with positive feedback

* replayer_adapt.xml: used in ./stats to retrieve online data

* cross_* files: mostly duplicate of regular scenarios, used for cross-validation on calibration


### pyhton files used within scenarios

* scripts/python/python_lsl_stims.py: python box to retrieve stimulation from tux through LSL
* scripts/python/ov_bias_adapt_classifier_vidaurre.py: center output between run, bias depending of conditions, enable / disable classifier output in order to limit tux movements

## Folders

* libs: required by the OpenViBE python box that fetch stimulation from tux racer.

NB: the file "liblsl.so" comes from a previous OpenViBE installation, for convenience. It may be needed to replace it with one coming from the computer running the expirement if OpenViBE crashes upon init (location: openvibe_folder/dependencies/lib).

* signals: empty on purpose, OpenViBE will write data in here, also conain most scenarios' output configuration to ease backup.

NB: two files will be recorded : one containing EEG data and the other the output of the classifier (*_EEG.gdf and *_class.gdf respectively). Both have the same stimulations (recorded from tux racer)

* cross_valid: used by scripts handling cross-validation on training sets in order to store temporary files

### From tux1

* analyses: OpenViBE scenarios aimed at analysing offline previously recorded data
* data: mp3 for the "music" condition
* scripts: bash scripts that will facilitate the experiment (e.g. switch between the music)
* stats: first try for R statistics. Questionnaires data retrieved from the online formulaires, converted to CSV. 

<!-- BEGIN TUX3 REAL EEG WORKFLOW -->

## Real EEG: participant workflow and OpenViBE scenarios

This is the current session-based Tux3 workflow (OpenViBE 3.6, Python 3.12).
Use the commands from the repository root. The steps below supersede older
examples that use shared calibration paths or an SQLite participant registry.

**Development status:** the CSV participant manager, acquisition launcher,
calibration pipeline and report/log handling have been developed. Synthetic
EEG calibration has passed end-to-end tests. Session-aware launchers and
allocation have passed planning/integration tests; complete acquisition and
online testing with real EEG still require hardware validation. The managed
online launcher and SOFA integration are not yet ready for participant use.

### 1. Register and prepare the participant (once)

Use a fresh terminal with the intended study configuration; do not reuse a
test registry, test EEG directory, or synthetic channel selection.

```bash
cd ~/Documents/script-openVibe
source scripts/shell/setup_environment.sh
scripts/shell/participant.sh register P001
scripts/shell/participant.sh personality enter P001
```

Enter the scored 16PF5 global traits (Extraversion, Anxiety, Independence,
Tough-mindedness and Self-control) and Competition Enjoyment. Use the approved
questionnaire scoring procedure, not raw questionnaire responses. Scores and
the allocation record are stored in the central CSV registry. The allocation
protocol is configured in `config/allocation_protocol.json`; its development
settings must be finalized before recruitment.

### 2. Prepare real EEG and record two calibration runs (each session)

1. Connect the EEG amplifier and start the OpenViBE Acquisition Server.
2. Open `scenarios/real-eeg/00-signal-monitoring.xml` in Designer and check
   the channel names/order, sampling rate, signal quality and expected
   acquisition-server settings. Stop monitoring before acquisition.
3. Start the BCI build of Tux Racer and leave it in its menu.
4. Verify that `OPENVIBE_EEG_CHANNELS` matches the actual recording and
   the intended EEG-only channel selection for CSP/SVM. The synthetic 10-channel
   configuration must not be used for a different real EEG montage.
5. Open the participant-specific calibration scenario using the launcher:

```bash
scripts/shell/run_acquisition.sh --participant P001 --session 1
```

The launcher generates a session-local copy of
`scenarios/real-eeg/01-calibration.xml` with the recording destinations adjusted,
and opens Designer. Start the scenario in Designer in real time, verify the
LSL streams/markers are connected, then start a race on the **BCI Calibration**
course with the calibration character. Calibration uses simulated (sham)
feedback; the recorded EEG is still real.

Complete the first 40-trial run and close Designer when it has finished and
saved the recording. Repeat the same launcher command for the second 40-trial
run. Check both recordings and their logs before training. The launcher
counts the existing EEG files, so an interrupted or incomplete recording
must be reviewed rather than silently counted as a completed run.
An acquisition plan (`--plan`) does not start a scenario.

### 3. Run the complete offline calibration pipeline (each session)

Once the two recordings are complete, run:

```bash
scripts/shell/run_calibration.sh --participant P001 --session 1
```

This calls `main.R`, which applies the following sequence. Do not run the
individual training scenarios again by hand after a successful pipeline.

| Order | Script or OpenViBE scenario | Purpose / output |
|---|---|---|
| 1 | `scripts/R/concatenate.R` → `scenarios/utilities/concatenate.xml` | Join both EEG recordings into `concatenated_training.gdf`; retain one final training trigger. |
| 2 | `scenarios/real-eeg/02-frequency-selection.xml` | Select the participant-specific frequency band; write `frequencyBandSelected.cfg`. |
| 3 | `scripts/R/extract-labels.R` → `scenarios/utilities/extract-labels.xml` | Extract trial labels to `concatenated_training.csv`. |
| 4 | `scripts/R/generate-folding.R` | Define five cross-validation folds; write `fold_info.RData` and fold label files. |
| 5a | `scenarios/cross-validation/01-train-CSP.xml` | Fit fold-specific CSP on training trials only. |
| 5b | `scenarios/cross-validation/02-train-classifier.xml` | Fit the fold-specific SVM on training trials only. |
| 5c | `scenarios/cross-validation/03-replay.xml` | Evaluate held-out trials using the fold's fitted model; save predictions and class-output statistics. |
| 6 | `scripts/R/aggregate.R` | Combine the five folds, validate trial predictions and calculate CP, confidence and class-output summaries. Write `concatenated_training_metrics.xml`. |
| 7 | `scenarios/real-eeg/03-train-CSP.xml` | Fit the final CSP on all calibration trials; write `csp-spatial-filter.cfg`. |
| 8 | `scenarios/real-eeg/04-train-classifier.xml` | Fit the final SVM on all calibration trials; write `motor-imagery-bci-config-classifier.cfg`. |

Steps 5a–5c are managed by `scripts/R/crossvalidate.R` and repeated for each
fold. For 80 valid trials divided into five equal folds, each fold trains on
64 trials and tests 16. The current trial-voting check expects 33 predictions
from one-second windows at 1/16-second steps over a three-second MI interval.
The final model is distinct from the five temporary CV models.

The calibration performance (CP) is estimated from combined held-out trial
predictions. The historical supervised frequency-selection step is global,
before CV, so this CP is not a fully leakage-free estimate. The later online
experiment uses new EEG data. Retain this limitation when reporting CP and
when interpreting the allocation covariate.

Review the displayed calibration report and persistent pipeline log. Check
that the expected model files, metrics XML and
`cross_validation/calibration-completed.txt` exist and that the pipeline
completed successfully. The CV directory contains fold definitions, model
files, predictions, class-output XML and individual scenario logs.
The `--plan` option identifies expected outputs without training; do
not treat its successful exit as successful calibration.

### 4. Approve group allocation (after Session 1 calibration, once)

```bash
scripts/shell/participant.sh scores P001
scripts/shell/participant.sh allocate P001
```

The default `scores` command reads the completed Session 1 calibration
metrics and checks for required training outputs. The allocation manager
combines CP with the personality/competition scores, displays previous
allocations and projected group balance, and samples a randomized proposal.
The experimenter approves it or records a reasoned manual override.
Allocation is then retained across sessions. Use
`scripts/shell/participant.sh history` to review the group distribution.

Do not rerandomize a participant after recalibration. Define and freeze the
mapping of allocation groups A/B/C to study strategies before recruitment;
the group letters are not automatically equivalent to negative, positive
and unbiased feedback.

### 5. Experimental (online) runs — planned controlled workflow

After calibration and approved allocation, the experimental phase uses
real classifier-driven feedback, the **BCI Original** course, and the
experimental character. Each session follows the Tux2 structure of six
experimental runs, with 40 MI trials per run; collect the planned
session/run questionnaire measures (e.g. NASA-TLX and EduFlow) after the
applicable runs. These questionnaire collection steps are not automated
by the current participant manager.

The active online templates are:

| Scenario | Feedback |
|---|---|
| `scenarios/real-eeg/06-online-unbiased.xml` | No artificial feedback bias |
| `scenarios/real-eeg/06-online-positive.xml` | Positive beta-CDF feedback bias |
| `scenarios/real-eeg/06-online-negative.xml` | Negative beta-CDF feedback bias |

An online scenario loads the same session's final frequency band, CSP and
SVM models. Live EEG comes from the Acquisition Server; Tux Racer provides
trial markers via LSL (`Tuxracer`), and the enabled classifier command is
sent to the game via LSL (`hyperplane`). Recording of raw EEG and classifier
outputs enables offline verification of performance.

**Do not open these shared-path templates directly for participant data
collection.** The participant-specific online scenario generator
(`scripts/python/online_scenario.py`, development work) has been tested in
planning mode, but the managed experiment launcher and run-to-run state
handling still require implementation/verification. There is no validated
`run_experiment.sh` command yet. Until this is completed, the order for a
controlled test is to prepare the participant/session/run-specific runtime
scenario, verify its paths, start the scenario in real time, check the LSL
connections, and then start the experimental race. After a completed run,
verify the recordings and performance before preparing the next run.

#### Feedback and centering policy (target for online implementation)

The methodological reference is Mladenovic et al., *Towards Identifying
Optimal Biased Feedback for Various User States and Traits in Motor
Imagery BCI*, IEEE TBME 69(3), 1101–1110 (2022),
[DOI: 10.1109/TBME.2021.3113854](https://doi.org/10.1109/TBME.2021.3113854),
Sections II.B.d–e.

- The beta-CDF shift is fixed at k = 0.33 for positive/negative bias; it is
  not determined by calibration accuracy.
- Positive bias: (a, b) = (0.67, 1.33); negative bias: (1.33, 0.67);
  unbiased: (1, 1). The mapping is oriented toward the currently cued class.
- First experimental run of each session: zero centering correction.
- Subsequent runs: use the arithmetic mean of the original classifier
  output from the previous valid experimental run, bounded to [-0.5, 0.5]
  in signed classifier-output coordinates. Do not include calibration runs.
- Apply the same centering procedure in all conditions, including unbiased.
- Compute the real performance before artificial feedback bias; retain
  recorded classifier channels for verification. Do not treat game scores
  or biased steering as classifier accuracy.
- SOFA will select a feedback condition between runs for strategies that
  use SOFA. Its learning state persists between sessions, independently of
  the session-specific CSP/SVM and centering state.

These are confirmed design requirements, not a claim that every historical
Python routine or online template already implements them. Verify the
actual beta parameters, arithmetic-mean computation, classifier channel
semantics, previous-run state propagation and run-level performance metric
before live use.

### 6. Next session

Repeat EEG setup, both calibration acquisitions, offline calibration, and
the online runs for the same participant; change the session number to 2:

```bash
# Run once per completed calibration recording (two recordings in total).
scripts/shell/run_acquisition.sh --participant P001 --session 2

# Run after both recordings are successfully completed.
scripts/shell/run_calibration.sh --participant P001 --session 2
```

Do not register again, repeat group allocation, or replace the Session 1
baseline CP in the registry. Use Session 2's own trained CSP/SVM for its
experimental runs; reset the classifier-centering correction to zero for the
first online run. SOFA's learning state, once implemented, is retained.

### Replay scenarios: what they do and when to use them

Replay reads saved EEG and recorded events from a GDF file, rather than
receiving live EEG and markers. The signal is decoded using already trained
filters and a classifier. Replay can run faster than real time and requires
neither a connected participant nor a new model training step.

| Scenario | Purpose | Required? |
|---|---|---|
| `scenarios/cross-validation/03-replay.xml` | Test each held-out fold, save predictions/statistics for CP. | Yes; automatically in the calibration pipeline. |
| `scenarios/real-eeg/05-replay.xml` | Offline technical verification/reconstruction of predictions from recorded real EEG. Previously inspected settings disable centering, adaptation and fake output. | Optional; verify the model, test-trial and output-path parameters before standalone use. |
| `scenarios/synthetic/05-replay.xml` | Check decoding with synthetic EEG and known trial labels (no hardware). | Optional; development/testing only. |

Standalone replay with the final model on its own training data is a
technical check, not an independent accuracy estimate. A replay with
centering disabled also does not by itself reproduce feedback actually
delivered online. Compare against recorded classifier/feedback channels
and the saved run settings if exact reconstruction is needed.

No standalone calibration replay is required between final training and
the first experimental run. It is incorrect to initialize the first-run
centering from calibration replay outputs under this protocol.

The `scenarios/synthetic/` acquisition, frequency-selection, CSP/SVM and
online scenarios support hardware-free development. The `scenarios/tests/`
directory is for isolated technical tests. Archived scenarios are historical
references, not the active experimental workflow.

### Data layout and logs

For the default, non-test configuration:

```text
signals/
├── participants.csv                 # baseline scores and approved allocations
├── questionnaires/                  # centralized questionnaire datasets
└── real-eeg/
    └── P001/
        ├── session-01/
        │   ├── calibration/
        │   │   ├── ..._EEG.gdf      # two calibration recordings
        │   │   ├── ..._fake.gdf     # separate simulated feedback recordings
        │   │   ├── acquisition-*.log
        │   │   ├── pipeline-*.log
        │   │   ├── concatenated_training.gdf
        │   │   ├── concatenated_training.csv
        │   │   ├── concatenated_training_metrics.xml
        │   │   ├── frequencyBandSelected.cfg
        │   │   ├── csp-spatial-filter.cfg
        │   │   ├── motor-imagery-bci-config-classifier.cfg
        │   │   └── cross_validation/
        │   └── experiment/         # participant/session-specific online runs
        └── session-02/
            ├── calibration/
            └── experiment/
```

The default paths can be overridden by `TUX3_PARTICIPANT_DIR`,
`TUX3_EEG_DIR` and `TUX3_QUESTIONNAIRE_DIR`. Preserve the raw recordings,
model configurations, calibration results, run-specific outputs and logs
for reproducibility. Keep participant records and recordings private and
outside Git. Do not use the test dataset or test registry for recruitment.
See also [calibration documentation](docs/CALIBRATION_PIPELINE.md) and
[historical documentation](docs/HISTORICAL_TUXFLOW.md).

<!-- END TUX3 REAL EEG WORKFLOW -->

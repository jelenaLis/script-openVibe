# Tux3 — TuxFlow BCI Experiment

This branch migrates the original TuxFlow experimental
pipeline to OpenViBE 3.6 and a modern version of
Extreme Tux Racer, while retaining the original
experimental principles and feedback bias mechanism.

<!-- BEGIN TUX3 REAL EEG WORKFLOW -->

## Real EEG: experimental workflow

Run the commands below from the repository root. The participant workflow
uses separate calibration and experiment directories for each session.

**Calibration launcher** (after two completed EEG recordings):

```bash
scripts/shell/run_calibration.sh --participant P001 --session 1
```

### 1. Prepare the participant and EEG

For a new participant, register the participant and enter the scored
personality and Competition Enjoyment questionnaire results once:

```bash
cd ~/Documents/script-openVibe
source scripts/shell/setup_environment.sh
scripts/shell/participant.sh register P001
scripts/shell/participant.sh personality enter P001
```

Connect the EEG amplifier, start the OpenViBE Acquisition Server and open
`scenarios/real-eeg/00-signal-monitoring.xml` in Designer to check signal
quality, sampling rate, channel names and order. Stop monitoring before
acquisition. Set `OPENVIBE_EEG_CHANNELS` to match the actual EEG montage
(e.g. `export OPENVIBE_EEG_CHANNELS=1:32` only for a matching 32-channel
selection). Do not reuse synthetic-data settings.

Start the BCI build of Tux Racer and leave it in its menu.

### 2. Launch calibration: acquire two recordings, then train

**First calibration recording:**

```bash
scripts/shell/run_acquisition.sh --participant P001 --session 1
```

The launcher prepares a session-local copy of
`scenarios/real-eeg/01-calibration.xml` and opens Designer. Start the
scenario in real time, wait for the LSL marker connection and start the
**BCI Calibration** course using the calibration character. Complete the
40 trials with sham feedback. Close Designer when the recording is saved.

**Second calibration recording:** repeat the same command for the second
40-trial run, completing and saving it before continuing.

```bash
scripts/shell/run_acquisition.sh --participant P001 --session 1
```

Check that both EEG recordings are complete.

**Launch the entire offline calibration pipeline:**

```bash
scripts/shell/run_calibration.sh --participant P001 --session 1
```

This is the main calibration command. It configures the OpenViBE
environment, selects the participant's session-specific data and
cross-validation directories, and executes `Rscript main.R`.
It performs concatenation, frequency selection, cross-validation,
calibration performance estimation and final CSP/SVM training in order.
There is no need to open the individual training scenarios manually.

Calibration results, including CP (calibration performance), voting
confidence and class-output statistics, are displayed in the terminal.
The full output is retained in a timestamped `pipeline-*.log` file in
the calibration directory.

To inspect the configuration and expected output paths without running
training, use:

```bash
scripts/shell/run_calibration.sh --participant P001 --session 1 --plan
```

Omit `--plan` when executing the actual calibration.

### 3. Calibration pipeline: scripts and scenarios in execution order

`scripts/shell/run_calibration.sh` → `main.R`:

| Order | Script or OpenViBE scenario | Purpose |
|---|---|---|
| 1 | `scripts/R/concatenate.R` → `scenarios/utilities/concatenate.xml` | Combine both EEG recordings into `concatenated_training.gdf`. |
| 2 | `scenarios/real-eeg/02-frequency-selection.xml` | Select individual frequency band. |
| 3 | `scripts/R/extract-labels.R` → `scenarios/utilities/extract-labels.xml` | Extract MI trial labels. |
| 4 | `scripts/R/generate-folding.R` | Prepare five cross-validation folds. |
| 5a | `scenarios/cross-validation/01-train-CSP.xml` | Fit CSP on the training portion of each fold. |
| 5b | `scenarios/cross-validation/02-train-classifier.xml` | Fit the fold-specific SVM. |
| 5c | `scenarios/cross-validation/03-replay.xml` | Decode held-out trials and save predictions and class-output statistics. |
| 6 | `scripts/R/aggregate.R` | Combine fold results and calculate CP, voting confidence and class-output summaries. |
| 7 | `scenarios/real-eeg/03-train-CSP.xml` | Train final CSP on all calibration trials. |
| 8 | `scenarios/real-eeg/04-train-classifier.xml` | Train final SVM on all calibration trials. |

`scripts/R/crossvalidate.R` manages steps 5a–5c for all five folds. For
80 valid trials in five equal folds, each fold trains on 64 and tests 16.
The fold models serve CP estimation; the final CSP and SVM are the
models used for the online experiment.

Frequency selection follows the historical global supervised procedure
before cross-validation, so CP is not a fully leakage-free accuracy
estimate. The subsequent online experiment uses new EEG recordings.

### 4. Approve participant allocation (Session 1 only)

After successful calibration:

```bash
scripts/shell/participant.sh scores P001
scripts/shell/participant.sh allocate P001
```

The allocation manager combines Session 1 CP with questionnaire scores
(16PF5 global traits and Competition Enjoyment). It displays the history,
group sizes and covariate balance, then proposes a randomized assignment
using the protocol in `config/allocation_protocol.json`. The experimenter
approves the proposal or records a reason for a manual override.

```bash
scripts/shell/participant.sh history
```

The allocation remains fixed across sessions. The mapping of A/B/C to
study strategies is defined by the experimental protocol.

### 5. Launch the online experimental runs

Choose the feedback condition according to the participant's approved
study strategy. The online OpenViBE scenario templates are:

| Feedback | Scenario |
|---|---|
| Unbiased | `scenarios/real-eeg/06-online-unbiased.xml` |
| Positive | `scenarios/real-eeg/06-online-positive.xml` |
| Negative | `scenarios/real-eeg/06-online-negative.xml` |

The online scenario loads the current session's final frequency band,
CSP spatial filter and SVM classifier. The order of operations is:

1. Prepare a participant-, session- and run-specific copy of the
   appropriate online scenario. Set the model paths to the current
   calibration directory and the recording destinations to a new
   run directory under the session's `experiment/` directory.
   Resolve the scripts and configuration paths relative to the original
   scenario, not the relocated runtime XML.
2. Start the Acquisition Server and the BCI build of Tux Racer, with
   the game left in its menu.
3. Open the prepared online scenario in Designer and start it in real
   time. Wait for the LSL connection (`Tuxracer` markers and
   `hyperplane` feedback).
4. Start the **BCI Original** course with the experimental character.
5. Complete the run, preserve the EEG and classifier-output recordings,
   and collect the required questionnaire responses.
6. Prepare the next run using the same session's model and the
   experimental protocol's feedback selection and centering rules.

The original protocol specifies six experimental runs of 40 MI trials each. The shared-path online templates
must not write directly into another participant's calibration or
experiment directory.

#### Feedback and centering protocol

The study protocol follows Mladenovic et al.,
[*Towards Identifying Optimal Biased Feedback for Various User States
and Traits in Motor Imagery BCI*](https://doi.org/10.1109/TBME.2021.3113854),
IEEE TBME (2022):

- First experimental run of each session: zero centering correction.
- Subsequent runs: center using the arithmetic mean of the original
  classifier output from the previous valid experimental run, bounded
  to [-0.5, 0.5] in signed classifier-output coordinates. Calibration
  runs do not initialize this correction.
- Apply the same centering procedure to all feedback conditions.
- Use the fixed beta-CDF shift k = 0.33 for biased feedback: positive
  (a, b) = (0.67, 1.33), negative (1.33, 0.67), unbiased (1, 1),
  oriented toward the cued class.
- Calculate classification performance before artificial feedback bias;
  game score is not classifier accuracy.
- For a strategy using SOFA, select the feedback condition between runs.
  SOFA learning state is separate from the session-specific classifier
  and centering state, and is retained across sessions.

These rules specify the experiment protocol; use online scenario
settings consistent with that protocol.

### 6. Repeat calibration for each new session

Keep the participant identity, questionnaire scores and approved group.
For Session 2, repeat EEG setup and the acquisition command twice,
completing each recording separately, before launching calibration:

```bash
# First recording; repeat after it is complete for the second.
scripts/shell/run_acquisition.sh --participant P001 --session 2

# After both recordings are complete:
scripts/shell/run_calibration.sh --participant P001 --session 2
```

Use Session 2's own trained models for its online runs. Do not register
or randomize the participant again, or overwrite the baseline Session 1
CP. Begin the first experimental run with zero centering correction.

### Replay scenarios

Replay decodes recorded EEG and events from a GDF file with a trained
CSP/SVM; it does not require a live participant or retraining.

| Scenario | Role |
|---|---|
| `scenarios/cross-validation/03-replay.xml` | Required within calibration: evaluates held-out trials for each fold. Launched automatically by the R pipeline. |
| `scenarios/real-eeg/05-replay.xml` | Optional standalone offline decoding of real EEG. |
| `scenarios/synthetic/05-replay.xml` | Optional offline decoding of synthetic EEG with known labels. |

Standalone replay requires matching recordings, model configuration
and event/label settings. Replaying a model's own training data is not
independent evaluation. Replay without matching centering and feedback
settings does not reconstruct the feedback delivered online.

No additional standalone replay is required between calibration and
the first experimental run.

### Data organization and logs

```text
signals/
├── participants.csv
├── questionnaires/
└── real-eeg/
    └── P001/
        ├── session-01/
        │   ├── calibration/
        │   │   ├── ..._EEG.gdf (two recordings)
        │   │   ├── ..._fake.gdf
        │   │   ├── acquisition-*.log
        │   │   ├── pipeline-*.log
        │   │   ├── concatenated_training.gdf
        │   │   ├── concatenated_training.csv
        │   │   ├── concatenated_training_metrics.xml
        │   │   ├── frequencyBandSelected.cfg
        │   │   ├── csp-spatial-filter.cfg
        │   │   ├── motor-imagery-bci-config-classifier.cfg
        │   │   └── cross_validation/
        │   └── experiment/
        └── session-02/
            ├── calibration/
            └── experiment/
```

The cross-validation directory contains fold definitions, fold models,
trial predictions, class-output statistics, logs and the calibration
completion marker. Participant data and logs remain private and outside
Git. Storage roots can be configured with `TUX3_PARTICIPANT_DIR`,
`TUX3_EEG_DIR` and `TUX3_QUESTIONNAIRE_DIR`.

See [calibration documentation](docs/CALIBRATION_PIPELINE.md) and
[historical Tux2 documentation](old/README_TUX2.md).

<!-- END TUX3 REAL EEG WORKFLOW -->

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
Tux Racer version: v0.4-calibration-experiment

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

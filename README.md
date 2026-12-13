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
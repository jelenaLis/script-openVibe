# Real EEG workflow — candidate, not hardware validated

| Step | Scenario | Purpose |
|---|---|---|
| 0 | 00-signal-monitoring.xml | Verify amplifier and EEG quality |
| 1 | 01-calibration.xml | Record MI EEG with sham feedback (historically two runs) |
| 2 | 02-frequency-selection.xml | Select frequency band |
| 3 | 03-train-CSP.xml | Train spatial filters |
| 4 | 04-train-classifier.xml | Train SVM |
| 5 | 05-replay.xml | Historical replay candidate; requires configuration review |
| 6 | 06-online-unbiased.xml | Unbiased feedback |
| 6 | 06-online-positive.xml | Positive bias |
| 6 | 06-online-negative.xml | Negative bias |

Use `signals/real-eeg/`. Concatenate calibration recordings into `concatenated_training.gdf` using a validated procedure (historical scripts/R/concatenate.R remains at root; not migrated). Expected model files: frequencyBandSelected.cfg, csp-spatial-filter.cfg, motor-imagery-bci-config-classifier.cfg. Verify the historical trainer paths match these before running.

The templates retain historical LiveAmp assumptions, not a validated SMARTING montage. Configure acquisition driver, sampling rate, channel names, channel selection and Laplacian neighbors for actual hardware. Do not reject channel 20 by default. Use identical selected channel identities/order for CSP training, SVM training, replay and online classification. Check the Python box compatibility, classifier probability output/sign, LSL rate, feedback settings and recording paths before participant use. Replay retains historical User_Model variables and may require Lua/CSV compatibility changes. Cross-validation and accuracy metrics generation remain pending. Do not use synthetic models for participants.

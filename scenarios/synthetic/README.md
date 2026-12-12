# Synthetic EEG workflow

OpenViBE 3.6 / Python 3.12 / Tux BCI. No amplifier required. The original pipeline was technically validated; these relocated copies require a runtime check.

| Step | Scenario | Input / output |
|---|---|---|
| 1 | 01-acquisition.xml | Tux markers; records synthetic EEG with sham feedback |
| 2 | 02-frequency-selection.xml | training.gdf → synthetic_frequencyBandSelected.cfg |
| 3 | 03-train-CSP.xml | training.gdf + frequency band → csp-spatial-filter.cfg |
| 4 | 04-train-classifier.xml | training.gdf + CSP → synthetic_classifier.cfg |
| 5 | 05-replay.xml | training.gdf + models → synthetic_predictions.csv |
| 6 | 06-online.xml | synthetic EEG + models → hyperplane LSL and GDF recordings |

All files above are in `signals/synthetic/` relative to repository root. Copy the selected calibration recording to `training.gdf` before training. Replay is optional and in-sample replay is not independent accuracy validation.

Start `tux-bci`, leave it in the menu, start the OpenViBE scenario, wait for the Tuxracer marker connection, then start the appropriate course. Use Calibration Tux for acquisition and Experimental Tux for online runs. Synthetic EEG: 10 channels, 500 Hz, simulated contralateral mu ERD. Keep the channel ordering unchanged. Do not add redundant Time Based Epoching to the online output chain.

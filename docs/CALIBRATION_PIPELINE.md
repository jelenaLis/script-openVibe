# Calibration pipeline migration

## Implementation

- OpenViBE 3.6-compatible offline processing scenarios.
- Parameterized recording, model and output paths.
- Stratified five-fold trial-level cross-validation.
- Independent CSP and SVM training for each fold.
- Redundant internal classifier cross-validation disabled.
- Trial-level majority voting and replay output validation.
- Resource-aware parallel cross-validation.
- Automatic physical CPU core and available RAM detection.
- Configurable number of parallel workers.

## Worker configuration

Automatic selection:

    OPENVIBE_CV_WORKERS=auto Rscript scripts/R/crossvalidate.R

Manual selection:

    OPENVIBE_CV_WORKERS=3 Rscript scripts/R/crossvalidate.R

Sequential execution:

    OPENVIBE_CV_WORKERS=1 Rscript scripts/R/crossvalidate.R

Automatic selection considers physical CPU cores,
available RAM and the number of folds.

The provisional memory budget is 768 MiB per worker,
with 1024 MiB reserved.

## Synthetic benchmark

Hardware:
- AMD Ryzen 5 4600H
- 6 physical cores, 12 logical processors
- Approximately 7.1 GiB usable RAM

Dataset:
- 10 EEG channels
- 500 Hz sampling frequency
- 80 motor imagery trials
- Five stratified folds

Two-worker execution:
- Total wall-clock time: 360.58 seconds
- All five CSP and SVM training stages successful
- All five replay outputs validated
- All 80 trial predictions correct
- Trial predictions and CSP configurations identical
  to the sequential reference

## Known limitations

- OpenViBE replay can terminate with exit status 134 or 139.
  Acceptance is conditional on completion markers and
  output validation. The underlying memory corruption
  remains unresolved.
- SVM classifier and performance XML files differ between
  sequential and parallel execution. Numerical differences
  require further examination.
- Synthetic accuracy does not establish human BCI performance.
- Frequency selection currently precedes fold partitioning,
  introducing potential information leakage.
- Automatic memory allocation remains provisional.
- Parallel execution has not yet been validated with real EEG.
- Final training and main.R orchestration remain incomplete.

## Planned optimizations

- Increase offline GDF reader buffer size.
- Optimize recording concatenation.
- Implement provenance-aware pipeline resumption.
- Complete unified calibration orchestration.
- Validate with real EEG recordings.

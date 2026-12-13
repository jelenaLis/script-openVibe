source('scripts/R/openvibe-common.R')
# Reuse completed concatenation, never overwrite it.
if (!file.exists(file.path(dataDir,'concatenated_training.gdf'))) source('scripts/R/concatenate.R')
models <- c('frequencyBandSelected.cfg','csp-spatial-filter.cfg','motor-imagery-bci-config-classifier.cfg')
scenarios <- c('02-frequency-selection.xml','03-train-CSP.xml','04-train-classifier.xml')
fresh(file.path(dataDir,models))
for(i in seq_along(models)) runOV(file.path('scenarios/real-eeg',scenarios[i]),outputs=file.path(dataDir,models[i]))
# Cross-validation is deliberately a separate, unvalidated workflow.

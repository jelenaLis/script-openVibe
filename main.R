# Tux3 calibration pipeline
# Run from the repository root.
#
# Rscript main.R --plan
# Rscript main.R

source("scripts/R/openvibe-common.R")

main <- function() {

    startTime <- Sys.time()

    args <- commandArgs(trailingOnly = TRUE)

    if (length(args) && !identical(args, "--plan")) {
        stop("Usage: Rscript main.R [--plan]")
    }

    planOnly <- identical(args, "--plan")

    channels <- Sys.getenv("OPENVIBE_EEG_CHANNELS")

    if (!nzchar(channels)) {
        stop("Configure OPENVIBE_EEG_CHANNELS")
    }

    # Input recordings
    inputs <- sort(list.files(
        dataDir,
        pattern = "^motor-imagery-csp-1-acquisition-.*_EEG\\.gdf$",
        full.names = TRUE
    ))

    # Output paths
    signal <- file.path(
        dataDir, "concatenated_training.gdf"
    )

    frequency <- file.path(
        dataDir, "frequencyBandSelected.cfg"
    )

    labels <- file.path(
        dataDir, "concatenated_training.csv"
    )

    metrics <- file.path(
        dataDir, "concatenated_training_metrics.xml"
    )

    csp <- file.path(
        dataDir, "csp-spatial-filter.cfg"
    )

    classifier <- file.path(
        dataDir, "motor-imagery-bci-config-classifier.cfg"
    )

    foldInfo <- file.path(
        cvDir, "fold_info.RData"
    )

    logDir <- file.path(cvDir, "logs")

    completion <- file.path(
        cvDir, "calibration-completed.txt"
    )

    outputs <- c(
        signal, frequency, labels,
        foldInfo, metrics, csp, classifier,
        completion
    )

    # Required pipeline components
    scripts <- file.path(
        "scripts/R",
        c(
            "concatenate.R",
            "extract-labels.R",
            "generate-folding.R",
            "crossvalidate.R",
            "aggregate.R"
        )
    )

    scenarios <- c(
        "scenarios/utilities/concatenate.xml",
        "scenarios/utilities/extract-labels.xml",
        "scenarios/real-eeg/02-frequency-selection.xml",
        "scenarios/cross-validation/01-train-CSP.xml",
        "scenarios/cross-validation/02-train-classifier.xml",
        "scenarios/cross-validation/03-replay.xml",
        "scenarios/real-eeg/03-train-CSP.xml",
        "scenarios/real-eeg/04-train-classifier.xml"
    )

    need(c(launcher, scripts, scenarios))

    if (!requireNamespace("XML", quietly = TRUE)) {
        stop("Install R package XML")
    }

    # Persistent logs for the complete pipeline.
    dir.create(logDir, recursive = TRUE,
               showWarnings = FALSE)

    # Print configuration.
    message("\n========== TUX3 CALIBRATION ==========")

    message("Data directory: ", dataDir)
    message("CV directory: ", cvDir)
    message("OpenViBE: ", launcher)
    message("EEG channels: ", channels)
    message("Calibration recordings: ", length(inputs))

    for (p in inputs) {
        message("  ", p)
    }

    message("\nExpected outputs:")

    for (p in outputs) {
        message(
            "  ",
            if (file.exists(p)) "[EXISTS] " else "[NEW] ",
            p
        )
    }

    message(
        "\nFrequency selection: global, historical procedure"
    )

    message(
        "WARNING: CV accuracy is not fully leakage-free ",
        "when supervised frequency selection precedes CV."
    )

    # Planning mode does not execute OpenViBE.
    if (planOnly) {
        message("\nPlanning mode: no training executed.")
        return(invisible(NULL))
    }

    # Validate inputs before starting.
    if (length(inputs) != 2L) {
        stop("Expected exactly two calibration EEG recordings")
    }

    need(inputs)

    if (any(file.info(inputs)$size <= 0)) {
        stop("Empty calibration recording")
    }

    # Prevent accidental reuse or overwriting.
    fresh(outputs)

    existingCV <- list.files(
        cvDir,
        recursive = TRUE,
        all.files = TRUE,
        full.names = TRUE
    )

    if (length(existingCV)) {
        stop("CV directory contains existing results: ", cvDir)
    }

    # Run existing scripts in separate evaluation environments.
    runScript <- function(name) {

        message("\n========== ", name, " ==========")

        sys.source(
            file.path("scripts/R", name),
            envir = new.env(parent = globalenv())
        )
    }

    # 1. Concatenate calibration recordings
    runScript("concatenate.R")
    need(signal)

    # 2. Select frequency band
    message("\n========== FREQUENCY SELECTION ==========")

    runOV(
        "scenarios/real-eeg/02-frequency-selection.xml",
        vars = list(
            User_Signal = signal,
            User_FrequencyConfig = frequency
        ),
        outputs = frequency,
        logFile = file.path(logDir, "frequency-selection.log")
    )

    # 3. Extract stimulation labels
    runScript("extract-labels.R")

    trials <- readTrials(labels)

    counts <- table(factor(
        trials$target,
        levels = c(769, 770)
    ))

    message("\nCalibration trial counts:")
    print(counts)

    # Tux3 protocol: two balanced 40-trial calibration runs.
    if (length(trials$target) != 80L ||
        any(counts != 40L)) {
        stop("Expected 40 left and 40 right MI trials")
    }

    # 4. Generate stratified folds
    runScript("generate-folding.R")

    # 5. Train and evaluate the five folds
    runScript("crossvalidate.R")

    # 6. Compute calibration performance
    runScript("aggregate.R")

    # Read calibration metrics for experimenter verification.
    metricsRoot <- XML::xmlRoot(
        XML::xmlParse(file = metrics)
    )

    metricNames <- c(
        "accuracy",
        "confidence",
        "classA",
        "classB",
        "classAamplitude",
        "classBamplitude"
    )

    calibration <- vapply(
        metricNames,
        function(name) {
            value <- as.numeric(
                XML::xmlValue(metricsRoot[[name]])
            )

            if (length(value) != 1L || !is.finite(value)) {
                stop("Invalid calibration metric: ", name)
            }

            value
        },
        numeric(1)
    )

    if (any(calibration[c("accuracy", "confidence")] < 0 |
            calibration[c("accuracy", "confidence")] > 1)) {
        stop("Calibration accuracy or confidence outside [0,1]")
    }

    calibrationReport <- c(
        "",
        "==================================================",
        "          PARTICIPANT CALIBRATION RESULTS",
        "==================================================",
        "",
        sprintf("Total calibration trials:       %d", nrow(trials)),
        sprintf("Left motor imagery trials:      %d", counts[1]),
        sprintf("Right motor imagery trials:     %d", counts[2]),
        "Cross-validation folds:          5",
        "",
        sprintf("Calibration performance (CP):  %.2f %%",
                100 * calibration["accuracy"]),
        sprintf("Mean voting confidence:        %.2f %%",
                100 * calibration["confidence"]),
        "",
        sprintf("Class A median estimate:       %.6f",
                calibration["classA"]),
        sprintf("Class B median estimate:       %.6f",
                calibration["classB"]),
        sprintf("Class A inter-fold range:      %.6f",
                calibration["classAamplitude"]),
        sprintf("Class B inter-fold range:      %.6f",
                calibration["classBamplitude"]),
        "",
        "Frequency selection: global",
        "CP limitation: supervised frequency selection before CV",
        "==================================================",
        ""
    )

    cat(paste(calibrationReport, collapse = "\n"), "\n")

    calibrationLog <- file.path(
        logDir, "calibration-summary.log"
    )

    fresh(calibrationLog)
    writeLines(calibrationReport, calibrationLog)


    # 7. Train final CSP using all calibration trials
    message("\n========== FINAL CSP ==========")

    runOV(
        "scenarios/real-eeg/03-train-CSP.xml",
        vars = list(
            User_Signal = signal,
            User_FrequencyConfig = frequency,
            User_CSPConfig = csp,
            User_EEGChannels = channels
        ),
        outputs = csp,
        logFile = file.path(logDir, "final-csp.log")
    )

    # 8. Train final SVM using all calibration trials
    message("\n========== FINAL SVM ==========")

    runOV(
        "scenarios/real-eeg/04-train-classifier.xml",
        vars = list(
            User_Signal = signal,
            User_FrequencyConfig = frequency,
            User_CSPConfig = csp,
            User_ClassifierConfig = classifier,
            User_EEGChannels = channels
        ),
        outputs = classifier,
        logFile = file.path(logDir, "final-svm.log")
    )

    # 9. Validate required output files
    required <- setdiff(outputs, completion)

    need(required)

    if (any(file.info(required)$size <= 0)) {
        stop("One or more calibration outputs are empty")
    }

    elapsed <- as.numeric(difftime(
        Sys.time(), startTime, units = "secs"
    ))

    # Completion report
    report <- c(
        "Tux3 calibration pipeline completed",
        paste("Date:", Sys.time()),
        paste("Duration (seconds):", round(elapsed, 2)),
        paste("Data directory:", dataDir),
        paste("CV directory:", cvDir),
        paste("EEG channels:", channels),
        paste("Calibration input:", inputs),
        paste("MI trials:", nrow(trials)),
        "Frequency selection: global",
        "CV limitation: supervised frequency selection before CV",
        calibrationReport,
        "Required outputs:",
        required
    )

    writeLines(report, completion)

    message("\n========== CALIBRATION COMPLETED ==========")
    message("Duration: ", round(elapsed / 60, 2), " minutes")

    print(file.info(required)[, "size", drop = FALSE])

    message("Completion report: ", completion)
}

main()

source("scripts/R/openvibe-common.R")

# Load frequency configuration and fold definitions
frequencyConfig <- file.path(
    dataDir, "frequencyBandSelected.cfg"
)

need(c(
    file.path(cvDir, "fold_info.RData"),
    frequencyConfig
))

load(file.path(cvDir, "fold_info.RData"))

# EEG channel configuration
channels <- Sys.getenv("OPENVIBE_EEG_CHANNELS")

if (!nzchar(channels)) {
    stop("Configure OPENVIBE_EEG_CHANNELS")
}

# Classification window configuration
trialDuration <- 3
windowDuration <- 1
windowStride <- 0.0625

expectedVotes <- floor(
    (trialDuration - windowDuration) / windowStride
) + 1L

# Directory for individual OpenViBE logs
logDir <- file.path(cvDir, "logs")

dir.create(
    logDir,
    recursive = TRUE,
    showWarnings = FALSE
)

# Process one complete cross-validation fold
processFold <- function(f, i) {

    startTime <- Sys.time()

    tag <- sprintf("fold%02d", i)

    message("\n=== STARTING FOLD ", i, " ===")

    model <- f$modelFiles[i]

    csp <- paste0(model, "_csp.cfg")
    classifier <- paste0(model, "_classifier.xml")

    need(c(
        f$signalFile,
        f$trainFiles[i],
        f$testFiles[i]
    ))

    # Parameters shared by CSP and SVM training
    vars <- list(
        User_Signal = f$signalFile,
        User_TrainFold = f$trainFiles[i],
        User_Model = model,
        User_FrequencyConfig = frequencyConfig,
        User_EEGChannels = channels
    )

    # Stage 1: Train CSP
    runOV(
        "scenarios/cross-validation/01-train-CSP.xml",
        vars,
        outputs = csp,
        logFile = file.path(
            logDir, paste0(tag, "_csp.log")
        )
    )

    # Stage 2: Train SVM
    runOV(
        "scenarios/cross-validation/02-train-classifier.xml",
        vars,
        outputs = classifier,
        logFile = file.path(
            logDir, paste0(tag, "_svm.log")
        )
    )

    # Stage 3: Replay held-out trials
    replayVars <- list(
        User_Signal = f$signalFile,
        User_TestFold = f$testFiles[i],
        User_Model = model,
        User_Prediction = f$predictionFiles[i],
        Perf_File = f$classoutputFiles[i],
        User_FrequencyConfig = frequencyConfig,
        User_EEGChannels = channels
    )

    runOV(
        "scenarios/cross-validation/03-replay.xml",
        replayVars,
        outputs = c(
            f$predictionFiles[i],
            f$classoutputFiles[i]
        ),
        replay = TRUE,

        validator = function() {
            validateReplay(
                f$testFiles[i],
                f$predictionFiles[i],
                f$classoutputFiles[i],
                classes = f$classes,
                expectedVotes = expectedVotes
            )
        },

        logFile = file.path(
            logDir, paste0(tag, "_replay.log")
        )
    )

    elapsed <- as.numeric(
        difftime(Sys.time(), startTime, units = "secs")
    )

    message(
        "=== FOLD ", i,
        " COMPLETED in ",
        round(elapsed, 1), " seconds ==="
    )

    return(TRUE)
}

# Execute independent folds in parallel
for (f in folds) {

    indices <- seq_along(f$trainFiles)

    # Check all output paths before launching workers
    fresh(c(
        paste0(f$modelFiles, "_csp.cfg"),
        paste0(f$modelFiles, "_classifier.xml"),
        f$predictionFiles,
        f$classoutputFiles
    ))

    tags <- sprintf("fold%02d", indices)

    fresh(file.path(logDir, c(
        paste0(tags, "_csp.log"),
        paste0(tags, "_svm.log"),
        paste0(tags, "_replay.log")
    )))

    workers <- getWorkers(length(indices))

    results <- parallel::mclapply(
        indices,

        function(i) {

            tryCatch(
                processFold(f, i),

                error = function(e) {

                    message(
                        "Fold ", i, " failed: ",
                        conditionMessage(e)
                    )

                    return(FALSE)
                }
            )
        },

        mc.cores = workers,
        mc.preschedule = FALSE
    )

    # Check that every fold completed successfully
    successful <- vapply(
        results,
        function(x) identical(x, TRUE),
        logical(1)
    )

    if (!all(successful)) {
        stop(
            "Failed folds: ",
            paste(indices[!successful], collapse = ", ")
        )
    }
}

message("\nAll cross-validation folds completed.")

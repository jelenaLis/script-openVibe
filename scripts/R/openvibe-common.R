# Run from repository root. Override launcher with OPENVIBE_DESIGNER.
root <- normalizePath('.', mustWork=TRUE)
if (!dir.exists('scenarios/real-eeg')) stop('Run from repository root')
dataDir <- Sys.getenv(
    'OPENVIBE_DATA_DIR',
    unset=file.path(root,'signals','real-eeg')
)
cvDir <- Sys.getenv(
    'OPENVIBE_CV_DIR',
    unset=file.path(root,'cross_valid','real-eeg')
)
dir.create(dataDir, recursive=TRUE, showWarnings=FALSE)
launcher <- Sys.getenv('OPENVIBE_DESIGNER')
if (nzchar(launcher) == FALSE) stop("Please configure OPENVIBE_DESIGNER.")
launcher <- path.expand(launcher)
need <- function(p) { if (!all(file.exists(p))) stop('Missing: ',paste(p[!file.exists(p)],collapse=', ')); invisible(p) }
fresh <- function(p) { if (any(file.exists(p))) stop('Refusing overwrite: ',paste(p[file.exists(p)],collapse=', ')) }

# Read the expected MI trials from a stimulation CSV.
readTrials <- function(path, classes=c(769,770)) {
    need(path)
    dat <- read.csv(path, sep=";")

    if (ncol(dat) < 2L ||
        !all(vapply(dat[1:2], is.numeric, logical(1)))) {
        stop("Invalid stimulation file: ", path)
    }

    trials <- dat[dat[[2]] %in% classes, 1:2, drop=FALSE]
    names(trials) <- c("time", "target")

    if (!nrow(trials) || any(!is.finite(as.matrix(trials)))) {
        stop("Invalid or empty trial list: ", path)
    }

    trials <- trials[order(trials$time), , drop=FALSE]

    if (anyDuplicated(trials$time)) {
        stop("Duplicate trial timestamps: ", path)
    }

    trials
}


# Validate the predictions and performance XML of one fold.
validateReplay <- function(testFile, predictionFile, perfFile,
                           classes=c(769,770),
                           expectedVotes=33L,
                           tolerance=0.002) {

    need(c(testFile, predictionFile, perfFile))

    expected <- readTrials(testFile, classes)
    pred <- read.table(predictionFile, sep=",", header=FALSE)

    if (ncol(pred) != 5L ||
        !all(vapply(pred, is.numeric, logical(1))) ||
        any(!is.finite(as.matrix(pred)))) {
        stop("Invalid prediction format: ", predictionFile)
    }

    names(pred) <- c("time", "target", "prediction",
                     "winningVotes", "totalVotes")

    if (nrow(pred) != nrow(expected)) {
        stop("Incorrect number of trial predictions")
    }

    pred <- pred[order(pred$time), , drop=FALSE]

    if (anyDuplicated(pred$time)) {
        stop("Duplicate prediction timestamps")
    }

    if (any(abs(pred$time - expected$time) > tolerance)) {
        stop("Prediction timestamps do not match test fold")
    }

    if (any(pred$target != expected$target)) {
        stop("Target labels do not match test fold")
    }

    if (any(!pred$prediction %in% classes)) {
        stop("Invalid predicted class")
    }

    if (any(pred$totalVotes <= 0) ||
        any(pred$winningVotes <= 0) ||
        any(pred$winningVotes > pred$totalVotes) ||
        any(pred$winningVotes < ceiling(pred$totalVotes/2)) ||
        any(pred$winningVotes %% 1 != 0) ||
        any(pred$totalVotes %% 1 != 0)) {
        stop("Invalid vote counts")
    }

    if (!is.null(expectedVotes) &&
        any(pred$totalVotes != expectedVotes)) {
        stop("Unexpected number of votes per trial")
    }

    if (!requireNamespace("XML", quietly=TRUE)) {
        stop("Install R package XML")
    }

    doc <- XML::xmlParse(file=perfFile)
    node <- XML::xmlRoot(doc)

    if (XML::xmlName(node) != "subject") {
        stop("Invalid performance XML root")
    }

    for (cl in c("classA", "classB")) {

        value <- as.numeric(
            XML::xmlValue(node[[cl]][["classification"]])
        )

        score <- as.numeric(
            XML::xmlValue(node[[cl]][["score"]])
        )

        if (length(value) != 1L ||
            !is.finite(value) || abs(value) > 1) {
            stop("Invalid classifier median: ", cl)
        }

        if (length(score) != 1L ||
            !is.finite(score) || score < 0) {
            stop("Invalid class score: ", cl)
        }
    }

    accuracy <- mean(pred$target == pred$prediction)

    message(
        "Replay validated: ",
        nrow(pred), " trials; accuracy = ",
        round(100 * accuracy, 2), "%"
    )

    invisible(pred)
}


# Execute OpenViBE.
# Nonzero exit statuses are accepted only for validated replay.
runOV <- function(scenario, vars=list(), outputs=character(),
                  replay=FALSE, validator=NULL,
                  logFile=NULL) {

    need(c(launcher, scenario))
    fresh(outputs)

    if (replay &&
        basename(scenario) != "03-replay.xml") {
        stop("Relaxed termination policy restricted to CV replay")
    }

    if (replay && !is.function(validator)) {
        stop("Replay requires an output validator")
    }

    if (is.null(logFile)) {
        logFile <- tempfile(
            pattern="openvibe-",
            fileext=".log"
        )
    }

    dir.create(dirname(logFile),
               recursive=TRUE, showWarnings=FALSE)

    fresh(logFile)

    args <- c(
        unlist(lapply(names(vars), function(k)
            c("-d", k, shQuote(vars[[k]])))),
        "--no-session-management",
        "--no-gui",
        "--play-fast",
        shQuote(normalizePath(scenario))
    )

    status <- system2(
        launcher, args,
        stdout=logFile,
        stderr=logFile
    )

    message("OpenViBE exit status: ", status)
    message("Log: ", logFile)

    if (status != 0L &&
        (!replay || !status %in% c(134L,139L))) {
        stop("OpenViBE failed: ", scenario,
             " status ", status)
    }

    need(outputs)

    if (length(outputs) &&
        any(file.info(outputs)$size <= 0)) {
        stop("Empty output: ", scenario)
    }

    if (replay) {

        log <- readLines(logFile, warn=FALSE)

        end <- grep("END reached", log, fixed=TRUE)

        shutdown <- grep(
            "Application terminated, releasing allocated objects",
            log, fixed=TRUE
        )

        if (!length(end) ||
            !length(shutdown) ||
            max(end) >= max(shutdown)) {
            stop("Replay did not reach expected shutdown")
        }

        validator()

        if (status != 0L) {
            warning(
                "Known OpenViBE shutdown failure (",
                status,
                "). Replay outputs passed validation.",
                call.=FALSE
            )
        }
    }

    invisible(status)
}

# Select the number of parallel OpenViBE workers.
getWorkers <- function(nTasks = 5L) {

    # Detect physical CPU cores
    cores <- parallel::detectCores(logical = FALSE)

    # Correct physical-core detection on Linux
    if (Sys.info()[["sysname"]] == "Linux") {

        cpuInfo <- system(
            "lscpu -p=CORE,SOCKET",
            intern = TRUE
        )

        cpuInfo <- cpuInfo[!grepl("^#", cpuInfo)]

        if (length(cpuInfo) > 0L) {
            cores <- length(unique(cpuInfo))
        }
    }

    if (is.na(cores)) {
        cores <- 1L
    }

    # Respect CPU availability on Linux
    if (Sys.info()[["sysname"]] == "Linux") {
        available <- suppressWarnings(
            as.integer(system("nproc", intern = TRUE))
        )

        if (length(available) == 1L && !is.na(available)) {
            cores <- min(cores, available)
        }
    }

    # Reserve one CPU core
    cpuLimit <- max(1L, cores - 1L)

    # Conservative fallback
    ramLimit <- 1L

    # Estimate available memory on Linux
    if (file.exists("/proc/meminfo")) {

        info <- readLines("/proc/meminfo")
        line <- grep("^MemAvailable:", info, value = TRUE)

        if (length(line) == 1L) {

            availableKB <- as.numeric(
                gsub("[^0-9]", "", line)
            )

            availableMB <- availableKB / 1024

            # Provisional memory budget:
            # 1024 MB reserved for the system
            # 768 MB per OpenViBE worker
            ramLimit <- max(
                1L,
                floor((availableMB - 1024) / 768)
            )

            message(
                "Available RAM: ",
                round(availableMB), " MB"
            )
        }
    }

    setting <- Sys.getenv(
        "OPENVIBE_CV_WORKERS",
        unset = "auto"
    )

    if (setting == "auto") {

        workers <- min(cpuLimit, ramLimit, nTasks)

    } else {

        if (!grepl("^[1-9][0-9]*$", setting)) {
            stop("Workers must be 'auto' or a positive integer")
        }

        requested <- suppressWarnings(as.integer(setting))

        if (is.na(requested)) {
            stop("Invalid worker count")
        }

        workers <- min(requested, cores, nTasks)

        if (workers > ramLimit) {
            warning("Requested workers exceed estimated RAM budget")
        }
    }

    message("Available physical-core budget: ", cores)
    message("Automatic CPU limit: ", cpuLimit)
    message("Estimated RAM limit: ", ramLimit)
    message("Selected workers: ", workers)

    as.integer(workers)
}

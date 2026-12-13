source('scripts/R/openvibe-common.R')
if(!requireNamespace('XML',quietly=TRUE)) stop('Install R package XML')
need(file.path(cvDir,'fold_info.RData')); load(file.path(cvDir,'fold_info.RData'))
if(length(folds)!=1L) stop('Expected one participant')
f <- folds[[1]]; need(c(f$predictionFiles,f$classoutputFiles))
out <- file.path(dataDir,'concatenated_training_metrics.xml'); fresh(out)

# Validate every fold before aggregation.
validated <- lapply(seq_along(f$testFiles), function(i) {
    validateReplay(
        f$testFiles[i],
        f$predictionFiles[i],
        f$classoutputFiles[i],
        classes=f$classes,
        expectedVotes=33L
    )
})

mat <- do.call(rbind, validated)
mat <- mat[order(mat$time), , drop=FALSE]

# Compare all out-of-fold predictions with original MI trials.
original <- readTrials(
    file.path(dataDir, "concatenated_training.csv"),
    classes=f$classes
)

if (nrow(mat) != nrow(original)) {
    stop("Incomplete out-of-fold predictions")
}

if (anyDuplicated(mat$time)) {
    stop("A trial was predicted more than once")
}

if (any(abs(mat$time-original$time) > 0.002)) {
    stop("Aggregated timestamps do not match calibration trials")
}

if (any(mat$target != original$target)) {
    stop("Aggregated labels do not match calibration trials")
}

message("All ", nrow(mat),
        " calibration trials have exactly one prediction.")

if(ncol(mat)!=5L || !nrow(mat) || !all(vapply(mat,is.numeric,logical(1))) || any(!is.finite(as.matrix(mat))) || any(!mat[[2]] %in% f$classes) || any(!mat[[3]] %in% f$classes) || any(mat[[5]]<=0) || any(mat[[4]]<0 | mat[[4]]>mat[[5]])) stop('Unexpected legacy vote format')
conf <- table(factor(mat[[2]],levels=f$classes),factor(mat[[3]],levels=f$classes)); print(conf)
med <- function(p,cl) as.numeric(XML::xmlValue(XML::xmlRoot(XML::xmlParse(file=p))[[cl]][['classification']]))
a <- vapply(f$classoutputFiles,med,numeric(1),cl='classA'); b <- vapply(f$classoutputFiles,med,numeric(1),cl='classB')
if(any(!is.finite(c(a,b)))) stop('Invalid class medians')
values <- c(classA=mean(a),classB=mean(b),accuracy=sum(diag(conf))/sum(conf),confidence=mean(mat[[4]]/mat[[5]]),classAamplitude=diff(range(a)),classBamplitude=diff(range(b)))
print(values)
writeLines(c('<subject>',sprintf('<%s>%.16g</%s>',names(values),values,names(values)),'</subject>'),out)

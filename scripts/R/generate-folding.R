source('scripts/R/openvibe-common.R')
nFolds <- 5L; set.seed(42)
classes <- c(769,770)
labelFile <- file.path(dataDir,'concatenated_training.csv')
signalFile <- file.path(dataDir,'concatenated_training.gdf')
need(c(labelFile,signalFile))
meta <- file.path(cvDir,'fold_info.RData'); fresh(meta)
dat <- read.csv(labelFile,sep=';')
if(ncol(dat)<2L || !is.numeric(dat[[2]])) stop('Expected legacy semicolon-separated numeric stimulation CSV')
assignment <- rep(0L,nrow(dat))
for(cl in classes) {
 idx <- which(dat[[2]]==cl)
 if(length(idx)<nFolds) stop('Too few trials for class ',cl)
 assignment[sample(idx)] <- rep(seq_len(nFolds),length.out=length(idx))
}
folders <- file.path(cvDir,c('folds','models','predictions','class-output'))
for(d in folders) dir.create(d,recursive=TRUE,showWarnings=FALSE)
f <- list(signalFile=signalFile,classes=classes,trainFiles=character(nFolds),testFiles=character(nFolds),modelFiles=character(nFolds),predictionFiles=character(nFolds),classoutputFiles=character(nFolds))
for(i in seq_len(nFolds)) {
 tag <- sprintf('fold%02d',i)
 f$trainFiles[i] <- file.path(folders[1],paste0(tag,'_train.csv'))
 f$testFiles[i] <- file.path(folders[1],paste0(tag,'_test.csv'))
 f$modelFiles[i] <- file.path(folders[2],tag)
 f$predictionFiles[i] <- file.path(folders[3],paste0(tag,'_vote.csv'))
 f$classoutputFiles[i] <- file.path(folders[4],paste0(tag,'_classoutput.xml'))
}
fresh(c(f$trainFiles,f$testFiles))
for(i in seq_len(nFolds)) {
 train <- test <- dat
 train[assignment==i,2] <- 0
 test[assignment!=0 & assignment!=i,2] <- 0
 write.table(train,f$trainFiles[i],sep=';',row.names=FALSE)
 write.table(test,f$testFiles[i],sep=';',row.names=FALSE)
}
folds <- list(f); save(folds,nFolds,file=meta)

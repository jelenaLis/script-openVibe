source('scripts/R/openvibe-common.R')
infile <- file.path(dataDir,'concatenated_training.gdf'); need(infile)
out <- file.path(dataDir,'concatenated_training.csv')
runOV('scenarios/utilities/extract-labels.xml',list(User_InputDataset=infile,User_OutputLabels=out),out,logFile=file.path(cvDir,'logs','extract-labels.log'))

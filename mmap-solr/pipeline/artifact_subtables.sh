#!/bin/bash -x
# tblPrehistoric_Metal and tblPrills are left out for now: every column they
# have is also in tblArtifact_Master, so they add nothing.
export tables=(
    'tblAllBangles' 'tblBeads' 'tblBells' 'tblBuddhas'
    'tblCrucibles' 'tblCylinders' 'tblDiscs' 'tblElem' 'tblFigurines'
    'tblGlassAnalyses' 'tblIronArt' 'tblMetAnalysis_all' 'tblMetElem'
    'tblMetElemHardness' 'tblMetHardness' 'tblMetalAdze' 'tblMetalAmorph'
    'tblMetalBlades' 'tblMetalMisc' 'tblMetalPoints' 'tblMetalWire_Rod'
    'tblMetal_Flat' 'tblMiscArt' 'tblMiscClay' 'tblMiscStone' 'tblPMs'
    'tblPellets' 'tblPestles' 'tblPipes' 'tblPotLocationsSmall' 'tblPotsNew' 
    'tblSherds' 'tblSlagPrehist'
    'tblSpindleWhorls' 'tblSpoons' 'tblStoneAdzesNew' 'tblStone_Cores' 
    'tblStone_Flakes' 'tblWorkedBone' 'tblmetallography'
)
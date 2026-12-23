#!/bin/bash -x
# Order matters. Tables are loaded in this order, and each load replaces any
# record with the same id, so an artifact in several tables keeps the record
# from the last one. Analysis tables therefore come first, and their fields are
# added to the records loaded after them (see add_analysis_fields.py). Where two
# analysis tables disagree, the later one wins.
#
# tblPrehistoric_Metal and tblPrills are left out for now: every column they
# have is also in tblArtifact_Master, so they add nothing.
export analysis_tables=(
    'tblElem' 'tblGlassAnalyses' 'tblMetElem' 'tblMetElemHardness'
    'tblMetHardness' 'tblPMs' 'tblPotLocationsSmall' 'tblmetallography'
    'tblMetAnalysis_all'
)
export object_tables=(
    'tblAllBangles' 'tblBeads' 'tblBells' 'tblBuddhas'
    'tblCrucibles' 'tblCylinders' 'tblDiscs' 'tblFigurines'
    'tblIronArt' 'tblMetalAdze' 'tblMetalAmorph'
    'tblMetalBlades' 'tblMetalMisc' 'tblMetalPoints' 'tblMetalWire_Rod'
    'tblMetal_Flat' 'tblMiscArt' 'tblMiscClay' 'tblMiscStone'
    'tblPellets' 'tblPestles' 'tblPipes' 'tblPotsNew'
    'tblSherds' 'tblSlagPrehist'
    'tblSpindleWhorls' 'tblSpoons' 'tblStoneAdzesNew' 'tblStone_Cores'
    'tblStone_Flakes' 'tblWorkedBone'
)
export tables=("${analysis_tables[@]}" "${object_tables[@]}")

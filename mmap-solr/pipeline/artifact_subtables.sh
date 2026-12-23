#!/bin/bash -x
# Order matters. Tables are loaded in this order, and each load replaces any
# record with the same id, so an artifact in several tables keeps only the
# record from the last one. The analysis tables therefore come first, so that
# the record describing the object wins.
#
# tblPrehistoric_Metal and tblPrills are left out for now: every column they
# have is also in tblArtifact_Master, so they add nothing.
export tables=(
    # analysis tables
    'tblElem' 'tblGlassAnalyses' 'tblMetAnalysis_all' 'tblMetElem'
    'tblMetElemHardness' 'tblMetHardness' 'tblPMs' 'tblPotLocationsSmall'
    'tblmetallography'
    # object tables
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

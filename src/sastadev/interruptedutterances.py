""" 
This module provides functions to deal an interrupted utterance with nonadjacent parts

It is presupposed that sasta_core keeps a copy of the tree of the last utterance ending with an interruption in a variable.
When the utterance with the continuation is encountered, the function getcombinationtree is invoked,
and the queries are applied to the tree that results from that function.

After the application of the pre and core queries, the results obtained are modified so that the annotations
belonging to the interrupted utterance are associated with the id of that utterances,
and the annotations belonging to the continuation utterances are associated with the id of that utterance.
"""
from collections import defaultdict
from copy import deepcopy
from lxml import etree
from sastadev.allresults import AllResults
from sastadev.conf import settings
from sastadev.sastatypes import ExactResults, ExactResultsDict, SynTree
from sastadev.treebankfunctions import (getattval as gav, getnodeyield, getorigutt, getsentence, getxsid,
                                        simpleshow, treeinflate, take_tree_part)
from sastadev.cleanCHILDEStokens import cleantext
from typing import Optional

def getcombinationtree(interrupted_tree, continuation_tree) -> SynTree:
    origutt1 = getorigutt(interrupted_tree)
    if origutt1 is None:
        origutt1 = getsentence(interrupted_tree)
    cont_xsid = getxsid(continuation_tree)
    origutt2 = getorigutt(continuation_tree)
    cleanutt1, meta1 = cleantext(origutt1, repkeep=False)
    cleanutt2, meta2 = cleantext(origutt2, repkeep=False)
    newcleanutt = f'{cleanutt1} {cleanutt2}'
    newtree = settings.PARSE_FUNC(newcleanutt)
    fatstree = deepcopy(newtree)
    treeinflate(fatstree, start=10, inc=10)
    xsid_meta = etree.Element('meta', {'name': 'xsid', 'type': 'text', 'value': cont_xsid})
    metadata = etree.Element('metadata')
    metadata.append(xsid_meta)
    fatstree.append(metadata)
    return fatstree

def adaptresults(exactresultsdict: ExactResultsDict,  newtree: SynTree, interrupted_tree: SynTree) -> AllResults:
    # remove all results for the interrupted_tree
    # replace the interrupted_tree with the newtree
    # determine the length of the interrupted utterance and find the associated end
    # add all results for positions < interrupted_end to the interrupted xsid
    # add allresults for positions >= interrupted_end to the continuation xsid
    # replace the interrupted_tree with the newtree

    # after this function: also adapt nodeendmap[uttid] for the interrupted xsid
    # think about what to do with allutts


    # exactresultsdict = allresults.exactresults
    # interrupted_tree_length = len(getnodeyield(interrupted_tree))
    interrupted_tree_word_nodes = getnodeyield(interrupted_tree)
    last_word_node = interrupted_tree_word_nodes[-1] if interrupted_tree_word_nodes != [] else None
    last_word_node_pos = int(gav(last_word_node, 'end')) if last_word_node is not None else -1
    first_continuation_node_pos = get_first_continuation_node_pos(newtree, last_word_node_pos)
    interrupted_tree_xsid = getxsid(interrupted_tree)
    newtree_xsid = getxsid(newtree)
    newexactresultsdict = defaultdict(list)
    for reskey in exactresultsdict:
        newreskeyresults = []
        reskeyresults = exactresultsdict[reskey]

        for xsid, pos in reskeyresults:
            if xsid == newtree_xsid:
                if pos > last_word_node_pos:
                    newreskeyresults.append((xsid, pos - last_word_node_pos + 1))
                else:
                    newreskeyresults.append((interrupted_tree_xsid, pos))
            elif xsid == interrupted_tree_xsid:
                # we do not copy these, all are derived from the combined tree (newtree)
                pass
            else:
                newreskeyresults.append((xsid, pos))
        newexactresultsdict[reskey] = newreskeyresults

    # create new trees is not needed here
    # new_interrupted_tree = take_tree_part(newtree, end=last_word_node_pos)
    # simpleshow(new_interrupted_tree)
    # new_continuation_tree = take_tree_part(newtree, begin=first_continuation_node_pos)
    # simpleshow(new_continuation_tree)
    # simpleshow(interrupted_tree)

    # also adapt allcoreresults
    # adapt allmatches  # no this is still empty in this stage
    # maybe adapt allutts
    # adapt analysedtrees  # nee niet nodig want ze he

    # do this separately
    # new_analysedtrees = []
    # for xsid, tree in allresults.analysedtrees:
    #     if xsid == interrupted_tree_xsid:
    #         newtuple = (xsid, newtree)
    #     else:
    #         newtuple = (xsid, tree)
    #     new_analysedtrees.append(newtuple)


    # or build a new allresults
    # allresults.exactresults =  newexactresultsdict
    # allresults.analysedtrees = new_analysedtrees
    # return allresults

    return newexactresultsdict

def get_first_continuation_node(fulltree: SynTree, last_node_pos:int) -> Optional[SynTree]:
    nodeyield = getnodeyield(fulltree)
    for node in nodeyield:
        node_pos = int(gav(node, 'end'))
        if node_pos > last_node_pos:
            return node
    return None

def get_first_continuation_node_pos(fulltree: Optional[SynTree], last_node_pos: int) -> int:
    node = get_first_continuation_node(fulltree, last_node_pos)
    if node is None:
        return -1
    else:
        return int(gav(node, 'end'))
